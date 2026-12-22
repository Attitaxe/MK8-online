#pragma once
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

typedef enum { MK8_MENU_EN, MK8_MENU_PT, MK8_MENU_ES } Mk8MenuLanguage;

static inline Mk8MenuLanguage mk8_menu_language(void) {
    const char *code = getenv("MK8_SETTINGS_LANGUAGE");
    if (code && !strcmp(code, "pt-BR")) return MK8_MENU_PT;
    if (code && !strcmp(code, "es")) return MK8_MENU_ES;
    return MK8_MENU_EN;
}

static inline const char *mk8_menu_text(Mk8MenuLanguage language, const char *en, const char *pt, const char *es) {
    return language == MK8_MENU_PT ? pt : language == MK8_MENU_ES ? es : en;
}

typedef struct { const char *en, *pt, *es; } Mk8MenuLabel;
static inline const char *mk8_menu_label(Mk8MenuLanguage language, Mk8MenuLabel label) {
    return mk8_menu_text(language, label.en, label.pt, label.es);
}

static inline const char *mk8_setting_title(Mk8MenuLanguage lang, const char *label) {
    if (lang==MK8_MENU_EN) return label;
    static const Mk8MenuLabel titles[]={
        {"Menu theme","Tema do menu","Tema del menú"},
        {"Aspect ratio","Proporção da imagem","Relación de aspecto"},
        {"Driving camera distance","Distância da câmera","Distancia de cámara"},
        {"Split-screen 60 FPS","Tela dividida a 60 FPS","Pantalla dividida 60 FPS"},
        {"Bloom","Brilho difuso","Resplandor"},
        {"Fullscreen","Tela cheia","Pantalla completa"},
        {"Auto-hide cursor","Ocultar cursor","Ocultar cursor"},
        {"Frame skipping","Pular quadros","Salto de fotogramas"},
        {"Show FPS","Mostrar FPS","Mostrar FPS"},
        {"Show memory use","Mostrar uso de memória","Mostrar uso de memoria"},
        {"Internal resolution","Resolução interna","Resolución interna"},
        {"Upscaler","Ampliação","Reescalado"},
        {"Anti-aliasing","Suavização de bordas","Suavizado de bordes"},
        {"Anisotropic filtering","Filtro anisotrópico","Filtrado anisotrópico"},
        {"Frame generation","Geração de quadros","Generación de fotogramas"},
        {"Skip intro","Pular introdução","Omitir introducción"},
        {"Shader preparation","Preparação de shaders","Preparación de shaders"},
        {"Full-speed shaders","Shaders em alta velocidade","Shaders a máxima velocidad"},
        {"Master Volume","Volume","Volumen"},
        {"Reverb","Reverberação","Reverberación"},
        {"Movie audio","Áudio dos vídeos","Audio de los vídeos"},
        {"Audio Output","Canais de áudio","Canales de audio"},
        {"Course music","Música das pistas","Música de los circuitos"},
        {"Mute in background","Silenciar em segundo plano","Silenciar en segundo plano"},
        {"Game language","Idioma do jogo","Idioma del juego"},
        {"Button icons","Ícones dos botões","Iconos de botones"},
        {"Rumble intensity","Intensidade da vibração","Intensidad de vibración"},
        {"Stick dead zone","Zona morta do analógico","Zona muerta de la palanca"},
        {"Home opens settings","Home abre os ajustes","Home abre los ajustes"},
        {"Mapping device","Dispositivo de entrada","Dispositivo de entrada"},
        {"Reset these bindings","Redefinir comandos","Restablecer controles"},
        {"Sound","Som","Sonido"}, {"System language","Idioma do sistema","Idioma del sistema"},
        {"Button prompts","Ícones dos botões","Iconos de botones"},
        {"Display","Tela","Pantalla"}, {"Rendering","Renderização","Renderizado"},
        {"Game","Jogo","Juego"},
        {"Controls","Controles","Controles"}, {"Menu","Menu","Menú"},
    };
    for(unsigned i=0;i<sizeof titles/sizeof *titles;i++)
        if(!strcmp(label,titles[i].en)) return mk8_menu_label(lang,titles[i]);
    return label;
}

static inline const char *const *mk8_theme_labels(Mk8MenuLanguage language) {
    static const char *const labels[][4]={
        {"Native","Neon","Glacier","Ember"}, {"Nativo","Neon","Glacial","Brasa"}, {"Nativo","Neón","Glaciar","Ascua"}
    };
    return labels[language];
}
static inline const char *mk8_setting_value(Mk8MenuLanguage lang, const char *value) {
    if (lang==MK8_MENU_EN) return value;
    static const Mk8MenuLabel values[]={
        {"On","Sim","Sí"}, {"Off","Não","No"}, {"Auto","Automático","Automático"},
        {"Stereo","Estéreo","Estéreo"}, {"5.1 Surround","Surround 5.1","Envolvente 5.1"},
        {"Stretch","Esticar","Estirar"},
        {"Ultrawide (experimental)","Ultrapanorâmico (experimental)","Ultrapanorámico (experimental)"},
        {"Match display","Igual à tela","Igual a la pantalla"}, {"Dynamic","Dinâmica","Dinámica"},
        {"Game default","Padrão do jogo","Por defecto del juego"},
        {"Japanese","Japonês","Japonés"}, {"English","Inglês","Inglés"}, {"Spanish","Espanhol","Español"},
        {"French","Francês","Francés"}, {"German","Alemão","Alemán"}, {"Italian","Italiano","Italiano"},
        {"Dutch","Holandês","Neerlandés"}, {"Russian","Russo","Ruso"}, {"Korean","Coreano","Coreano"},
        {"Chinese (Simplified)","Chinês simplificado","Chino simplificado"},
        {"Chinese (Traditional)","Chinês tradicional","Chino tradicional"},
        {"(none)","(nenhum)","(ninguno)"}, {"(unnamed key)","(tecla sem nome)","(tecla sin nombre)"},
        {"Controller","Controle","Mando"}, {"Keyboard","Teclado","Teclado"},
        {"Left stick","Analógico esquerdo","Palanca izquierda"},
        {"Right stick","Analógico direito","Palanca derecha"},
        {"Left stick press","Pressionar analógico E","Pulsar palanca izq."},
        {"Right stick press","Pressionar analógico D","Pulsar palanca der."},
        {"D-pad Up","Direcional para cima","Cruceta arriba"},
        {"D-pad Down","Direcional para baixo","Cruceta abajo"},
        {"D-pad Left","Direcional à esquerda","Cruceta izquierda"},
        {"D-pad Right","Direcional à direita","Cruceta derecha"},
        {"Left stick Up","Analógico E para cima","Palanca izq. arriba"},
        {"Left stick Down","Analógico E para baixo","Palanca izq. abajo"},
        {"Left stick Left","Analógico E à esquerda","Palanca izq. izquierda"},
        {"Left stick Right","Analógico E à direita","Palanca izq. derecha"},
        {"Right stick Up","Analógico D para cima","Palanca der. arriba"},
        {"Right stick Down","Analógico D para baixo","Palanca der. abajo"},
        {"Right stick Left","Analógico D à esquerda","Palanca der. izquierda"},
        {"Right stick Right","Analógico D à direita","Palanca der. derecha"},
    };
    for(unsigned i=0;i<sizeof values/sizeof *values;i++)
        if(!strcmp(value,values[i].en)) return mk8_menu_label(lang,values[i]);
    return value;
}

static inline const char *mk8_shader_status(Mk8MenuLanguage lang, int state) {
    if (state==2) return mk8_menu_text(lang,"Prepared","Pronto","Listo");
    if (state==1) return mk8_menu_text(lang,"Preparing (%d)","Preparando (%d)","Preparando (%d)");
    return mk8_menu_text(lang,"Starts with the game","Inicia com o jogo","Empieza con el juego");
}

enum Mk8MenuPage { MENU_PLAY, MENU_NEXTENDO, MENU_SOCIAL, MENU_SETTINGS, MENU_EXIT, MENU_INSTALLED, MENU_RESUME, MENU_ONLINE, MENU_PAGE_COUNT };
static const Mk8MenuLabel mk8_menu_pages[MENU_PAGE_COUNT] = {
    {"Play","Jogar","Jugar"}, {"Infinity","Infinity","Infinity"}, {"Social","Social","Social"},
    {"Settings","Ajustes","Ajustes"}, {"Quit","Sair","Salir"}, {"Mods","Mods","Mods"},
    {"Resume","Continuar","Continuar"}, {"Online","Online","En línea"}
};

// The online service the menu is about: Nextendo in a game the launcher starts for it, else Infinity.
static inline bool mk8_menu_nextendo(void) {
    const char *enabled = getenv("MK8_NEXTENDO_TEST");
    return enabled && !strcmp(enabled, "1");
}
// A Rustendo game runs on the Infinity network base; the launcher sets RECOMP_RUSTENDO_NAT only for it (rustendo.rs).
static inline bool mk8_menu_rustendo(void) {
    const char *nat = getenv("RECOMP_RUSTENDO_NAT");
    return !mk8_menu_nextendo() && nat && *nat;
}
// `rustendo` is set only where the text names the service; otherwise Rustendo uses the Infinity text.
typedef struct { Mk8MenuLabel nextendo, infinity, rustendo; } Mk8OnlineLabel;
static inline Mk8MenuLabel mk8_online_label(Mk8OnlineLabel label) {
    if (mk8_menu_nextendo()) return label.nextendo;
    return mk8_menu_rustendo() && label.rustendo.en ? label.rustendo : label.infinity;
}
static inline const char *mk8_online_text(Mk8MenuLanguage language, Mk8OnlineLabel label) {
    return mk8_menu_label(language, mk8_online_label(label));
}
static inline Mk8MenuLabel mk8_menu_page(int page) {
    static const Mk8MenuLabel nextendo = {"Nextendo","Nextendo","Nextendo"}, rustendo = {"Rustendo","Rustendo","Rustendo"};
    if (page != MENU_NEXTENDO) return mk8_menu_pages[page];
    return mk8_menu_nextendo() ? nextendo : mk8_menu_rustendo() ? rustendo : mk8_menu_pages[page];
}

enum { HOME_PLAY, HOME_NEXTENDO, HOME_SETTINGS, HOME_EXIT, HOME_COUNT };
static inline unsigned mk8_home_count(bool nextendo) { return nextendo ? HOME_COUNT : 5; }
static inline enum Mk8MenuPage mk8_home_page(unsigned row, bool nextendo) {
    static const enum Mk8MenuPage legacy[]={MENU_PLAY,MENU_NEXTENDO,MENU_SETTINGS,MENU_EXIT};
    static const enum Mk8MenuPage pages[]={MENU_RESUME,MENU_ONLINE,MENU_SETTINGS,MENU_INSTALLED,MENU_EXIT};
    return nextendo ? legacy[row] : pages[row];
}
static inline unsigned mk8_home_row(int page, bool nextendo) {
    if (page==MENU_SOCIAL) page=MENU_NEXTENDO;
    if (!nextendo && page==MENU_NEXTENDO) page=MENU_ONLINE;
    for (unsigned i=0;i<mk8_home_count(nextendo);++i)
        if ((int)mk8_home_page(i,nextendo)==page) return i;
    return 0;
}
#ifdef __cplusplus
extern "C" bool mk8_nextendo_enabled(void);
#else
bool mk8_nextendo_enabled(void);
#endif
static const Mk8MenuLabel mk8_nx_views[]={{"Rooms","Salas","Salas"},{"Friends","Amigos","Amigos"}};

enum Mk8MenuGroup { MENU_QUICK, MENU_VIDEO, MENU_GRAPHICS, MENU_AUDIO, MENU_CONTROLS,
    MENU_GAMEPLAY, MENU_INTERFACE, MENU_ADVANCED, MENU_ACCOUNT, MENU_MODS,
    MENU_SETTINGS_GROUP_COUNT, MENU_QUIT=MENU_SETTINGS_GROUP_COUNT };
static const Mk8MenuLabel mk8_menu_groups[MENU_SETTINGS_GROUP_COUNT] = {
    {"Quick settings","Rápidos","Ajustes rápidos"}, {"Display","Tela","Pantalla"}, {"Graphics","Gráficos","Gráficos"}, {"Audio","Áudio","Audio"},
    {"Controls","Controles","Controles"}, {"Gameplay","Jogabilidade","Jugabilidad"},
    {"Interface","Interface","Interfaz"}, {"Advanced","Avançado","Avanzado"}, {"Account","Conta","Cuenta"}, {"Mods","Mods","Mods"}
};

#ifdef _WIN32
// Both Controls views keep the saved request selectable during setup.
// The value must still make sense when the footer is hidden.
static inline const char *mk8_dualsense_value(bool requested, bool verified) {
    Mk8MenuLanguage lang = mk8_menu_language();
    if (!requested) return mk8_menu_text(lang, "Off", "Desligado", "Desactivado");
    if (verified) return mk8_menu_text(lang, "On", "Ligado", "Activado");
    if (getenv("MK8_RENHDRUM_FAILED"))
        return mk8_menu_text(lang, "Setup failed", "Falha na instalação", "Error de instalación");
    return mk8_menu_text(lang, "Pending", "Pendente", "Pendiente");
}
static inline const char *mk8_dualsense_help(bool requested, bool verified) {
    Mk8MenuLanguage lang = mk8_menu_language();
    if (verified)
        return mk8_menu_text(lang, "RenHDrum installed. USB or SDL fallback.",
            "RenHDrum instalado. USB ou SDL.", "RenHDrum instalado. USB o SDL.");
    if (requested)
        return mk8_menu_text(lang, "Reopen the game from the launcher.",
            "Saia do jogo e abra pelo launcher.", "Sal del juego y ábrelo en el launcher.");
    return mk8_menu_text(lang, "Downloads RenHDrum on launch (~1 MB).",
        "Baixa RenHDrum ao abrir o jogo (~1 MB).", "Descarga RenHDrum al iniciar (~1 MB).");
}
#endif

static inline const char *mk8_menu_save_error(void) {
    return mk8_menu_text(mk8_menu_language(),
        "Settings could not be saved. Check the settings folder, then reopen the Menu and close it to retry.",
        "Não foi possível salvar os ajustes. Verifique a pasta de configurações e abra e feche o Menu para tentar novamente.",
        "No se pudieron guardar los ajustes. Comprueba la carpeta de configuración y vuelve a abrir y cerrar el Menú para reintentar.");
}
