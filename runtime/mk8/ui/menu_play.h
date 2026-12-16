#pragma once
#include <stdbool.h>
#include "menu_language.h"

typedef struct {
    bool connected, signed_in, modded, nextendo, infinity, relay, romfs;
    char username[64];
} Mk8PlaySession;

#ifdef __cplusplus
extern "C" {
#endif
void mk8_menu_play_session(Mk8PlaySession *out);
#ifdef __cplusplus
}
#endif

static const Mk8MenuLabel mk8_play_back = {"Back to game", "Voltar ao jogo", "Volver al juego"};
static const Mk8MenuLabel mk8_play_open_nextendo = {"Open Nextendo", "Abrir Nextendo", "Abrir Nextendo"};
static const Mk8MenuLabel mk8_play_account_label = {"Account", "Conta", "Cuenta"};
static const Mk8MenuLabel mk8_play_content_label = {"Content", "Conteúdo", "Contenido"};

enum Mk8PlayField { PLAY_SESSION, PLAY_ACCOUNT, PLAY_CONTENT, PLAY_INSTRUCTION, PLAY_VERSION };
static inline const char *mk8_menu_play_text(Mk8MenuLanguage lang, const Mk8PlaySession *session, enum Mk8PlayField field) {
    switch (field) {
    case PLAY_SESSION:
        if (session->infinity) return "Infinity";
        if (session->relay) return mk8_menu_text(lang,"LAN relay","Sala LAN","Sala LAN");
        return session->connected ? mk8_menu_text(lang,"Nextendo active","Nextendo ativo","Nextendo activo")
                                  : mk8_menu_text(lang,"Local session","Sessão local","Sesión local");
    case PLAY_ACCOUNT:
        return session->signed_in ? session->username : mk8_menu_text(lang,"signed out of Nextendo","sem login Nextendo","sin sesión en Nextendo");
    case PLAY_CONTENT:
        if (session->romfs) return session->modded ? "CTGP + RomFS" : "RomFS mods";
        return session->modded ? mk8_menu_text(lang,"CTGP / local mod","CTGP / mod local","CTGP / mod local")
                               : mk8_menu_text(lang,"base game","jogo original","juego base");
    case PLAY_INSTRUCTION:
        if (session->infinity) return mk8_menu_text(lang,"Select Online Play in the game.","Selecione Jogo online no jogo.","Elige Juego en línea en el juego.");
        if (session->relay) return mk8_menu_text(lang,"Select LAN Play in the game.","Escolha o modo LAN no jogo.","Elige el modo LAN en el juego.");
        if (!session->nextendo) return mk8_menu_text(lang,"Launcher: Online > Steam or Infinity.","Launcher: Online > Steam ou Infinity.","Launcher: En línea > Steam o Infinity.");
        return session->connected
            ? mk8_menu_text(lang,"Back in the game, select Online Play.","Volte ao jogo e selecione Online Play.","Vuelve al juego y elige Juego en línea.")
            : mk8_menu_text(lang,"Nextendo is unavailable.","Nextendo indisponível.","Nextendo no está disponible.");
    case PLAY_VERSION:
        return "MK8 Deluxe 4.0.1";
    }
    return "";
}
