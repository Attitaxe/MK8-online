// Store IDs, order and enabled flags only. Names never form part of a path.
static bool preset_line(FILE *f, char *line, size_t cap) {
    int c;
    while ((c = fgetc(f)) != EOF) {
        if (c == '\n') { *line = 0; return true; }
        if (c < 32 || cap <= 1) return false;
        *line++ = (char)c;
        --cap;
    }
    return false;
}

static bool save_preset(const char *path, const char *name) {
    if (!*name || strlen(name) >= MK8_PRESET_NAME) return false;
    for (const unsigned char *p = (const unsigned char *)name; *p; ++p)
        if (*p < 32) return false;
    char temp[96];
    snprintf(temp, sizeof temp, "%s.%llu.tmp", path, (unsigned long long)SDL_GetTicksNS());
    FILE *f = fopen(temp, "wbx");
    if (!f) return false;
    fprintf(f, "%s\n", name);
    for (int i = 0; i < g_n; ++i)
        fprintf(f, "%s=%d\n", g_e[i].m.id, g_e[i].m.enabled);
    bool ok = !ferror(f);
    if (fclose(f)) ok = false;
    if (ok && SDL_RenamePath(temp, path)) return true;
    SDL_RemovePath(temp);
    return false;
}

static bool load_preset(FILE *f) {
    // Require the same installed set and a permutation before touching live entries.
    Entry *next = calloc(g_n, sizeof *next);
    if (!next) return false;
    bool seen[MAX_MODS] = {0}, ok = false;
    for (int i = 0; i < g_n; ++i) {
        char line[sizeof g_e[0].m.id + 2];
        if (!preset_line(f, line, sizeof line)) goto done;
        char *eq = strchr(line, '=');
        if (!eq || (eq[1] != '0' && eq[1] != '1') || eq[2]) goto done;
        *eq = 0;
        int id = find_id(line);
        if (id < 0 || seen[id]) goto done;
        seen[id] = true;
        next[i] = g_e[id];
        next[i].m.enabled = eq[1] == '1';
        if (next[i].m.enabled && !next[i].m.nfiles) goto done;
    }
    if (fgetc(f) != EOF || ferror(f)) goto done;
    for (int i = 0; i < g_n; ++i) {
        Entry old = g_e[i];
        g_e[i] = next[i];
        next[i] = old;
    }
    ok = save_ini();
    if (!ok) memcpy(g_e, next, g_n * sizeof *next);
done:
    free(next);
    return ok;
}

bool mk8_mod_preset(int slot, int action, char name[MK8_PRESET_NAME]) {
    if (slot < 0 || slot >= 3 || !name) return false;
    char path[64];
    snprintf(path, sizeof path, USERMODS_DIR "/.mk8-preset-%d", slot+1);
    pthread_mutex_lock(&g_lock);
    ensure_scanned();
    bool ok = false;
    if (action == MK8_PRESET_SAVE) ok = g_n && save_preset(path, name);
    else {
        FILE *f = fopen(path, "rb");
        char saved[MK8_PRESET_NAME];
        if (f && preset_line(f, saved, sizeof saved) && *saved) {
            if (action == MK8_PRESET_READ) {
                strcpy(name, saved);
                ok = true;
            } else if (action == MK8_PRESET_LOAD && g_n && !strcmp(saved, name))
                ok = load_preset(f);
        }
        if (f) fclose(f);
    }
    pthread_mutex_unlock(&g_lock);
    return ok;
}
