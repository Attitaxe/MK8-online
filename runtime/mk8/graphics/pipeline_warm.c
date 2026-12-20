// MK8 (toolchain/pipeline_warm.py): the per-course pipeline catalog and the pool of pipelines built ahead.
//
// Catalog: every pipeline the game creates is recorded once per course in cache/pipeline_recipes3.bin as the course
// it was built on, the SPIR-V pack identity of its stages (runtime/mk8/graphics/spirv_pack.c) and its key with the
// program pointer cleared. No guest bytes or shader text: a recipe can only be rebuilt from this machine's own pack.
// Each record carries a hash of itself; the first one that does not check out ends the catalog, and what follows it
// is written over. Another key size (a runtime whose PipeKey changed) starts the file again.
//
// Pool: when a course starts loading, the warm-up builds that course's recipes ahead (exec.c, pipeline_warm.py) and
// leaves the pipelines here under an id (a hash of the stage identities and the key). When the game then creates the
// same pipeline, build_pipeline takes the one already built instead of creating it. The game never waits for the
// warm-up: an id the warm-up has not finished is the game's to build, and the warm-up's copy is destroyed. Pipelines no
// draw took are destroyed when the next course starts loading. This file holds ids and handles only (no Vulkan).
#include "rt.h"
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#define PW_FILE "cache/pipeline_recipes3.bin"
#define PW_VERSION 3u
#define PW_MAX 32768          // recipes kept (~0.8 KB each); past it nothing more is recorded
#define PW_COURSE 48          // (perf_summary.c keeps course folder names under 48 bytes)

typedef struct {
    char magic[8];
    uint32_t version, key_size;
    uint8_t reserved[16];
} PwFileHeader;

typedef struct {
    uint32_t magic, pad;
    char course[PW_COURSE];
    uint64_t spv[6];  // vertex, fragment, geometry: pack key and source check (geometry 0 when none)
} PwRecordHead;       // then key_size bytes of key, then a uint64_t hash of head + key

_Static_assert(sizeof(PwFileHeader) == 32, "file header");
_Static_assert(sizeof(PwRecordHead) == 104, "record head");

static const char FILE_MAGIC[8] = {'M', 'K', '8', 'R', 'C', 'P', '3', 0};
#define RECORD_MAGIC 0x45504352u  // "RCPE"

static uint64_t fmix(uint64_t k) {
    k ^= k >> 33;
    k *= 0xff51afd7ed558ccdull;
    k ^= k >> 33;
    k *= 0xc4ceb9fe1a85ec53ull;
    return k ^ (k >> 33);
}

static uint64_t hash_bytes(uint64_t h, const void *data, size_t n) {
    const uint8_t *p = data;
    for (; n >= 8; p += 8, n -= 8) {
        uint64_t w;
        memcpy(&w, p, 8);
        h = (h ^ fmix(w)) * 0x9E3779B97F4A7C15ull;
        h ^= h >> 29;
    }
    uint64_t tail = 0;
    memcpy(&tail, p, n);
    return fmix(h ^ fmix(tail ^ ((uint64_t)n << 56)));
}

bool mk8pw_on(void) {
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("MK8_PIPELINE_WARM");  // opt-in: no gain measured on a warm cache (see pipeline_warm.py)
        on = e && !strcmp(e, "1");
    }
    return on;
}

// The pool's id of a pipeline: its stages' identities and its key (program pointer cleared by the caller).
void mk8pw_id(const uint64_t spv[6], const void *key, size_t key_size, uint64_t id[2]) {
    uint64_t a = hash_bytes(0x7069706577726d31ull, spv, 48), b = hash_bytes(0x6b65796861736832ull ^ a, key, key_size);
    id[0] = fmix(a ^ b) | 1;  // (0 marks an empty slot)
    id[1] = hash_bytes(b, spv, 48);
}

// ------------------------------------------------------------------ the catalog
static pthread_mutex_t g_cat_lock = PTHREAD_MUTEX_INITIALIZER;
static bool g_cat_ready, g_cat_failed;
static FILE *g_cat;
static long g_cat_end;
static size_t g_cat_key;  // key size of the file
static uint64_t *g_seen;  // record hashes already in the file (open addressing, 0 empty)
static size_t g_seen_cap, g_seen_count;
static _Atomic uint64_t n_recorded;

static bool seen_put(uint64_t h) {  // false: already there
    if (!h) h = 1;
    if (!g_seen) {
        g_seen_cap = 2 * PW_MAX;
        g_seen = calloc(g_seen_cap, sizeof *g_seen);
        if (!g_seen) return false;
    }
    for (size_t j = h & (g_seen_cap - 1);; j = (j + 1) & (g_seen_cap - 1)) {
        if (g_seen[j] == h) return false;
        if (!g_seen[j]) { g_seen[j] = h; g_seen_count++; return true; }
    }
}

static uint64_t record_hash(const PwRecordHead *r, const void *key, size_t key_size) {
    return hash_bytes(hash_bytes(0x7265636970653321ull, r, sizeof *r), key, key_size) | 1;
}

// Reads records from f (positioned after the file header) until one does not check out; calls each(r, key) for the
// good ones and returns where the good part ends.
static long scan(FILE *f, size_t key_size, void (*each)(const PwRecordHead *, const uint8_t *, uint64_t, void *),
                 void *ctx) {
    long end = (long)sizeof(PwFileHeader);
    uint8_t *key = malloc(key_size + 8);
    if (!key) return end;
    PwRecordHead r;
    while (fread(&r, sizeof r, 1, f) == 1 && r.magic == RECORD_MAGIC && memchr(r.course, 0, PW_COURSE) &&
           fread(key, 1, key_size + 8, f) == key_size + 8) {
        uint64_t sum;
        memcpy(&sum, key + key_size, 8);
        if (sum != record_hash(&r, key, key_size)) break;
        if (each) each(&r, key, sum, ctx);
        end += (long)(sizeof r + key_size + 8);
    }
    free(key);
    return end;
}

static void seen_each(const PwRecordHead *r, const uint8_t *key, uint64_t sum, void *ctx) {
    (void)r, (void)key, (void)ctx;
    seen_put(sum);
}

static void catalog_open(size_t key_size) {  // (caller holds g_cat_lock)
    g_cat_ready = true;
    g_cat_key = key_size;
    PwFileHeader h;
    FILE *f = fopen(PW_FILE, "r+b");
    bool reuse = f && fread(&h, sizeof h, 1, f) == 1 && !memcmp(h.magic, FILE_MAGIC, 8) &&
                 h.version == PW_VERSION && h.key_size == key_size;
    long end = sizeof h;
    if (reuse) {
        fseek(f, 0, SEEK_END);
        long size = ftell(f);
        fseek(f, (long)sizeof h, SEEK_SET);
        end = scan(f, key_size, seen_each, NULL);
        if (end != size) LOG("[mk8:pipelines] %s: %ld bytes after the last whole recipe are written over\n", PW_FILE,
                             size - end);
    } else {
        if (f) fclose(f);
        mkdir("cache", 0755);
        f = fopen(PW_FILE, "w+b");
        memset(&h, 0, sizeof h);
        memcpy(h.magic, FILE_MAGIC, 8);
        h.version = PW_VERSION, h.key_size = (uint32_t)key_size;
        if (f && (fwrite(&h, sizeof h, 1, f) != 1 || fflush(f) != 0)) { fclose(f); f = NULL; }
    }
    if (!f) { g_cat_failed = true; LOG("[mk8:pipelines] %s cannot be written: no recipes recorded\n", PW_FILE); return; }
    g_cat = f, g_cat_end = end;
}

// Reads the catalog's recipes into the dedup table now (the warm-up thread, at the first frame), so that the first
// pipeline a course records does not pay for it on a build thread.
void mk8pw_open(size_t key_size) {
    if (!mk8pw_on()) return;
    pthread_mutex_lock(&g_cat_lock);
    if (!g_cat_ready) catalog_open(key_size);
    pthread_mutex_unlock(&g_cat_lock);
}

// One recipe, unless this course already has it. course: the course being played; spv: the stages' identities.
void mk8pw_record(const char *course, const uint64_t spv[6], const void *key, size_t key_size) {
    if (!mk8pw_on() || !course || !*course || !spv[0] || !spv[2]) return;
    PwRecordHead r;
    memset(&r, 0, sizeof r);
    r.magic = RECORD_MAGIC;
    size_t n = strlen(course);
    if (n >= PW_COURSE) return;
    memcpy(r.course, course, n);
    memcpy(r.spv, spv, sizeof r.spv);
    uint64_t sum = record_hash(&r, key, key_size);
    pthread_mutex_lock(&g_cat_lock);
    if (!g_cat_ready) catalog_open(key_size);
    if (g_cat && key_size == g_cat_key && g_seen_count < PW_MAX && seen_put(sum)) {
        bool ok = !fseek(g_cat, g_cat_end, SEEK_SET) && fwrite(&r, sizeof r, 1, g_cat) == 1 &&
                  fwrite(key, 1, key_size, g_cat) == key_size && fwrite(&sum, 8, 1, g_cat) == 1 && fflush(g_cat) == 0;
        if (ok) {
            g_cat_end += (long)(sizeof r + key_size + 8);
            atomic_fetch_add(&n_recorded, 1);
        } else {
            LOG("[mk8:pipelines] %s: write failed; no more recipes recorded\n", PW_FILE);
            fclose(g_cat);
            g_cat = NULL;
        }
    }
    pthread_mutex_unlock(&g_cat_lock);
}

typedef struct { const char *course; size_t key_size, n, cap; uint8_t *out; } CourseCtx;

static void course_each(const PwRecordHead *r, const uint8_t *key, uint64_t sum, void *ctx) {
    (void)sum;
    CourseCtx *c = ctx;
    if (strcmp(r->course, c->course)) return;
    size_t stride = 48 + c->key_size;
    if (c->n == c->cap) {
        size_t cap = c->cap ? c->cap * 2 : 256;
        uint8_t *grown = realloc(c->out, cap * stride);
        if (!grown) return;
        c->out = grown, c->cap = cap;
    }
    memcpy(c->out + c->n * stride, r->spv, 48);
    memcpy(c->out + c->n * stride + 48, key, c->key_size);
    c->n++;
}

// The recipes recorded on a course, in the order they were recorded: *out holds n entries of 48 bytes of stage
// identities then key_size bytes of key (free it). Read through its own handle: recording goes on meanwhile.
size_t mk8pw_course(const char *course, size_t key_size, uint8_t **out) {
    *out = NULL;
    if (!mk8pw_on() || !course || !*course) return 0;
    FILE *f = fopen(PW_FILE, "rb");
    if (!f) return 0;
    PwFileHeader h;
    CourseCtx c = {course, key_size, 0, 0, NULL};
    if (fread(&h, sizeof h, 1, f) == 1 && !memcmp(h.magic, FILE_MAGIC, 8) && h.version == PW_VERSION &&
        h.key_size == key_size)
        scan(f, key_size, course_each, &c);
    fclose(f);
    *out = c.out;
    return c.n;
}

// ------------------------------------------------------------------ the pool
enum { SLOT_BUILDING = 1, SLOT_READY, SLOT_GAME };  // GAME: the game built or took it; the warm-up leaves it alone
typedef struct { uint64_t id0, id1, pipe; int state; } Slot;
static pthread_mutex_t g_pool_lock = PTHREAD_MUTEX_INITIALIZER;
static Slot *g_pool;
static size_t g_pool_cap, g_pool_count;
static _Atomic uint64_t n_taken, n_built, n_late, n_dropped;

static Slot *pool_find(const uint64_t id[2], bool add) {  // (caller holds g_pool_lock)
    if (add && (g_pool_count + 1) * 2 > g_pool_cap) {
        size_t cap = g_pool_cap ? g_pool_cap * 2 : 8192;
        Slot *grown = calloc(cap, sizeof *grown);
        if (!grown) return NULL;
        for (size_t i = 0; i < g_pool_cap; i++)
            if (g_pool[i].id0)
                for (size_t j = g_pool[i].id0 & (cap - 1);; j = (j + 1) & (cap - 1))
                    if (!grown[j].id0) { grown[j] = g_pool[i]; break; }
        free(g_pool);
        g_pool = grown, g_pool_cap = cap;
    }
    if (!g_pool_cap) return NULL;
    for (size_t j = id[0] & (g_pool_cap - 1);; j = (j + 1) & (g_pool_cap - 1)) {
        Slot *s = &g_pool[j];
        if (s->id0 == id[0] && s->id1 == id[1]) return s;
        if (!s->id0) {
            if (!add) return NULL;
            *s = (Slot){id[0], id[1], 0, 0};
            g_pool_count++;
            return s;
        }
    }
}

// The game is about to create this pipeline: true and *pipe when the warm-up has it ready (now the game's); false
// otherwise, and the id is the game's from now on (a warm-up build still running for it is thrown away).
bool mk8pw_take(const uint64_t id[2], uint64_t *pipe) {
    pthread_mutex_lock(&g_pool_lock);
    Slot *s = pool_find(id, true);
    bool ready = s && s->state == SLOT_READY;
    if (ready) *pipe = s->pipe;
    if (s) s->state = SLOT_GAME, s->pipe = 0;
    pthread_mutex_unlock(&g_pool_lock);
    if (ready) atomic_fetch_add(&n_taken, 1);
    return ready;
}

// The warm-up may build this pipeline: true when nobody has it (it is the warm-up's until mk8pw_finish).
bool mk8pw_begin(const uint64_t id[2]) {
    pthread_mutex_lock(&g_pool_lock);
    Slot *s = pool_find(id, true);
    bool mine = s && !s->state;
    if (mine) s->state = SLOT_BUILDING;
    pthread_mutex_unlock(&g_pool_lock);
    return mine;
}

// The warm-up's build is done (pipe 0: it failed). False: the pipeline is not kept and the caller destroys it (the
// game created its own meanwhile).
bool mk8pw_finish(const uint64_t id[2], uint64_t pipe) {
    pthread_mutex_lock(&g_pool_lock);
    Slot *s = pool_find(id, false);
    bool keep = pipe && s && s->state == SLOT_BUILDING;
    if (s && s->state == SLOT_BUILDING) s->state = keep ? SLOT_READY : 0, s->pipe = keep ? pipe : 0;
    pthread_mutex_unlock(&g_pool_lock);
    if (keep) atomic_fetch_add(&n_built, 1);
    else if (pipe) atomic_fetch_add(&n_late, 1);
    return keep;
}

// The pipelines built ahead that no draw took (the course changed): out of the pool, returned for the caller to
// destroy (*pipes malloc'd, NULL when none).
size_t mk8pw_drop(uint64_t **pipes) {
    *pipes = NULL;
    pthread_mutex_lock(&g_pool_lock);
    size_t n = 0;
    for (size_t i = 0; i < g_pool_cap; i++) n += g_pool[i].id0 && g_pool[i].state == SLOT_READY;
    uint64_t *out = n ? malloc(n * sizeof *out) : NULL;
    if (n && !out) n = 0;  // (kept for later: nothing is lost but memory)
    size_t k = 0;
    for (size_t i = 0; i < g_pool_cap && n; i++)
        if (g_pool[i].id0 && g_pool[i].state == SLOT_READY) {
            out[k++] = g_pool[i].pipe;
            g_pool[i].state = 0, g_pool[i].pipe = 0;  // (the id stays: free for a later warm-up)
        }
    pthread_mutex_unlock(&g_pool_lock);
    atomic_fetch_add(&n_dropped, k);
    *pipes = out;
    return k;
}

void mk8pw_counts(uint64_t *recorded, uint64_t *built, uint64_t *taken, uint64_t *late, uint64_t *dropped) {
    *recorded = atomic_load(&n_recorded);
    *built = atomic_load(&n_built);
    *taken = atomic_load(&n_taken);
    *late = atomic_load(&n_late);
    *dropped = atomic_load(&n_dropped);
}
