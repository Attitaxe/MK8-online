#pragma once
#include "menu_language.h"

typedef struct { int group; Mk8MenuLabel label,tip; } Mk8StockRowLabel;
static const Mk8MenuLabel mk8_progress_warning={
    "Unsaved progress will be lost.","O progresso não salvo será perdido.","Se perderá el progreso sin guardar."
};
static const Mk8StockRowLabel mk8_stock_labels[]={
    {MENU_ACCOUNT, {"Online backend","Serviço online","Servicio en línea"},{"Applies after a restart.","Reinicie o jogo para aplicar.","Reinicia el juego para aplicar."}},
    {MENU_ACCOUNT, {"Restart the game now","Reiniciar o jogo agora","Reiniciar el juego ahora"},mk8_progress_warning},
    {MENU_ACCOUNT, {"Nextendo account","Conta Nextendo","Cuenta Nextendo"},{}},  // Keep service errors.
    {MENU_ACCOUNT, {"Cancel sign-in","Cancelar login","Cancelar inicio de sesión"},{"Stop waiting for browser sign-in.","Cancelar a espera pelo navegador.","Dejar de esperar al navegador."}},
    {MENU_ACCOUNT, {"Sign out","Sair da conta","Cerrar sesión"},{"Sign out of this device.","Sair da conta neste dispositivo.","Cerrar sesión en este dispositivo."}},
};
