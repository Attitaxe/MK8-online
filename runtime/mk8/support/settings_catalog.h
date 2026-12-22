#pragma once
#include <stddef.h>
#include "input_bind.h"
#include "ui/menu_language.h"
#ifdef __cplusplus
extern "C" {
#endif
#include "settings.h"
#ifdef __cplusplus
}
#endif

static const int mk8_menu_bind_order[]={
    BIND_A,BIND_B,BIND_X,BIND_Y,BIND_L,BIND_R,BIND_ZL,BIND_ZR,BIND_PLUS,BIND_MINUS,BIND_UP,BIND_DOWN,
    BIND_LEFT,BIND_RIGHT,BIND_LSTICK,BIND_RSTICK,BIND_LS_UP,BIND_LS_DOWN,BIND_LS_LEFT,BIND_LS_RIGHT,
    BIND_RS_UP,BIND_RS_DOWN,BIND_RS_LEFT,BIND_RS_RIGHT
};

enum { MK8_MENU_VIDEO, MK8_MENU_AUDIO, MK8_MENU_CONTROLS, MK8_MENU_GRAPHICS=4,
       MK8_MENU_GAMEPLAY, MK8_MENU_INTERFACE, MK8_MENU_ADVANCED };
enum { MK8_MENU_ALWAYS, MK8_MENU_ON_RESTART, MK8_MENU_ON_RELAUNCH };
enum { MK8_MENU_TOGGLE, MK8_MENU_CHOICE, MK8_MENU_NUMBER, MK8_MENU_INFO, MK8_MENU_ACTION };

#ifdef _WIN32
#define MK8_DUALSENSE_FIELD(T) \
    T(DUALSENSE_HD, CONTROLS, "DualSense HD Rumble (USB)", dualsense_hd, false, ALWAYS, "Downloads RenHDrum on launch (~1 MB).", \
      "Baixa RenHDrum ao abrir o jogo (~1 MB).","Descarga RenHDrum al iniciar (~1 MB).")
#else
#define MK8_DUALSENSE_FIELD(T)
#endif

// Ordered like the Native pages. Other renderers can group the same options differently.
#define MK8_MENU_FIELDS(T,C,S) \
    C(ASPECT, VIDEO, "Aspect ratio", aspect, aspects, NULL, 1, ALWAYS, "Up to 32:9 in supported single views.", \
      "Até 32:9 em telas únicas compatíveis.","Hasta 32:9 en vistas individuales.") \
    S(CAMERA_DISTANCE, GAMEPLAY, "Driving camera distance", NUMBER, "Forward and rear views. 100% is stock.", \
      "Frente e ré. Padrão de 100%.","Frente y atrás. 100% por defecto.") \
    T(SPLIT_SCREEN_60FPS, GAMEPLAY, "Split-screen 60 FPS", split_screen_60fps, false, ALWAYS, "Target 60 FPS per view with 3-8 players.", \
      "Alvo de 60 FPS por tela com 3 a 8.","Busca 60 FPS por vista con 3 a 8.") \
    T(BLOOM, GRAPHICS, "Bloom", bloom, true, ALWAYS, "Add a glow around bright objects.", \
      "Adiciona brilho ao redor de luzes.","Añade un halo a objetos luminosos.") \
    T(FULLSCREEN, VIDEO, "Fullscreen", fullscreen, false, ALWAYS, "F11 also toggles fullscreen.", \
      "F11 também alterna a tela cheia.","F11 alterna la pantalla completa.") \
    T(AUTO_HIDE_CURSOR, VIDEO, "Auto-hide cursor", auto_hide_cursor, true, ALWAYS, "Hide pointer when idle in fullscreen.", \
      "Oculta o cursor parado em tela cheia.","Oculta el cursor inactivo en pantalla.") \
    T(FRAME_SKIPPING, ADVANCED, "Frame skipping", frame_skipping, false, ALWAYS, "Reuse views when rendering falls behind.", \
      "Reutiliza imagens em caso de atraso.","Reutiliza imágenes si hay retrasos.") \
    T(SHOW_FPS, INTERFACE, "Show FPS", show_fps, false, ALWAYS, "Show FPS in the screen corner.", \
      "Mostra os FPS no canto da tela.","Muestra los FPS en la esquina.") \
    T(SHOW_MEMORY, INTERFACE, "Show memory use", show_memory, false, ALWAYS, "Show runtime memory usage.", \
      "Mostra a memória usada pelo jogo.","Muestra el uso de memoria del juego.") \
    C(RESOLUTION, GRAPHICS, "Internal resolution", res_mode, resolutions, resolution_values, 3, ALWAYS, "Higher values use more GPU memory.", \
      "Valores altos usam mais memória da GPU.","Más resolución usa más memoria de GPU.") \
    S(UPSCALER, GRAPHICS, "Upscaler", CHOICE, "Used below the display resolution.", \
      "Para resoluções menores que a da tela.","Para resoluciones bajo la de pantalla.") \
    C(ANTIALIAS, GRAPHICS, "Anti-aliasing", antialias, antialias, NULL, 0, ALWAYS, "Smooth jagged edges with SMAA.", \
      "Suaviza serrilhados com SMAA.","Suaviza los bordes con SMAA.") \
    C(ANISOTROPY, GRAPHICS, "Anisotropic filtering", anisotropy, anisotropy, anisotropy_values, 0, ON_RELAUNCH, "Close and relaunch to apply.", \
      "Feche e abra o jogo para aplicar.","Cierra y abre el juego para aplicar.") \
    C(FRAME_GEN, GRAPHICS, "Frame generation", frame_gen, framegen, NULL, 0, ALWAYS, "Built-in 120 FPS if no provider runs.", \
      "120 FPS internos sem provedor ativo.","120 FPS internos sin proveedor activo.") \
    T(SKIP_INTRO, GAMEPLAY, "Skip intro", skip_intro, false, ON_RESTART, "Skip logos on the next launch.", \
      "Pula os logos na próxima abertura.","Omite los logotipos al volver a abrir.") \
    S(SHADERS, ADVANCED, "Shader preparation", INFO, "Prepares shaders in background.", \
      "Prepara shaders em segundo plano.","Prepara shaders en segundo plano.") \
    T(AHEAD_FAST, ADVANCED, "Full-speed shaders", ahead_fast, false, ON_RESTART, "All CPU cores; next launch.", \
      "Usa todos os núcleos ao reiniciar.","Usa todos los núcleos al reiniciar.") \
    C(THEME, INTERFACE, "Menu theme", theme, themes, theme_values, 0, ALWAYS, "Changes the menu and notifications.", \
      "Altera o menu e as notificações.","Cambia el menú y las notificaciones.") \
    S(VOLUME, AUDIO, "Master Volume", NUMBER, "Adjust the game audio level.", \
      "Ajusta o volume do jogo.","Ajusta el volumen del juego.") \
    T(REVERB, AUDIO, "Reverb", reverb, true, ALWAYS, "Enable the game's room reverb.", \
      "Ativa a reverberação do ambiente.","Activa la reverberación ambiental.") \
    T(MOVIE_AUDIO, AUDIO, "Movie audio", movie_audio, true, ALWAYS, "Used by the next movie.", \
      "Vale a partir do próximo vídeo.","Se aplica al siguiente vídeo.") \
    T(COURSE_MUSIC, AUDIO, "Course music", course_music, true, ALWAYS, "Off silences track and Super Star music.", \
      "Desliga a música da pista e da estrela.","Silencia la música de pista y estrella.") \
    T(MUTE_IN_BACKGROUND, AUDIO, "Mute in background", mute_in_background, false, ALWAYS, "Mute while another app has focus.", \
      "Silencia ao usar outro aplicativo.","Silencia al usar otra aplicación.") \
    C(LANGUAGE, INTERFACE, "Game language", language, g_language_names, NULL, LANG_AUTO, ON_RESTART, "Applies after restarting the game.", \
      "Vale após reiniciar o jogo.","Se aplica al reiniciar el juego.") \
    C(PROMPTS, CONTROLS, "Button icons", prompts, prompts, NULL, PROMPTS_AUTO, ALWAYS, "Choose controller button icons.", \
      "Escolha os ícones dos botões.","Elige los iconos de los botones.") \
    S(RUMBLE_INTENSITY, CONTROLS, "Rumble intensity", NUMBER, "0% turns rumble off for all players.", \
      "0% desativa a vibração para todos.","0% desactiva la vibración para todos.") \
    MK8_DUALSENSE_FIELD(T) \
    S(STICK_DEADZONE, CONTROLS, "Stick dead zone", NUMBER, "Ignore small analog stick movements.", \
      "Ignora leves movimentos dos analógicos.","Ignora movimientos leves de la palanca.") \
    T(HOME_OPENS_MENU, CONTROLS, "Home opens settings", home_opens_menu, true, ALWAYS, "When off, use Select+Start instead.", \
      "Se desativado, use Select+Start.","Si se desactiva, usa Select+Start.") \
    S(DEVICE, CONTROLS, "Mapping device", CHOICE, "Choose bindings to edit.", \
      "Escolha os comandos a editar.","Elige los controles que editar.") \
    S(RESET, CONTROLS, "Reset these bindings", ACTION, "Restore this device's defaults.", \
      "Restaura os comandos deste dispositivo.","Restaura controles del dispositivo.") \
    C(AUDIO_CHANNELS, AUDIO, "Audio Output", audio_channels, channels, NULL, 1, ON_RELAUNCH, "Close and relaunch to apply.", \
      "Feche e abra o jogo para aplicar.","Cierra y abre el juego para aplicar.")

#define MK8_FIELD_ID(id, ...) MK8_MENU_##id,
enum Mk8MenuField { MK8_MENU_FIELDS(MK8_FIELD_ID,MK8_FIELD_ID,MK8_FIELD_ID) MK8_MENU_FIELD_COUNT };
#undef MK8_FIELD_ID

static const int mk8_menu_quick[]={
    MK8_MENU_SHOW_FPS, MK8_MENU_SHOW_MEMORY, MK8_MENU_FULLSCREEN, MK8_MENU_MUTE_IN_BACKGROUND, MK8_MENU_VOLUME
};

typedef struct {
    const char *label;
    Mk8MenuLabel help;
    int group, kind, availability;
    bool *toggle;
    int *choice;
    const char *const *names;
    const int *values;
    int count, default_index;
} Mk8MenuOption;

static inline const Mk8MenuOption *mk8_menu_option(int id) {
    static const char *const channels[]={"Auto","Stereo","5.1 Surround"};
    static const char *const themes[]={"Native","Neon","Glacier","Ember"};
    static const int theme_values[]={THEME_NATIVE,THEME_NEON,THEME_GLACIER,THEME_EMBER};
    static const char *const aspects[]={"Stretch","Original 16:9","Ultrawide (experimental)"};
    static const char *const resolutions[]={"25%","50%","75%","Match display","Dynamic","1x (1080p)","2x","3x","4x"};
    static const int resolution_values[]={RES_Q25,RES_Q50,RES_Q75,RES_MATCH,RES_DYNAMIC,1,2,3,4};
    static const char *const antialias[]={"Off","SMAA"};
    // (#311) "Game default" keeps the anisotropy each sampler asks for; the others raise mipmapped textures to it.
    static const char *const anisotropy[]={"Game default","2x","4x","8x","16x"};
    static const int anisotropy_values[]={0,2,4,8,16};
    static const char *const framegen[]={"Off","120 FPS"
#ifdef __APPLE__
        ,"120 FPS (replay)"
#endif
    };
    static const char *const prompts[]={"Auto","Nintendo","Xbox","PlayStation"};
#define MK8_TOGGLE(id,group,label,field,def,rule,...) \
    {label,{__VA_ARGS__},MK8_MENU_##group,MK8_MENU_TOGGLE,MK8_MENU_##rule,&g_settings.field,NULL,NULL,NULL,2,def},
#define MK8_CHOICE(id,group,label,field,names,values,def,rule,...) \
    {label,{__VA_ARGS__},MK8_MENU_##group,MK8_MENU_CHOICE,MK8_MENU_##rule,NULL,&g_settings.field,names,values,(int)(sizeof(names)/sizeof(*(names))),def},
#define MK8_SPECIAL(id,group,label,kind,...) \
    {label,{__VA_ARGS__},MK8_MENU_##group,MK8_MENU_##kind,MK8_MENU_ALWAYS,NULL,NULL,NULL,NULL,0,0},
    static const Mk8MenuOption options[]={MK8_MENU_FIELDS(MK8_TOGGLE,MK8_CHOICE,MK8_SPECIAL)};
#undef MK8_TOGGLE
#undef MK8_CHOICE
#undef MK8_SPECIAL
    return (unsigned)id<MK8_MENU_FIELD_COUNT ? &options[id] : NULL;
}

static inline int mk8_menu_choice_index(int id) {
    const Mk8MenuOption *option=mk8_menu_option(id);
    int value=*option->choice;
#ifndef __APPLE__
    // Vulkan uses its normal 120 FPS path for an INI copied from Metal in replay mode.
    if(id==MK8_MENU_FRAME_GEN && value==FRAMEGEN_REPLAY) value=FRAMEGEN_120;
#endif
    for(int i=0;i<option->count;i++)
        if(value==(option->values ? option->values[i] : i)) return i;
    return -1;
}

static inline bool mk8_menu_option_enabled(int id, bool main_menu) {
    const Mk8MenuOption *o=mk8_menu_option(id);
    return o && o->kind!=MK8_MENU_INFO &&
        (o->availability==MK8_MENU_ALWAYS || main_menu);
}

static inline bool mk8_menu_restart_needed(const Settings *boot) {
#define MK8_COMPARE(id,group,label,field,def,rule,...) if (MK8_MENU_##rule==MK8_MENU_ON_RESTART && g_settings.field!=boot->field) return true;
#define MK8_COMPARE_CHOICE(id,group,label,field,names,values,def,rule,...) MK8_COMPARE(id,group,label,field,def,rule,__VA_ARGS__)
#define MK8_IGNORE(...)
    MK8_MENU_FIELDS(MK8_COMPARE,MK8_COMPARE_CHOICE,MK8_IGNORE)
#undef MK8_IGNORE
#undef MK8_COMPARE_CHOICE
#undef MK8_COMPARE
    return false;
}
#undef MK8_MENU_FIELDS
