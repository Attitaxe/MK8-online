// Menu thread only. These keys describe cosmetic packs, never game driver IDs or save slots.
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <unistd.h>
#endif
#include <errno.h>

struct Preferences {
    char magic[8];
    uint64_t drivers[4][52], parts[4][3][41];
};
static struct Preferences prefs = {{'M', 'K', '8', 'P', '0', '0', '0', '1'}};
_Static_assert(sizeof(struct Preferences) == 5608, "Preferences layout");
#ifdef _WIN32
static const wchar_t *pref_file;
#else
static const char *pref_file;
#endif

static uint64_t pack_key(const uint32_t words[2]) {
    return words[0] | ((uint64_t)words[1] << 32);
}
static void read_preferences(void) {
    static int read_once;
    if (read_once)
        return;
    read_once = 1;
#ifdef _WIN32
    pref_file = _wgetenv(L"MK8_VARIANT_PREFS");
    if (!pref_file || !*pref_file) {
        pref_file = NULL;
        return;
    }
    FILE *f = _wfopen(pref_file, L"rb");
#else
    pref_file = getenv("MK8_VARIANT_PREFS");
    if (!pref_file || !*pref_file) {
        pref_file = NULL;
        return;
    }
    FILE *f = fopen(pref_file, "rb");
#endif
    if (!f) {
        if (errno != ENOENT) {
            pref_file = NULL;
            fprintf(stderr, "[prefs] Cannot read cosmetic choices\n");
        }
        return;
    }
    struct Preferences saved;
    int ok = fread(&saved, sizeof saved, 1, f) == 1 && !memcmp(saved.magic, prefs.magic, 8) && fgetc(f) == EOF &&
             !ferror(f);
    fclose(f);
    if (ok)
        prefs = saved;
    else {
        pref_file = NULL;
        fprintf(stderr, "[prefs] Ignored damaged cosmetic choices\n");
    }
}
static void remember(uint64_t *field, uint64_t key) {
    read_preferences();
    if (!pref_file || *field == key)
        return;
    uint64_t previous = *field;
    *field = key;
#ifdef _WIN32
    wchar_t tmp[2048];
    int n = swprintf(tmp, 2048, L"%ls.%lu.tmp", pref_file, (unsigned long)GetCurrentProcessId());
    FILE *f = n > 0 && n < 2048 ? _wfopen(tmp, L"wbx") : NULL;
    if (f) {
        int ok = fwrite(&prefs, sizeof prefs, 1, f) == 1;
        if (fclose(f) == 0 && ok &&
            MoveFileExW(tmp, pref_file, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
            return;
        DeleteFileW(tmp);
    }
#else
    char tmp[4096];
    int n = snprintf(tmp, sizeof tmp, "%s.XXXXXX", pref_file);
    int fd = n > 0 && (size_t)n < sizeof tmp ? mkstemp(tmp) : -1;
    if (fd >= 0) {
        int ok = write(fd, &prefs, sizeof prefs) == sizeof prefs && fsync(fd) == 0;
        if (close(fd) == 0 && ok && rename(tmp, pref_file) == 0)
            return;
        unlink(tmp);
    }
#endif
    *field = previous;
    fprintf(stderr, "[prefs] Could not save cosmetic choice\n");
}
