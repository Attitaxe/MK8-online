"""Install the Windows long-path reader into the verified host copy."""
from pathlib import Path
import shutil


def prepare(runtime):
    header = Path(__file__).resolve().parents[1]/'runtime/mk8/support/romfs_paths.h'
    shutil.copyfile(header, runtime/'mk8_romfs_paths.h')

    def adapt(file, changes, omit=None):
        path = runtime/file
        text = path.read_text(encoding='utf-8')
        if omit:
            first, last = omit
            if text.count(first) != 1 or text.count(last) != 1:
                raise ValueError(f'RomFS path adapter: unexpected source in {file}')
            text = text[:text.index(first)] + text[text.index(last, text.index(first)):]
        for old, new in changes:
            if text.count(old) != 1:
                raise ValueError(f'RomFS path adapter: unexpected source in {file}: {old[:70]}')
            text = text.replace(old, new)
        path.write_text(text, encoding='utf-8')

    # The filesystem rebuilds its RomFS index on a soft reboot. Re-read the corresponding
    # preferences and overlay list at that same boundary, after guest threads have stopped.
    adapt('mods.c', [
        ('#include "rt.h"', '#include "rt.h"\n#include "hle.h"'),
        ('    static pthread_once_t once = PTHREAD_ONCE_INIT;\n', ''),
        ('static char g_overlay', '''static pthread_once_t once = PTHREAD_ONCE_INIT;
RT_ON_RESET(overlay_reset) {
    pthread_once_t fresh = PTHREAD_ONCE_INIT;
    once = fresh;
}
static char g_overlay'''),
        ('    snprintf(g_overlay', '    int length = snprintf(g_overlay'),
        ('? "\\n" : "");', '? "\\n" : "");\n    if (length < 0 || (size_t)length >= sizeof g_overlay) FATAL("[mk8:mods] overlay paths too long\\n");'),
    ])
    # Both the launcher and the game use the last enabled layer for each file.
    adapt('usermods.h', [
        ('    bool enabled;', '    bool enabled;\n    bool variant;'),
        ('void usermods_move(', 'bool usermods_move('),
        ('int usermods_conflicts(', '''enum { MK8_PRESET_READ, MK8_PRESET_SAVE, MK8_PRESET_LOAD, MK8_PRESET_NAME=48 };
bool mk8_mod_preset(int slot, int action, char name[MK8_PRESET_NAME]);
bool mk8_variants_changed(void);
int mk8_shared_mods(int i, int *indices, int cap);
int usermods_conflicts('''),
        ('bool usermods_remove(int i);              // deletes its folder', ''),
        ('void usermods_set_enabled(', 'bool usermods_set_enabled('),
    ], omit=('// On / off. Turning one on', 'void usermods_set_enabled('))
    adapt('usermods.c', [
        # An enrolled mod contributes aliases to the selector, never global RomFS replacements.
        # Keep it in the installed list, change detection and crash recovery.
        ('    read_info(id, &e->m);', '''    read_info(id, &e->m);
    snprintf(p, sizeof p, USERMODS_DIR "/%s/variant.json", id);
    struct stat marker;
    e->m.variant = !stat(p, &marker);'''),
        ('        int w = snprintf(buf + l,', '        if (g_e[i].m.variant) continue;\n        int w = snprintf(buf + l,'),
        ('        found = (size_t)snprintf(out, cap,', '        if (g_e[i].m.variant) continue;\n        found = (size_t)snprintf(out, cap,'),
        ('    read_files(a), read_files(b);', '    if (a->m.variant || b->m.variant) return false;\n    read_files(a), read_files(b);'),
        ('static void scan_locked(void) {', 'static void scan_locked(void) {\n    shared_index = -1;'),
        ('static void save_ini(void);', 'static bool save_ini(void);'),
        ('static void save_ini(void) {', '''#include <SDL3/SDL_filesystem.h>
#include <SDL3/SDL_timer.h>
// All toggles, moves and preset loads go through save_ini under g_lock.
static int shared_index = -1;
static bool save_ini(void) {
    shared_index = -1;'''),
        ('    if (!f) return;\n    fputs("# The installed', '    if (!f) return false;\n    fputs("# The installed'),
        ('    fclose(f);\n    remove(INI);\n    rename(INI ".tmp", INI);', """    bool ok = !ferror(f);
    if (fclose(f)) ok = false;
    if (ok && SDL_RenamePath(INI ".tmp", INI)) return true;
    SDL_RemovePath(INI ".tmp");
    return false;"""),
        ('    remove(USERMODS_DIR "/.crashed");\n    if (any) save_ini(), LOG(',
         '    if (!any || save_ini()) remove(USERMODS_DIR "/.crashed");\n    if (any) LOG('),
        ('int usermods_conflicts(', (header.parent/'mod_presets.inc').read_text(encoding='utf-8') + """bool usermods_set_enabled(int i, bool on, char *turned_off, size_t cap) {
    if (turned_off && cap) turned_off[0] = 0;
    pthread_mutex_lock(&g_lock);
    ensure_scanned();
    bool ok = i >= 0 && i < g_n;
    if (ok && g_e[i].m.enabled != on) {
        g_e[i].m.enabled = on;
        ok = save_ini();
        if (!ok) g_e[i].m.enabled = !on;
    }
    pthread_mutex_unlock(&g_lock);
    return ok;
}
bool usermods_move(int i, int delta) {
    pthread_mutex_lock(&g_lock);
    ensure_scanned();
    bool ok = i >= 0 && i < g_n && (delta == 1 || delta == -1) && i + delta >= 0 && i + delta < g_n;
    if (ok) {
        int j = i + delta;
        Entry t = g_e[i];
        g_e[i] = g_e[j], g_e[j] = t;
        ok = save_ini();
        if (!ok) g_e[j] = g_e[i], g_e[i] = t;
    }
    pthread_mutex_unlock(&g_lock);
    return ok;
}
// Use indices, since display names may repeat or contain commas.
int mk8_shared_mods(int i, int *indices, int cap) {
    static int matches[MAX_MODS], count;
    if (!indices || cap <= 0) return 0;
    pthread_mutex_lock(&g_lock);
    ensure_scanned();
    int n = 0;
    if (i >= 0 && i < g_n && !g_e[i].m.variant) {
        if (shared_index != i) {
            shared_index = i;
            count = 0;
            for (int k = 0; k < g_n; k++)
                if (k != i && g_e[k].m.enabled && share_a_file(&g_e[i], &g_e[k])) matches[count++] = k;
        }
        n = count < cap ? count : cap;
        memcpy(indices, matches, n * sizeof *indices);
    }
    pthread_mutex_unlock(&g_lock);
    return n;
}
int usermods_conflicts("""),
        ('#include "rt.h"', '#include "rt.h"\n#include "hle.h"'),
        ('static char g_started[4096];', 'static char g_started[MAX_MODS * (sizeof g_e[0].m.id + 33) + 1];'),
        ('static bool g_started_set;', '''static bool g_started_set;
// A guest reboot rebuilds ordinary overlays. Only a new process can load a new variant catalog.
static char started_variants[sizeof g_started];
static bool catalog_captured;
extern bool mk8_variant_overlay(void);
bool mk8_active_romfs_mods(void) {
    pthread_mutex_lock(&g_lock);
    bool active = g_started_set && (g_started[0] || (started_variants[0] && mk8_variant_overlay()));
    pthread_mutex_unlock(&g_lock);
    return active;
}
RT_ON_RESET(installed_mods_reset) {
    pthread_mutex_lock(&g_lock);
    g_scanned = false;
    g_started_set = false;
    pthread_mutex_unlock(&g_lock);
}'''),
        ('static void identity_locked(char *buf, size_t cap) {',
         'static void identity_locked(char *buf, size_t cap, int variants) {'),
        ('        size_t l = strlen(buf);', '''        if (variants >= 0 && g_e[i].m.variant != variants) continue;
        size_t l = strlen(buf);'''),
        ('    identity_locked(buf, cap);', '    identity_locked(buf, cap, -1);'),
        ('    if (!g_started_set) identity_locked(g_started, sizeof g_started), g_started_set = true;',
         '''    if (!catalog_captured) {
        identity_locked(started_variants, sizeof started_variants, true);
        catalog_captured = true;
    }
    if (!g_started_set) {
        identity_locked(g_started, sizeof g_started, false);
        g_started_set = true;
    }'''),
        ('bool usermods_changed_since_start(void) {', 'static bool changed_since_start(bool variants) {'),
        ('    identity_locked(now, sizeof now);\n    bool changed = g_started_set && strcmp(now, g_started);',
         '''    identity_locked(now, sizeof now, variants);
    bool changed = g_started_set && strcmp(now, variants ? started_variants : g_started);'''),
        ('bool usermods_find(', '''bool mk8_variants_changed(void) { return changed_since_start(true); }
bool usermods_changed_since_start(void) { return changed_since_start(false) || mk8_variants_changed(); }
bool usermods_find('''),
        ('    if (!g_started_set || !g_started[0] || pthread_mutex_trylock(&g_lock)) return;', '''    if (pthread_mutex_trylock(&g_lock)) return;
    bool variants = started_variants[0] && mk8_variant_overlay();
    if (!g_started_set || (!g_started[0] && !variants)) { pthread_mutex_unlock(&g_lock); return; }'''),
        (r'''    for (int i = 0; f && i < g_n; i++)
        if (g_e[i].m.enabled && g_e[i].m.has_romfs) fprintf(f, "%s\n", g_e[i].m.id);''',
         r'''    // Each snapshot line is id:file_count:bytes. IDs cannot contain ':' or newlines.
    const char *loaded[] = {g_started, started_variants};
    for (int i = 0; f && i <= variants; i++) {
        for (const char *p = loaded[i]; *p; ) {
            const char *colon = strchr(p, ':'), *end = strchr(p, '\n');
            if (!colon || !end || colon >= end) break;
            fprintf(f, "%.*s\n", (int)(colon - p), p);
            p = end + 1;
        }
    }'''),
        ('    if (g_n >= MAX_MODS || find_id(id) >= 0) return;', '''    if (!*id || *id == '#' || !strcmp(id, ".") || !strcmp(id, "..") || strpbrk(id, "/\\\\:=\\r\\n") ||
        strlen(id) >= sizeof g_e[0].m.id || g_n >= MAX_MODS || find_id(id) >= 0) return;'''),
    ], omit=('void usermods_set_enabled(', 'int usermods_conflicts('))
    # Videos open by path, outside the RomFS index: serve a mod's or pack's copy like every other file.
    adapt('hle/movie.c', [
        ('    snprintf(host, sizeof host, "%s/%s", g_romfs_dir, rel ? rel : "");',
         '    extern bool mods_romfs_override(const char *, char *, size_t);\n'
         '    if (!rel || !mods_romfs_override(rel, host, sizeof host))\n'
         '        snprintf(host, sizeof host, "%s/%s", g_romfs_dir, rel ? rel : "");'),
    ])
    adapt('romfs_build.c', [
        ('#include "platform.h"', '#include "mk8_romfs_paths.h"\n#include "platform.h"'),
        ('static Dir *scan(', 'static void free_tree(Dir *);\n\nstatic Dir *scan('),
        ('if (depth > 32) return NULL;', 'if (depth > 32) { errno = ELOOP; return NULL; }'),
        ('DIR *d = opendir(path);', 'Mk8RomfsDir *d = mk8_romfs_opendir(path);'),
        ('struct dirent *e;\n    while ((e = readdir(d))) {', 'const char *entry;\n    while ((entry = mk8_romfs_next(d))) {'),
        ("e->d_name[0] == '.'", "entry[0] == '.'"),
        ('strlen(e->d_name)', 'strlen(entry)'),
        ('path, e->d_name);', 'path, entry);'),
        ('if (stat(p, &st) != 0) { free(p); continue; }', 'if (mk8_romfs_stat(p, &st) != 0) { free(p); break; }'),
        ('scan(p, e->d_name,', 'scan(p, entry,'),
        ('if (!c) continue;', 'if (!c) break;'),
        ('strdup(e->d_name)', 'strdup(entry)'),
        ('    closedir(d);', '''    int error = errno;
    mk8_romfs_closedir(d);
    if (error) { free_tree(dir); errno = error; return NULL; }'''),
        ('if (!root) FAIL("can\'t read %s", dir);', 'if (!root) FAIL("cannot read %s: %s", dir, strerror(errno));'),
        ('if (o) merge(root, o);', '''if (o) merge(root, o);
        else if (n) {
            int error = errno;
            struct stat st;
            if (error != ENOENT || !mk8_romfs_stat(one, &st)) {
                if (why) snprintf(why, why_size, "cannot read overlay %s: %s", one, strerror(error));
                free(one);
                goto fail;
            }
        }'''),
        ('f->size = file_size(p, &st)', 'f->size = (uint64_t)st.st_size'),
        ('fopen(path, "rb")', 'mk8_romfs_input(path)'),
        ('fopen(src, "rb")', 'mk8_romfs_input(src)'),
    ], omit=("// A file's size.", 'static Dir *scan('))
    adapt('services/fs.c', [
        ('#include "../hle.h"', '#include "../mk8_romfs_paths.h"\n#include "../hle.h"'),
        ('open(f->host, O_RDONLY)', 'mk8_romfs_open(f->host)'),
        ('strerror(errno)); continue; }', 'strerror(errno)); return -1; }'),
        ('if (r < 0) LOG("[fs] read %s failed: %s\\n", f->host, strerror(errno));',
         'if (r != (ssize_t)(b - a)) { LOG("[fs] incomplete read of %s\\n", f->host); return -1; }'),
        ('if (n < 0) LOG("[fs] storage read failed at %llx: %s\\n", off, strerror(errno));',
         'if (n < 0) { LOG("[fs] storage read failed at %llx\\n", off); resp->result = MAKE_RESULT(2, 4000); break; }'),
        ('        rix_read(ix, (uint8_t *)(uintptr_t)b->addr, size, off);',
         '        if (rix_read(ix, (uint8_t *)(uintptr_t)b->addr, size, off) < 0) resp->result = MAKE_RESULT(2, 4000);'),
        ('romfs_fd = open(path, O_RDONLY);', 'romfs_fd = mk8_romfs_open(path);'),
        ('!stat(g_romfs_dir, &ds)', '!mk8_romfs_stat(g_romfs_dir, &ds)'),
        ('if (stat(dir, &st) || !S_ISDIR', 'if (mk8_romfs_stat(dir, &st) || !S_ISDIR'),
    ])
    adapt('nvn/shader_ahead.c', [
        ('#include "../platform.h"', '#include "../mk8_romfs_paths.h"\n#include "../platform.h"'),
        ('DIR *dir = depth <= 8 ? opendir(path)', 'Mk8RomfsDir *dir = depth <= 8 ? mk8_romfs_opendir(path)'),
        ('struct dirent *e;\n    while ((e = readdir(dir))) {', 'const char *entry;\n    while ((entry = mk8_romfs_next(dir))) {'),
        ("e->d_name[0] == '.'", "entry[0] == '.'"),
        ('e->d_name);', 'entry);'),
        ('stat(full, &sb)', 'mk8_romfs_stat(full, &sb)'),
        ('closedir(dir);', 'mk8_romfs_closedir(dir);'),
        ('open(path, O_RDONLY)', 'mk8_romfs_open(path)'),
    ])
