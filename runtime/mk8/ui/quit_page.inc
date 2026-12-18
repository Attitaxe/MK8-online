static int mk8_quit_choice;
static bool mk8_quit_save_failed, mk8_quit_consumed_back;
// Only the windowed supervisor understands these two statuses (server.rs).
static int mk8_quit_code;
extern "C" int mk8_quit_status(void) { return __atomic_load_n(&mk8_quit_code,__ATOMIC_ACQUIRE); }

static bool mk8_quit_detail_back(void) {
    bool pending=mk8_quit_choice!=0 || mk8_quit_consumed_back;
    mk8_quit_choice=0; mk8_quit_consumed_back=mk8_quit_save_failed=false;
    return pending;
}
static void tab_quit(float scale, bool in_game) {
    enum { Restart=1, Launcher, Desktop };
    const bool windowed=getenv("MK8_LAUNCHER_QUIT")!=nullptr;
    const auto lang=mk8_menu_language();
    auto tr=[lang](const char *en,const char *pt,const char *es) { return mk8_menu_text(lang,en,pt,es); };
    int &ask=mk8_quit_choice;
    mk8_quit_consumed_back=!mk8_collecting_rows() && ask && (ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight,false) || ImGui::IsKeyPressed(ImGuiKey_Escape,false));
    if (mk8_quit_consumed_back) ask=0;
    opt_begin("##quit",scale);
    opt_section(tr("Quit","Sair","Salir"));
    if (!ask) {
        mk8_quit_save_failed=false;
        if (!in_game) opt_disable_next();
        if (opt_action(tr("Restart Game","Reiniciar jogo","Reiniciar juego"),"",
            tr("Restart to apply settings and mods.","Reinicia e aplica ajustes e mods.","Reinicia y aplica ajustes y mods."))) ask=Restart;
        if (windowed && opt_action(tr("Return to Launcher","Voltar ao launcher","Volver al launcher"),"",
            tr("Close the game and show the launcher.","Fecha o jogo e mostra o launcher.","Cierra el juego y abre el launcher."))) ask=Launcher;
        if (opt_action(tr("Quit to Desktop","Sair para a área de trabalho","Salir al escritorio"),"",
            windowed ? tr("Close the game and launcher.","Fecha o jogo e o launcher.","Cierra el juego y el launcher.")
                     : tr("Close the game.","Fecha o jogo.","Cierra el juego."))) ask=Desktop;
    } else {
        const char *warning=mk8_menu_label(lang,mk8_progress_warning);
        const char *yes=ask==Restart ? tr("Yes, restart the game","Sim, reiniciar","Sí, reiniciar")
                       : ask==Launcher ? tr("Yes, return to launcher","Sim, voltar ao launcher","Sí, volver al launcher")
                       : tr("Yes, quit to Desktop","Sim, sair","Sí, salir");
        if (opt_action(tr("Cancel","Cancelar","Cancelar"),"",warning)) {
            ask=0; mk8_quit_consumed_back=true;
        } else if (mk8_menu_exit_ready(opt_action(yes,"",warning),mk8_quit_save_failed)) {
            if (ask==Restart) {
                rt_request_reboot(1 /* RT_REBOOT_GAME */);
                set_open(false);
            } else {
                __atomic_store_n(&mk8_quit_code,windowed ? (ask==Launcher ? 81 : 82) : 0,__ATOMIC_RELEASE);
                SDL_Event q = {};
                q.type=SDL_EVENT_QUIT;
                SDL_PushEvent(&q);
            }
            ask=0;
        }
    }
    opt_end();
}
