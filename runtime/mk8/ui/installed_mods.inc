static bool g_back_used;
static int g_mod = -1;
static bool confirm_restart, restart_failed, mod_write_failed;
static char mod_search[96];

bool mods_page_used_back(void) {
    bool used = g_back_used;
    g_back_used = false;
    return used;
}

extern "C" unsigned mk8_mods_depth(void) {
    return confirm_restart || g_mod >= 0;
}

extern "C" bool mk8_mods_detail_back(void) {
    if (!mk8_mods_depth()) return false;
    confirm_restart = restart_failed = mod_write_failed = false;
    g_mod = -1;
    return true;
}

static bool mod_matches(const char *value) {
    if (!*mod_search) return true;
    for (; *value; ++value)
        if (!strncasecmp(value, mod_search, strlen(mod_search))) return true;
    return false;
}

static void mod_info(const char *label, const char *value, const char *help) {
    opt_disable_next();
    opt_action(label, value, help, false);
}

static const char *mod_text(const char *en, const char *pt, const char *es) {
    return mk8_menu_text(mk8_menu_language(),en,pt,es);
}

static const char *mod_status(const UserMod &m) {
    if (!m.has_romfs || !m.nfiles) return mod_text("No files","Sem arquivos","Sin archivos");
    return m.enabled ? mod_text("Enabled","Ativado","Activado") : mod_text("Disabled","Desativado","Desactivado");
}

static void mod_details(int i, int count, const UserMod &m) {
    const char *order = mod_text("Later mods win for shared files.","O último mod vence nos arquivos comuns.","El último mod gana en archivos comunes.");
    bool usable=m.has_romfs && m.nfiles;
    if (usable) {
        const char *help=m.enabled ? mod_text("Disable. Restart to apply.","Desative e reinicie para aplicar.","Desactiva y reinicia para aplicar.") :
                                     mod_text("Enable. Restart to apply.","Ative e reinicie para aplicar.","Activa y reinicia para aplicar.");
        if (opt_action(m.name,mod_status(m),help,false))
            mod_write_failed=!usermods_set_enabled(i,!m.enabled,nullptr,0);
    } else mod_info(m.name,mod_status(m),mod_text("No RomFS files.","Sem arquivos RomFS.","Sin archivos RomFS."));

    // The move service swaps one neighbor at a time. Keep the ends bounded.
    char positions[3][24];
    const char *choices[3];
    int first=i>0 ? i-1 : i, n=0;
    for (int k=first;k<count && k<=i+1;++k) {
        snprintf(positions[n],sizeof positions[n],"%d / %d",k+1,count);
        choices[n]=positions[n];
        ++n;
    }
    int position=i-first;
    if (!usable || count==1) opt_disable_next();
    if (opt_choice(mod_text("Load order","Ordem de carga","Orden de carga"),&position,choices,n,i-first,order,false)) {
        mod_write_failed=!usermods_move(i,first+position-i);
        if (!mod_write_failed) g_mod=first+position;
    }
    if (mod_write_failed)
        mod_info(mod_text("Save failed","Falha ao salvar","Error al guardar"),"",mod_text("Check the mods folder and retry.","Verifique a pasta de mods e tente de novo.","Revisa la carpeta de mods y vuelve a intentarlo."));
    if (m.has_exefs) mod_info(mod_text("Code patches","Patches de código","Parches de código"),mod_text("Unsupported","Sem suporte","Sin soporte"),"");
    if (usable) {
        int shared[128];
        int total=mk8_shared_mods(g_mod,shared,128);
        for (int k=0;k<total;++k) {
            UserMod other;
            if (!usermods_get(shared[k],&other)) continue;
            const char *relation=!m.enabled ? mod_text("Shares files with","Arquivos em comum","Comparte archivos con") :
                shared[k]>g_mod ? mod_text("Overridden by","Substituído por","Sustituido por") :
                                   mod_text("Overrides","Substitui","Sustituye a");
            char value[160];
            snprintf(value,sizeof value,"#%d  %s",shared[k]+1,other.name);
            mod_info(relation,value,order);
        }
        if (!total) mod_info(mod_text("Shared files","Arquivos comuns","Archivos comunes"),mod_text("None","Nenhum","Ninguno"),order);
    }
    if (*m.description) mod_info(mod_text("Description","Descrição","Descripción"),m.description,m.description);
    if (*m.author) mod_info(mod_text("By","Por","Por"),m.author,m.description);
    if (*m.category) mod_info(mod_text("Category","Categoria","Categoría"),m.category,m.description);
    if (*m.version) mod_info(mod_text("Version","Versão","Versión"),m.version,m.description);
    if (*m.license) mod_info(mod_text("Licence","Licença","Licencia"),m.license,m.description);
    if (opt_button(mod_text("Back to installed mods","Voltar aos instalados","Volver a los instalados"),""))
        g_back_used = mk8_mods_detail_back();
}

void mods_page(void) {
    if (!mk8_collecting_rows() && (ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight,false) ||
            ImGui::IsKeyPressed(ImGuiKey_Escape,false)) && mk8_mods_detail_back()) {
        g_back_used = true;
        return;
    }
    if (confirm_restart) {
        const char *warning = mod_text("Unsaved progress will be lost.","O progresso não salvo será perdido.","Se perderá el progreso sin guardar.");
        if (opt_button(mod_text("Cancel","Cancelar","Cancelar"),warning)) { mk8_mods_detail_back(); return; }
        if (mk8_menu_exit_ready(opt_button(mod_text("Yes, restart the game","Sim, reiniciar","Sí, reiniciar"),warning),restart_failed)) {
            mk8_mods_detail_back();
            rt_request_reboot(1 /* RT_REBOOT_GAME */);
            menu_close();
        }
        return;
    }
    int count = usermods_count();
    UserMod m;
    if (g_mod>=0) {
        if (!usermods_get(g_mod,&m)) { mk8_mods_detail_back(); return; }
        ImGui::PushID(m.id);
        mod_details(g_mod,count,m);
        ImGui::PopID();
        return;
    }
    if (*usermods_crash_note())
        mod_info(mod_text("Disabled after a crash","Desativados após falha","Desactivados tras un fallo"),usermods_crash_note(),"");
    if (usermods_changed_since_start() && opt_button(mod_text("Restart the game to apply","Reiniciar para aplicar","Reiniciar para aplicar"),
            mod_text("Changes pending.","Alterações pendentes.","Cambios pendientes."))) {
        confirm_restart=true;
        return;
    }
    const char *manage = mod_text("Use Additional Content in the launcher.","Use Conteúdo adicional no launcher.","Usa Contenido adicional en el launcher.");
    if (!count) { mod_info(mod_text("No mods installed","Nenhum mod instalado","No hay mods instalados"),"",manage); return; }
    opt_text(mod_text("Search installed","Buscar instalados","Buscar instalados"),mod_search,sizeof mod_search,
             mod_text("Name, author, category","Nome, autor, categoria","Nombre, autor, categoría"),
             mod_text("Search by name, author or category.","Busque por nome, autor ou categoria.","Busca por nombre, autor o categoría."));
    if (*mod_search && opt_button(mod_text("Clear search","Limpar busca","Borrar búsqueda"),"")) mod_search[0]=0;
    bool found=false;
    for (int i=0;i<count;++i) {
        if (!usermods_get(i,&m) || !(mod_matches(m.name) || mod_matches(m.author) || mod_matches(m.category))) continue;
        found=true;
        char status[48];
        snprintf(status,sizeof status,"#%d  ·  %s",i+1,mod_status(m));
        ImGui::PushID(m.id);
        if (opt_action(m.name,status,mod_text("Open details. Later mods take priority.","Detalhes. O último mod tem prioridade.","Detalles. El último mod tiene prioridad."),false)) g_mod=i;
        ImGui::PopID();
    }
    if (!found) mod_info(mod_text("No matches","Sem resultados","Sin resultados"),"","");
}
