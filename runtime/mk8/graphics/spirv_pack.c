// MK8 (toolchain/spirv_pack.py): compiled SPIR-V kept in one file, cache/spirv.pack, opened once and indexed in memory.
// The upstream cache (nvn/vulkan/shaders.c) keeps a file per shader in cache/spirv/ and touches it on every read, so
// that its pruning ages out what is not used. Every program build opened two or three of those files. On a UHD 620
// laptop (Windows 10, 20/12/2026) a read cost 1 ms on entering a course (602 reads: 597 ms of build-thread time, four
// times what the driver spent creating the course's 511 pipelines from its cache) and 5-50 ms during the race, where
// a draw waits for its program or is skipped while it builds. Here a hit costs a seek and a read of a file that is
// already open (the translation cache, translation_cache.c, measured the same open cost and made the same choice).
//
// Records carry the upstream key (a hash of the stage and the GLSL source), a second hash of the source, the
// length and a hash of the words; one that does not check out is not served: the shader is compiled again and stored
// as a new record. A shader the pack does not have is looked for in cache/spirv/ (what an earlier version kept) by the
// caller, and stored here either way. A tail cut short (a crash while writing) ends the index there and is written over.
// Past SPIRV_PACK_MAX at start (translator changes leave old records behind) the pack starts again empty.
// MK8_SPIRV_PACK=0: off, the per-file cache as upstream.
//
// A lookup also leaves the shader's identity (key and source check) to its thread: a program keeps the identity of
// each stage (toolchain/stage_compile.py), so the pipeline warm-up can rebuild it from the pack alone, without GLSL
// or game bytes (toolchain/pipeline_warm.py).
#include "rt.h"
#include "platform.h"
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#define SPIRV_PACK "cache/spirv.pack"
#define SPIRV_PACK_VERSION 1u
#define SPIRV_PACK_MAX (768l << 20)    // (a long offset stays well inside 2 GB on Windows)
#define SPIRV_RECORD_MAX (16u << 20)   // (no shader is near this; a larger length is a damaged record)

typedef struct {
    char magic[8];
    uint32_t version, pad;
    uint8_t reserved[48];
} PackHeader;

typedef struct {
    char magic[4];
    uint32_t words;
    uint64_t key, check, sum;  // the caller's key, a second hash of the source, a hash of the words
} RecordHeader;

_Static_assert(sizeof(PackHeader) == 64, "pack header");
_Static_assert(sizeof(RecordHeader) == 32, "record header");

static const char PACK_MAGIC[8] = {'M', 'K', '8', 'S', 'P', 'A', 'C', 'K'};
static const char RECORD_MAGIC[4] = {'S', 'R', 'E', 'C'};

static uint64_t fmix(uint64_t k) {
    k ^= k >> 33;
    k *= 0xff51afd7ed558ccdull;
    k ^= k >> 33;
    k *= 0xc4ceb9fe1a85ec53ull;
    return k ^ (k >> 33);
}

static uint64_t hash_bytes(uint64_t h, const void *data, size_t n) {  // (not the caller's FNV: an independent check)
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

static uint64_t source_check(const char *src, int stage) {
    return hash_bytes(0x5350495256636865ull ^ (uint64_t)(unsigned)stage, src, strlen(src));
}

static uint64_t words_sum(const uint32_t *spv, size_t nwords) {
    return hash_bytes(0x776f726473756d21ull, spv, nwords * 4);
}

// ------------------------------------------------------------------ the pack
typedef struct { uint64_t key; long offset; } Slot;
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_once_t g_once = PTHREAD_ONCE_INIT;
static bool g_on, g_writable;
static FILE *g_pack;
static long g_end;  // where the next record goes: after the last good one
static Slot *g_index;
static size_t g_cap, g_count;
static _Atomic uint64_t n_read, ns_read, n_stored, n_missed;
static _Thread_local uint64_t t_key, t_check;  // the last shader this thread looked up (0: none)

static void index_put(uint64_t key, long offset) {  // (caller holds g_lock)
    if ((g_count + 1) * 2 > g_cap) {
        size_t cap = g_cap ? g_cap * 2 : 4096;
        Slot *grown = calloc(cap, sizeof *grown);
        if (!grown) return;  // (a lookup that misses compiles: correct, only slower)
        for (size_t i = 0; i < g_cap; i++)
            if (g_index[i].key)
                for (size_t j = g_index[i].key & (cap - 1);; j = (j + 1) & (cap - 1))
                    if (!grown[j].key) { grown[j] = g_index[i]; break; }
        free(g_index);
        g_index = grown, g_cap = cap;
    }
    for (size_t j = key & (g_cap - 1);; j = (j + 1) & (g_cap - 1)) {
        if (!g_index[j].key) { g_index[j] = (Slot){key, offset}; g_count++; return; }
        if (g_index[j].key == key) { g_index[j].offset = offset; return; }
    }
}

static long index_get(uint64_t key) {
    if (!g_cap) return -1;
    for (size_t j = key & (g_cap - 1); g_index[j].key; j = (j + 1) & (g_cap - 1))
        if (g_index[j].key == key) return g_index[j].offset;
    return -1;
}

static FILE *pack_create(void) {
    mkdir("cache", 0755);
    FILE *f = fopen(SPIRV_PACK, "w+b");
    if (!f) return NULL;
    PackHeader h = {.version = SPIRV_PACK_VERSION};
    memcpy(h.magic, PACK_MAGIC, 8);
    if (fwrite(&h, sizeof h, 1, f) != 1 || fflush(f) != 0) { fclose(f); return NULL; }
    return f;
}

static void init_once(void) {
    const char *e = getenv("MK8_SPIRV_PACK");
    g_on = !(e && !strcmp(e, "0"));
    if (!g_on) { LOG("[mk8:spirv] SPIR-V pack off: one file per shader in cache/spirv\n"); return; }
    PackHeader h;
    FILE *f = fopen(SPIRV_PACK, "r+b");
    bool reuse = f && fread(&h, sizeof h, 1, f) == 1 && !memcmp(h.magic, PACK_MAGIC, 8) &&
                 h.version == SPIRV_PACK_VERSION;
    long size = 0;
    if (reuse) {
        fseek(f, 0, SEEK_END);
        size = ftell(f);
        if (size < 0 || size > SPIRV_PACK_MAX) {
            LOG("[mk8:spirv] %s: %ld MB, past %ld MB: starting again empty\n", SPIRV_PACK, size >> 20,
                SPIRV_PACK_MAX >> 20);
            reuse = false;
        }
    }
    if (f && !reuse) fclose(f);
    if (!reuse) f = pack_create();
    if (!f) { g_on = false; LOG("[mk8:spirv] SPIR-V pack off: %s cannot be written\n", SPIRV_PACK); return; }
    long offset = sizeof(PackHeader);
    if (reuse) {
        RecordHeader r;
        while (offset + (long)sizeof r <= size && !fseek(f, offset, SEEK_SET) && fread(&r, sizeof r, 1, f) == 1 &&
               !memcmp(r.magic, RECORD_MAGIC, 4) && r.key && r.words > 5 && r.words <= SPIRV_RECORD_MAX / 4 &&
               (long)r.words * 4 <= size - offset - (long)sizeof r) {
            index_put(r.key, offset);
            offset += (long)sizeof r + (long)r.words * 4;
        }
        if (offset != size) LOG("[mk8:spirv] %s: %ld bytes after the last whole record are written over\n", SPIRV_PACK,
                                size - offset);
    }
    g_pack = f, g_end = offset, g_writable = true;
    LOG("[mk8:spirv] SPIR-V pack on: %zu shaders in %s\n", g_count, SPIRV_PACK);
}

static uint32_t *pack_read(uint64_t key, uint64_t check, size_t *nwords) {  // (caller holds g_lock)
    long offset = index_get(key);
    RecordHeader r;
    if (offset < 0 || fseek(g_pack, offset, SEEK_SET) || fread(&r, sizeof r, 1, g_pack) != 1) return NULL;
    if (memcmp(r.magic, RECORD_MAGIC, 4) || r.key != key || r.check != check || r.words <= 5 ||
        r.words > SPIRV_RECORD_MAX / 4)
        return NULL;
    uint32_t *spv = malloc((size_t)r.words * 4);
    if (!spv) return NULL;
    if (fread(spv, 4, r.words, g_pack) != r.words || spv[0] != 0x07230203u || words_sum(spv, r.words) != r.sum) {
        free(spv);
        return NULL;
    }
    *nwords = r.words;
    return spv;
}

static bool pack_write(uint64_t key, uint64_t check, const uint32_t *spv, size_t nwords) {  // (caller holds g_lock)
    if (nwords <= 5 || nwords > SPIRV_RECORD_MAX / 4) return false;
    RecordHeader r = {.words = (uint32_t)nwords, .key = key, .check = check, .sum = words_sum(spv, nwords)};
    memcpy(r.magic, RECORD_MAGIC, 4);
    long bytes = (long)sizeof r + (long)nwords * 4;
    if (g_end > SPIRV_PACK_MAX - bytes) return false;  // (full: compiled shaders are used, not kept)
    bool ok = !fseek(g_pack, g_end, SEEK_SET) && fwrite(&r, sizeof r, 1, g_pack) == 1 &&
              fwrite(spv, 4, nwords, g_pack) == nwords && fflush(g_pack) == 0;
    if (!ok) { g_writable = false; LOG("[mk8:spirv] %s: write failed; no more shaders stored\n", SPIRV_PACK); return false; }
    index_put(key, g_end);
    g_end += bytes;
    return true;
}

static void stats(void) {
    uint64_t r = atomic_load(&n_read), s = atomic_load(&n_stored);
    if ((r + s) % 256) return;
    LOG("[mk8:spirv] %llu shaders read from the pack (%.1f ms), %llu stored (%llu of them from cache/spirv)\n",
        (unsigned long long)r, atomic_load(&ns_read) / 1e6, (unsigned long long)s,
        (unsigned long long)atomic_load(&n_missed));
}

// ------------------------------------------------------------------ the cache's entry points (nvn/vulkan/shaders.c)
bool mk8_spirv_pack_on(void) {
    pthread_once(&g_once, init_once);
    return g_on;
}

uint32_t *mk8_spirv_load(uint64_t key, const char *src, int stage, size_t *nwords) {
    t_key = t_check = 0;
    if (!mk8_spirv_pack_on() || !src || !key) return NULL;
    uint64_t t0 = plat_now_ns(), check = source_check(src, stage);
    t_key = key, t_check = check;  // (kept on a miss too: the caller compiles and stores under the same identity)
    pthread_mutex_lock(&g_lock);
    uint32_t *spv = pack_read(key, check, nwords);
    pthread_mutex_unlock(&g_lock);
    if (!spv) return NULL;
    atomic_fetch_add(&ns_read, plat_now_ns() - t0);
    atomic_fetch_add(&n_read, 1);
    stats();
    return spv;
}

// from_folder: found in cache/spirv (an earlier version's cache) rather than compiled now. False: not stored (off,
// full or unwritable), and the caller keeps the file instead.
bool mk8_spirv_store(uint64_t key, const char *src, int stage, const uint32_t *spv, size_t nwords, bool from_folder) {
    if (!mk8_spirv_pack_on() || !src || !key || !spv) return false;
    uint64_t check = source_check(src, stage);
    pthread_mutex_lock(&g_lock);
    bool stored = g_writable && pack_write(key, check, spv, nwords);
    pthread_mutex_unlock(&g_lock);
    if (!stored) return false;
    atomic_fetch_add(&n_stored, 1);
    if (from_folder) atomic_fetch_add(&n_missed, 1);
    stats();
    return true;
}

// The identity of the last shader this thread looked up ({0, 0}: none, or the pack is off), then forgotten.
// out NULL: only forget it.
void mk8_spirv_take_identity(uint64_t out[2]) {
    if (out) out[0] = t_key, out[1] = t_check;
    t_key = t_check = 0;
}

// The warm-up's read: by identity alone (no source text). NULL when the pack does not hold it as recorded.
uint32_t *mk8_spirv_load_checked(uint64_t key, uint64_t check, size_t *nwords) {
    if (!mk8_spirv_pack_on() || !key) return NULL;
    pthread_mutex_lock(&g_lock);
    uint32_t *spv = pack_read(key, check, nwords);
    pthread_mutex_unlock(&g_lock);
    return spv;
}

bool mk8_spirv_has(uint64_t key) {  // (the compile-ahead's question: no read, the index only)
    if (!mk8_spirv_pack_on() || !key) return false;
    pthread_mutex_lock(&g_lock);
    bool has = index_get(key) >= 0;
    pthread_mutex_unlock(&g_lock);
    return has;
}

// (tests) shaders indexed, where the record for a key is (-1: none), reads and stores so far
size_t mk8_spirv_pack_entries(void) {
    pthread_once(&g_once, init_once);
    pthread_mutex_lock(&g_lock);
    size_t n = g_count;
    pthread_mutex_unlock(&g_lock);
    return n;
}

long mk8_spirv_pack_record(uint64_t key) {
    pthread_once(&g_once, init_once);
    pthread_mutex_lock(&g_lock);
    long at = index_get(key);
    pthread_mutex_unlock(&g_lock);
    return at;
}

void mk8_spirv_pack_counts(uint64_t *read, uint64_t *stored) {
    *read = atomic_load(&n_read);
    *stored = atomic_load(&n_stored);
}
