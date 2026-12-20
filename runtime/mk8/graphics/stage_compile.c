// MK8 (toolchain/stage_compile.py): a program's stages to SPIR-V, the cached ones first and the two slow ones at once.
// Upstream compile_program compiled the vertex, fragment and (optional) geometry stages one after the other. With the
// SPIR-V pack a cached stage costs ~0.2 ms, but a stage the cache does not have yet is compiled from GLSL by shaderc in
// 70-110 ms (20/12/2026, UHD 620 laptop: ~20 such stages per race, new variants of shaders a course shows), and a
// draw that needs the program waits for it (or is skipped meanwhile). A new program usually brings both a new vertex
// and a new fragment stage. Here every stage is looked up first (vk_spirv_lookup, no compile); when the vertex and the
// fragment stage must both be compiled, the fragment one goes to an idle helper thread while this thread compiles the
// vertex one, so the program is ready after the longer of the two instead of their sum. No idle helper: one after the
// other, as before. The result is the same SPIR-V either way.
//
// Helpers by the logical cores the process may use (toolchain/build_priority.py): none with 2, 1 up to 8, 2 up to 16,
// 4 past that; at the build pool's priority. The work is the same either way (two compiles that would have run one
// after the other run at once, a 2-core/4-thread laptop on its second hardware thread), so a helper costs nothing but
// a thread. Each stage's pack identity is returned for the pipeline warm-up (toolchain/pipeline_warm.py).
// MK8_PARALLEL_STAGES=0: one after the other always.
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "rt.h"

#ifdef _WIN32
__declspec(dllimport) void *__stdcall GetCurrentThread(void);
__declspec(dllimport) int __stdcall SetThreadPriority(void *thread, int priority);
#else
#include <unistd.h>
#endif

uint32_t *vk_glsl_to_spirv(const char *src, int stage, const char *name, size_t *nwords);
uint32_t *vk_spirv_lookup(const char *src, int stage, size_t *nwords);
void mk8_spirv_take_identity(uint64_t out[2]);
int mk8_usable_cores(void);
bool mk8_build_priority_on(void);

enum { STAGE_V = 0, STAGE_F = 1, STAGE_G = 2 };  // (the translator's STAGE_VERTEX, STAGE_FRAGMENT, STAGE_GEOMETRY)
static const char *const NAMES[3] = {"vs", "fs", "gs"};

#define MAX_HELPERS 4
typedef struct {
    pthread_mutex_t lock;
    pthread_cond_t cond;
    _Atomic int busy;   // claimed by a program (0: idle)
    bool has_job, done;
    const char *src;
    int stage;
    uint32_t *out;
    size_t n;
    uint64_t id[2];
} Helper;

static Helper g_helpers[MAX_HELPERS];
static int g_nhelpers;
static pthread_once_t g_once = PTHREAD_ONCE_INIT;
static _Atomic uint64_t n_parallel, n_serial;

static void *helper_main(void *arg) {
    Helper *h = arg;
#ifdef _WIN32
    if (mk8_build_priority_on() && mk8_usable_cores() <= 8) SetThreadPriority(GetCurrentThread(), -1);  // (the pool's)
#else
    if (mk8_build_priority_on() && mk8_usable_cores() <= 8 && nice(5) == -1) { /* (unchanged priority) */ }
#endif
    pthread_mutex_lock(&h->lock);
    for (;;) {
        while (!h->has_job) pthread_cond_wait(&h->cond, &h->lock);
        h->has_job = false;
        const char *src = h->src;
        int stage = h->stage;
        pthread_mutex_unlock(&h->lock);
        mk8_spirv_take_identity(NULL);
        size_t n = 0;
        uint32_t *out = vk_glsl_to_spirv(src, stage, NAMES[stage], &n);
        uint64_t id[2];
        mk8_spirv_take_identity(id);
        pthread_mutex_lock(&h->lock);
        h->out = out, h->n = n, h->id[0] = id[0], h->id[1] = id[1];
        h->done = true;
        pthread_cond_broadcast(&h->cond);
    }
    return NULL;
}

static void init_once(void) {
    const char *e = getenv("MK8_PARALLEL_STAGES");
    if (e && !strcmp(e, "0")) return;
    int cores = mk8_usable_cores();
    int want = cores <= 2 ? 0 : cores <= 8 ? 1 : cores <= 16 ? 2 : MAX_HELPERS;
    for (int i = 0; i < want; i++) {
        Helper *h = &g_helpers[g_nhelpers];
        pthread_mutex_init(&h->lock, NULL);
        pthread_cond_init(&h->cond, NULL);
        pthread_t t;
        if (pthread_create(&t, NULL, helper_main, h) != 0) break;
        pthread_detach(t);
        g_nhelpers++;
    }
}

static Helper *helper_claim(void) {  // an idle helper, now this caller's; NULL when none
    pthread_once(&g_once, init_once);
    for (int i = 0; i < g_nhelpers; i++) {
        int idle = 0;
        if (atomic_compare_exchange_strong(&g_helpers[i].busy, &idle, 1)) return &g_helpers[i];
    }
    return NULL;
}

static uint32_t *compile_stage(const char *src, int stage, size_t *n, uint64_t id[2]) {
    mk8_spirv_take_identity(NULL);
    uint32_t *out = vk_glsl_to_spirv(src, stage, NAMES[stage], n);
    mk8_spirv_take_identity(id);
    return out;
}

// src: the vertex, fragment and geometry stages' GLSL (geometry NULL when the program has none). out/n: their
// SPIR-V (malloc'd) as upstream compile_program got it: the fragment stage only after a vertex stage, the geometry
// stage only after both; NULL on a failure. id: each stage's pack identity ({0, 0}: none).
void mk8_program_spirv(const char *src[3], uint32_t *out[3], size_t n[3], uint64_t id[3][2]) {
    memset(id, 0, sizeof(uint64_t) * 6);
    out[0] = out[1] = out[2] = NULL;
    n[0] = n[1] = n[2] = 0;
    bool cached[2] = {false, false};
    for (int s = STAGE_V; s <= STAGE_F; s++) {  // (the lookup leaves each stage's identity, hit or miss)
        mk8_spirv_take_identity(NULL);
        out[s] = vk_spirv_lookup(src[s], s, &n[s]);
        mk8_spirv_take_identity(id[s]);
        cached[s] = out[s] != NULL;
    }
    Helper *h = !cached[STAGE_V] && !cached[STAGE_F] ? helper_claim() : NULL;
    if (h) {
        pthread_mutex_lock(&h->lock);
        h->src = src[STAGE_F], h->stage = STAGE_F, h->done = false, h->has_job = true;
        pthread_cond_broadcast(&h->cond);
        pthread_mutex_unlock(&h->lock);
        out[STAGE_V] = compile_stage(src[STAGE_V], STAGE_V, &n[STAGE_V], id[STAGE_V]);
        pthread_mutex_lock(&h->lock);
        while (!h->done) pthread_cond_wait(&h->cond, &h->lock);
        out[STAGE_F] = h->out, n[STAGE_F] = h->n, id[STAGE_F][0] = h->id[0], id[STAGE_F][1] = h->id[1];
        pthread_mutex_unlock(&h->lock);
        atomic_store(&h->busy, 0);
        atomic_fetch_add(&n_parallel, 1);
    } else {
        if (!cached[STAGE_V]) out[STAGE_V] = compile_stage(src[STAGE_V], STAGE_V, &n[STAGE_V], id[STAGE_V]);
        if (out[STAGE_V] && !cached[STAGE_F]) out[STAGE_F] = compile_stage(src[STAGE_F], STAGE_F, &n[STAGE_F], id[STAGE_F]);
        if (!cached[STAGE_V] || !cached[STAGE_F]) atomic_fetch_add(&n_serial, 1);
    }
    uint64_t together = atomic_load(&n_parallel), apart = atomic_load(&n_serial);
    if ((h || !cached[STAGE_V] || !cached[STAGE_F]) && (together + apart) % 8 == 0)
        LOG("[mk8:stages] %llu programs compiled from GLSL: %llu with both stages at once, %llu one stage at a time "
            "(%d helpers)\n", (unsigned long long)(together + apart), (unsigned long long)together,
            (unsigned long long)apart, g_nhelpers);
    if (!out[STAGE_V] && out[STAGE_F]) {  // (as upstream: no fragment stage without a vertex stage)
        free(out[STAGE_F]);
        out[STAGE_F] = NULL, n[STAGE_F] = 0;
    }
    if (out[STAGE_F] && src[STAGE_G]) {
        mk8_spirv_take_identity(NULL);
        out[STAGE_G] = vk_glsl_to_spirv(src[STAGE_G], STAGE_G, NAMES[STAGE_G], &n[STAGE_G]);
        mk8_spirv_take_identity(id[STAGE_G]);
    }
}

void mk8_program_spirv_counts(uint64_t *parallel, uint64_t *serial, int *helpers) {
    pthread_once(&g_once, init_once);
    *parallel = atomic_load(&n_parallel);
    *serial = atomic_load(&n_serial);
    *helpers = g_nhelpers;
}
