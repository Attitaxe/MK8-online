static bool g_back_used;
static int g_mod = -1;
static bool confirm_restart, restart_failed, mod_write_failed;
static char mod_search[96];
static bool presets_open;
static int preset_slot, preset_confirm, preset_status, preset_enabled;
static char preset_names[3][MK8_PRESET_NAME], preset_edit[MK8_PRESET_NAME];

bool mods_page_used_back(void) {
    bool used = g_back_used;
    g_back_used = false;
    return used;
}

extern "C" unsigned mk8_mods_depth(void) {
    return presets_open ? (preset_confirm ? 2 : 1) : confirm_restart || g_mod >= 0;
}

extern "C" bool mk8_mods_detail_back(void) {
    if (!mk8_mods_depth()) return false;
    if (preset_confirm) { preset_confirm=0; return true; }
    presets_open=false;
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

static const char *variant_help() {
    return mod_text("Reopen the game from the launcher.","Reabra o jogo pelo launcher.","Abre el juego desde el launcher.");
}

static const char *mod_status(const UserMod &m) {
    if (!m.has_romfs || !m.nfiles) return mod_text("No files","Sem arquivos","Sin archivos");
    return m.enabled ? mod_text("Enabled","Ativado","Activado") : mod_text("Disabled","Desativado","Desactivado");
}

static void mod_details(int i, int count, const UserMod &m) {
    const char *order = m.variant ? variant_help() : mod_text("Later mods win for shared files.","O último mod vence nos arquivos comuns.","El último mod gana en archivos comunes.");
    bool usable=m.has_romfs && m.nfiles;
    if (usable) {
        const char *help=m.enabled ? mod_text("Disable. Restart to apply.","Desative e reinicie para aplicar.","Desactiva y reinicia para aplicar.") :
                                     mod_text("Enable. Restart to apply.","Ative e reinicie para aplicar.","Activa y reinicia para aplicar.");
        if (opt_action(m.name,mod_status(m),m.variant ? variant_help() : help,false))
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
    if (usable && !m.variant) {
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

static void edit_preset() {
    preset_status=0;
    snprintf(preset_edit,sizeof preset_edit,"%s",preset_names[preset_slot]);
}

static void mod_presets() {
    char *saved=preset_names[preset_slot];
    if (preset_confirm) {
        bool saving=preset_confirm==MK8_PRESET_SAVE;
        const char *help=!saving ? mod_text("Replace current order and toggles?","Substituir ordem e seleção atuais?","¿Cambiar orden y selección actuales?") :
            *saved ? mod_text("Replace this saved preset?","Substituir este perfil?","¿Reemplazar este perfil?") :
            mod_text("Save order and enabled mods?","Salvar ordem e mods ativos?","¿Guardar orden y mods activos?");
        if (opt_button(mod_text("Cancel","Cancelar","Cancelar"),help)) { preset_confirm=0; return; }
        const char *action=saving ? mod_text("Save preset","Salvar perfil","Guardar perfil") :
            mod_text("Load preset","Carregar perfil","Cargar perfil");
        if (opt_action(action,saving ? preset_edit : saved,help,false)) {
            bool ok=mk8_mod_preset(preset_slot,preset_confirm,saving ? preset_edit : saved);
            if (ok) {
                if (saving) strcpy(saved,preset_edit);
                else edit_preset();
                preset_enabled=0;
                int count=usermods_count();
                for (int i=0;i<count;i++) {
                    UserMod mod;
                    if (usermods_get(i,&mod) && mod.enabled) preset_enabled++;
                }
            }
            preset_status=ok ? preset_confirm : -preset_confirm;
            preset_confirm=0;
        }
        return;
    }
    const char *slots[]={"1 / 3","2 / 3","3 / 3"};
    if (opt_choice(mod_text("Preset slot","Perfil","Perfil"),&preset_slot,slots,3,0,
                   mod_text("Saves mod order and enabled mods.","Salva ordem e mods ativos.","Guarda orden y mods activos."))) {
        edit_preset();
        return;
    }
    if (!*saved) opt_disable_next();
    if (opt_action(mod_text("Load preset","Carregar perfil","Cargar perfil"),
                   *saved ? saved : mod_text("Empty","Vazio","Vacío"),
                   mod_text("Requires the same installed mods.","Requer os mesmos mods instalados.","Requiere los mismos mods."),false))
        preset_confirm=MK8_PRESET_LOAD;
    opt_text(mod_text("Preset name","Nome do perfil","Nombre del perfil"),preset_edit,sizeof preset_edit,
             mod_text("Name","Nome","Nombre"),mod_text("Optional name for this slot.","Nome opcional do perfil.","Nombre opcional del perfil."));
    if (opt_button(mod_text("Save current setup","Salvar seleção atual","Guardar selección actual"),
                   mod_text("Saves the full list, even in search.","Salva tudo, mesmo com busca ativa.","Guarda todo, incluso al buscar."))) {
        if (!*preset_edit) snprintf(preset_edit,sizeof preset_edit,"%s %d",mod_text("Preset","Perfil","Perfil"),preset_slot+1);
        preset_confirm=MK8_PRESET_SAVE;
    }
    if (preset_status>0) {
        char summary[64];
        snprintf(summary,sizeof summary,"%d / %d %s",preset_enabled,usermods_count(),
                 mod_text("enabled","ativos","activos"));
        const char *label=preset_status==MK8_PRESET_SAVE ? mod_text("Preset saved","Perfil salvo","Perfil guardado") :
            mod_text("Preset loaded","Perfil carregado","Perfil cargado");
        mod_info(label,summary,mk8_variants_changed() ? variant_help() :
                 mod_text("Return to Mods to restart if needed.","Volte a Mods para reiniciar.","Vuelve a Mods para reiniciar."));
    }
    if (preset_status<0) mod_info(mod_text("Preset failed","Falha no perfil","Error de perfil"),
        mod_text("No changes","Sem alterações","Sin cambios"),
        mod_text("Check installed mods and folder access.","Confira mods e acesso à pasta.","Revisa los mods y los permisos."));
}

void mods_page(void) {
    if (!mk8_collecting_rows() && (ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight,false) ||
            ImGui::IsKeyPressed(ImGuiKey_Escape,false)) && mk8_mods_detail_back()) {
        g_back_used = true;
        return;
    }
    if (presets_open) { mod_presets(); return; }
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
    if (mk8_variants_changed())
        mod_info(mod_text("Variant changes","Alterações de variantes","Cambios de variantes"),
                 mod_text("Relaunch required","Reabrir o jogo","Volver a abrir el juego"),variant_help());
    else if (usermods_changed_since_start() && opt_button(mod_text("Restart the game to apply","Reiniciar para aplicar","Reiniciar para aplicar"),
            mod_text("Changes pending.","Alterações pendentes.","Cambios pendientes."))) {
        confirm_restart=true;
        return;
    }
    const char *manage = mod_text("Use Additional Content in the launcher.","Use Conteúdo adicional no launcher.","Usa Contenido adicional en el launcher.");
    if (!count) { mod_info(mod_text("No mods installed","Nenhum mod instalado","No hay mods instalados"),"",manage); return; }
    if (opt_button(mod_text("Mod presets","Perfis de mods","Perfiles de mods"),
                   mod_text("Save or load a mod setup.","Salve ou carregue os mods.","Guarda o carga una selección."))) {
        for (int i=0;i<3;i++)
            if (!mk8_mod_preset(i,MK8_PRESET_READ,preset_names[i])) preset_names[i][0]=0;
        presets_open=true;
        edit_preset();
        return;
    }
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
        if (opt_action(m.name,status,m.variant ? variant_help() :
                       mod_text("Open details. Later mods take priority.","Detalhes. O último mod tem prioridade.","Detalles. El último mod tiene prioridad."),false)) g_mod=i;
        ImGui::PopID();
    }
    if (!found) mod_info(mod_text("No matches","Sem resultados","Sin resultados"),"","");
}
