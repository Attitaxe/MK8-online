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

static void mod_details(int i, int count, const UserMod &m) {
    char priority[32], conflicts[384];
    snprintf(priority,sizeof priority,"%d / %d",i+1,count);
    const char *order = mod_text("Later mods win for shared files.","O último mod tem prioridade nos arquivos comuns.","El último mod tiene prioridad en archivos comunes.");
    mod_info("Mod",m.name,m.description);
    if (mod_write_failed)
        mod_info(mod_text("Save failed","Falha ao salvar","Error al guardar"),"",mod_text("Check the mods folder and retry.","Verifique a pasta de mods e tente de novo.","Revisa la carpeta de mods y vuelve a intentarlo."));
    bool on = m.enabled;
    if (!m.has_romfs) opt_disable_next();
    if (opt_toggle(mod_text("Enabled","Ativado","Activado"),&on,false,m.has_romfs ?
            mod_text("Applies after restarting.","Aplicado ao reiniciar.","Se aplica al reiniciar.") :
            mod_text("No RomFS files.","Sem arquivos RomFS.","Sin archivos RomFS.")))
        mod_write_failed = !usermods_set_enabled(i,on,nullptr,0);
    mod_info(mod_text("Priority","Prioridade","Prioridad"),priority,order);
    if (i==0) opt_disable_next();
    if (opt_button(mod_text("Load earlier","Carregar antes","Cargar antes"),order)) {
        mod_write_failed = !usermods_move(i,-1);
        if (!mod_write_failed) --g_mod;
    }
    if (i+1==count) opt_disable_next();
    if (opt_button(mod_text("Load later","Carregar depois","Cargar después"),order)) {
        mod_write_failed = !usermods_move(i,1);
        if (!mod_write_failed) ++g_mod;
    }
    if (usermods_conflicts(g_mod,conflicts,sizeof conflicts))
        mod_info(mod_text("Shared files","Arquivos comuns","Archivos comunes"),conflicts,order);
    if (*m.author) mod_info(mod_text("By","Por","Por"),m.author,m.description);
    if (*m.category) mod_info(mod_text("Category","Categoria","Categoría"),m.category,m.description);
    if (*m.version) mod_info(mod_text("Version","Versão","Versión"),m.version,m.description);
    if (*m.license) mod_info(mod_text("Licence","Licença","Licencia"),m.license,m.description);
    if (m.has_exefs) mod_info(mod_text("Code patches","Patches de código","Parches de código"),mod_text("Unsupported","Sem suporte","Sin soporte"),"");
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
    if (!count) { mod_info(mod_text("None yet","Nenhum mod","Sin mods"),"",manage); return; }
    opt_text(mod_text("Search installed","Buscar instalados","Buscar instalados"),mod_search,sizeof mod_search,
             mod_text("Name, author, category","Nome, autor, categoria","Nombre, autor, categoría"),manage);
    bool found=false;
    for (int i=0;i<count;++i) {
        if (!usermods_get(i,&m) || !(mod_matches(m.name) || mod_matches(m.author) || mod_matches(m.category))) continue;
        found=true;
        char status[48];
        snprintf(status,sizeof status,"%d  %s",i+1,m.enabled ? mod_text("On","Sim","Sí") : mod_text("Off","Não","No"));
        ImGui::PushID(m.id);
        if (opt_action(m.name,status,m.description,false)) g_mod=i;
        ImGui::PopID();
    }
    if (!found) mod_info(mod_text("No matches","Sem resultados","Sin resultados"),"","");
}
