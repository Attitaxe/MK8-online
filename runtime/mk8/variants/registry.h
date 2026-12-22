// MK8 4.0.1 catalog. Fixed-width records, no pointers or guest addresses on disk.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <malloc.h>
#include <wchar.h>
#include <string.h>
#include <stdatomic.h>

struct Header {
    char magic[8];
    uint32_t drivers, vehicles, aliases, thumbs, clips, bytes;
};
struct Entry {
    uint32_t index, driver, color, texture, paired, reserved, token[2];
    char model[16], ui[24], tag[4], stock[32], alias[32], suit[36], alt_suit[36];
    char badges[2][16], parts[28][52], swaps[28][52];
    uint16_t name[58], label[58];
};
struct Part {
    uint32_t kind, id, hide, token[2];
    uint16_t label[58];
};
struct Alias {
    uint32_t uid;
    char base[48], alias[48];
};
struct Thumb {
    uint32_t kind, id, driver;
    char name[40];
};
struct Clip {
    uint32_t id, menu, bytes, base, alt, alt_bytes;
    char label[128];
};
_Static_assert(sizeof(struct Header) == 32 && sizeof(struct Entry) == 3388 && sizeof(struct Part) == 136 &&
                   sizeof(struct Alias) == 100 && sizeof(struct Thumb) == 52 && sizeof(struct Clip) == 152,
               "Catalog ABI mismatch");

struct Catalog {
    struct Header h;
    struct Entry drivers[255];
    // A shared tile may contain several driver IDs. Keep the user's order across them.
    uint8_t order[255];
    struct Part vehicles[4096];
    struct Alias *aliases;
    struct Thumb *thumbs;
    struct Clip *clips;
    unsigned char *waves;
};

static int ascii_field(const char *p, size_t n) {
    if (p[n - 1] || strstr(p, "..") || *p == '/')
        return 0;
    for (; *p; p++)
        if (!((*p >= 'a' && *p <= 'z') || (*p >= 'A' && *p <= 'Z') || (*p >= '0' && *p <= '9') ||
              strchr("_/.^", *p)))
            return 0;
    return 1;
}
static int valid_part(unsigned kind, unsigned id) {
    const unsigned counts[] = {41, 22, 15};
    return kind < 3 && id < counts[kind];
}
static int valid_wave(const struct Catalog *db, unsigned offset, unsigned size) {
    if (size < 104 || offset % 64 || offset > db->h.bytes || size > db->h.bytes - offset)
        return 0;
    const unsigned char *p = db->waves + offset;
    uint32_t bytes;
    memcpy(&bytes, p + 12, 4);
    return !memcmp(p, "FWAV", 4) && bytes == size;
}
static int read_catalog(FILE *f, struct Catalog *db) {
    struct Header *h = &db->h;
    if (fread(h, sizeof *h, 1, f) != 1 || memcmp(h->magic, "MK8V0001", 8) || h->drivers > 255 ||
        h->vehicles > 4095 || h->aliases > 4 * h->vehicles || h->thumbs > 16 * h->drivers || h->clips > 32768 ||
        h->bytes > 256 * 1024 * 1024)
        return 0;
    size_t expected = sizeof *h + h->drivers * sizeof(struct Entry) + h->vehicles * sizeof(struct Part) +
                      h->aliases * sizeof(struct Alias) + h->thumbs * sizeof(struct Thumb) +
                      h->clips * sizeof(struct Clip) + h->bytes;
    if (fseek(f, 0, SEEK_END) || ftell(f) != (long)expected || fseek(f, sizeof *h, SEEK_SET))
        return 0;
    for (unsigned j = 0; j < h->drivers; j++) {
        struct Entry v;
        if (fread(&v, sizeof v, 1, f) != 1 || v.index >= 255 || db->drivers[v.index].model[0] ||
            (!v.token[1] && v.token[0] < 2) || v.driver >= 52 || (v.index < 52 && v.driver != v.index) ||
            v.texture > 1 || v.color >= 9 || v.paired > h->vehicles || v.reserved || v.name[57] || v.label[57] ||
            !v.label[0] || !ascii_field(v.model, 16) || !*v.model || !ascii_field(v.ui, 24) || !*v.ui ||
            !ascii_field(v.tag, 4) || *v.tag != 'V' || strlen(v.tag) > strlen(v.ui) || !ascii_field(v.stock, 32) ||
            !ascii_field(v.alias, 32) || !*v.alias || strlen(v.alias) > strlen(v.stock) ||
            !ascii_field(v.suit, 36) || !ascii_field(v.alt_suit, 36) || strlen(v.alt_suit) > strlen(v.suit) ||
            !ascii_field(v.badges[0], 16) || !ascii_field(v.badges[1], 16))
            return 0;
        for (unsigned k = 0; k < 28; k++)
            if (!ascii_field(v.parts[k], 52) || !ascii_field(v.swaps[k], 52) ||
                strlen(v.swaps[k]) > strlen(v.parts[k]))
                return 0;
        db->drivers[v.index] = v;
        db->order[j] = (uint8_t)v.index;
    }
    if (fread(db->vehicles + 1, sizeof(struct Part), h->vehicles, f) != h->vehicles)
        return 0;
    for (unsigned i = 1; i <= h->vehicles; i++) {
        const struct Part *p = &db->vehicles[i];
        if (!valid_part(p->kind, p->id) || p->hide > 1 || (!p->token[1] && p->token[0] < 2) || p->label[57] ||
            !p->label[0])
            return 0;
    }
    for (unsigned i = 0; i < 255; i++)
        if (db->drivers[i].paired && db->vehicles[db->drivers[i].paired].kind)
            return 0;
    db->aliases = calloc(h->aliases + 1, sizeof(struct Alias));
    db->thumbs = calloc(h->thumbs + 1, sizeof(struct Thumb));
    db->clips = calloc(h->clips + 1, sizeof(struct Clip));
    if (!db->aliases || !db->thumbs || !db->clips ||
        fread(db->aliases, sizeof(struct Alias), h->aliases, f) != h->aliases ||
        fread(db->thumbs, sizeof(struct Thumb), h->thumbs, f) != h->thumbs ||
        fread(db->clips, sizeof(struct Clip), h->clips, f) != h->clips)
        return 0;
    for (unsigned i = 0; i < h->aliases; i++) {
        const struct Alias *a = &db->aliases[i];
        if (!a->uid || a->uid > h->vehicles || !ascii_field(a->base, 48) || !ascii_field(a->alias, 48) ||
            !a->base[0] || strlen(a->base) != strlen(a->alias))
            return 0;
    }
    for (unsigned i = 0; i < h->thumbs; i++) {
        const struct Thumb *t = &db->thumbs[i];
        if (!valid_part(t->kind, t->id) || t->driver >= 255 || !db->drivers[t->driver].model[0] ||
            !ascii_field(t->name, 40) || !*t->name)
            return 0;
    }
    if (h->bytes) {
        // The mixer may still reference a clip after the menu has closed.
#ifdef _WIN32
        db->waves = _aligned_malloc(h->bytes, 64);
#else
        db->waves = aligned_alloc(64, (h->bytes + 63u) & ~63u);
#endif
        if (!db->waves || fread(db->waves, 1, h->bytes, f) != h->bytes)
            return 0;
    }
    for (unsigned i = 0; i < h->clips; i++) {
        const struct Clip *clip = &db->clips[i];
        if (clip->menu > 2 ||
            (clip->menu == 2 ? (!(clip->id >> 8) || (clip->id >> 8) > h->vehicles || (clip->id & 255) >= 41)
                             : (clip->id >= 255 || !db->drivers[clip->id].model[0])) ||
            !ascii_field(clip->label, 128) || !valid_wave(db, clip->base, clip->bytes) ||
            !valid_wave(db, clip->alt, clip->alt_bytes))
            return 0;
    }
    return fgetc(f) == EOF && !ferror(f);
}
static const struct Catalog *variants(void) {
    static struct Catalog db;
    static atomic_int state;
    if (atomic_load_explicit(&state, memory_order_acquire) == 2)
        return &db;
    int expected = 0;
    if (atomic_compare_exchange_strong(&state, &expected, 1)) {
#ifdef _WIN32
        const wchar_t *file = _wgetenv(L"MK8_VARIANT_CATALOG");
        if (file && *file) {
            FILE *f = _wfopen(file, L"rb");
#else
        const char *file = getenv("MK8_VARIANT_CATALOG");
        if (file && *file) {
            FILE *f = fopen(file, "rb");
#endif
            if (!f || !read_catalog(f, &db)) {
                free(db.aliases);
                free(db.thumbs);
                free(db.clips);
#ifdef _WIN32
                _aligned_free(db.waves);
#else
                free(db.waves);
#endif
                memset(&db, 0, sizeof db);
                fprintf(stderr, "[variants] Invalid catalog, using original choices\n");
            } else
                fprintf(stderr, "[variants] drivers=%u vehicles=%u thumbs=%u clips=%u\n", db.h.drivers,
                        db.h.vehicles, db.h.thumbs, db.h.clips);
            if (f)
                fclose(f);
        }
        atomic_store_explicit(&state, 2, memory_order_release);
    } else
        while (atomic_load_explicit(&state, memory_order_acquire) != 2) {
        }
    return &db;
}
#define registry (variants()->drivers)
#define fleet (variants()->vehicles)
#define paths (variants()->aliases)
_Bool mk8_variant_overlay(void);
int variants_enabled(void) {
    if (!mk8_variant_overlay())
        return 0;
    const struct Header *h = &variants()->h;
    return h->drivers || h->vehicles;
}
// Common holds both minimap and results icons. The menu holds the grid and kart thumbnails.
unsigned variant_icon_slots(int menu) {
    const struct Header *h = &variants()->h;
    return menu ? h->drivers + h->thumbs : 2 * h->drivers;
}
int hidden_lamps(unsigned id, unsigned uid) {
    return uid && uid <= variants()->h.vehicles && fleet[uid].id == id && fleet[uid].hide;
}
// The preloader and lookup both use a 64-byte SafeString in 4.0.1.
// A stock costume name can be longer than the native placeholder it replaces.
int variant_icon_name(char *name, unsigned capacity, const char *tag) {
    if (!name || !tag || capacity != 64 || !memchr(name, 0, capacity))
        return 0;
    char *sep = strrchr(name, '_');
    if (!sep)
        return 0;
    size_t start = (size_t)(sep + 1 - name), length = strlen(tag);
    static const char suffix[] = "^l.bntx";
    if (start + length + sizeof suffix > capacity)
        return 0;
    memcpy(name + start, tag, length);
    memcpy(name + start + length, suffix, sizeof suffix);
    return 1;
}

const char *variant_thumb(unsigned k, unsigned *kind, unsigned *id, unsigned *driver) {
    const struct Catalog *db = variants();
    if (k >= db->h.thumbs)
        return NULL;
    const struct Thumb *t = &db->thumbs[k];
    if (kind)
        *kind = t->kind;
    if (id)
        *id = t->id;
    if (driver)
        *driver = t->driver;
    return t->name;
}
