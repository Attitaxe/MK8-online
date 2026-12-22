#include "rt.h"
#include "hle.h"
#include "settings.h"
#include "input_bind.h"
#include "nvn/shader_ahead.h"
#include "nvn/framegen.h"
#include "settings_values.h"
#include "mk8_upscaler_choices.h"
#include <math.h>
#include <stdatomic.h>
#include <SDL3/SDL.h>
#include "paired_input.h"
#include <string.h>

#include "settings_catalog.h"

enum { VOLUME=MK8_MENU_VOLUME, CAMERA_DISTANCE=MK8_MENU_CAMERA_DISTANCE, RUMBLE=MK8_MENU_RUMBLE_INTENSITY,
       SHADERS=MK8_MENU_SHADERS, DEVICE=MK8_MENU_DEVICE, RESET=MK8_MENU_RESET,
       BINDING=MK8_MENU_FIELD_COUNT, MAX_ROWS=BINDING+BIND_KEY_COUNT };
static int mapping_device;
typedef struct { int operation,id,value; } Request;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
enum { REQUEST_LIMIT=32 };
static Request requests[REQUEST_LIMIT+1];  // One terminal close must fit even when all ordinary slots are full.
static unsigned requested;
static Mk8Setting cached[SETTINGS_CATEGORIES][MAX_ROWS];
static int counts[SETTINGS_CATEGORIES];
static _Atomic uint64_t revision;
static _Atomic int saved;
static _Atomic bool capturing;
static _Atomic bool main_menu;
static bool opened,dirty;
static Settings baseline;
static Settings boot_settings;
static bool boot_set;
static int seen_binding=-1;
bool mk8_settings_save_checked(void);
void mk8_settings_window_changed(void);
void renderer_get_scale(float *,float *);
static _Atomic int native_theme = THEME_NATIVE;
bool mk8_settings_input_native(void) { return g_settings.theme == THEME_NATIVE || g_settings.theme >= THEME_NEON; }
bool mk8_settings_style_active(void) { return native_theme == THEME_NATIVE || native_theme >= THEME_NEON; }
int mk8_settings_variant(void) {
    int theme = native_theme;
    return theme >= THEME_NEON && theme <= THEME_EMBER ? 1 + theme - THEME_NEON : 0;
}
void menu_notice(const char *,double);

// SDL display queries belong on the window thread. Keep launch preferences
// separate from edits so a swapchain rebuild or new movie cannot apply half a change.
enum { MONITOR=BINDING+2*BIND_KEY_COUNT, PRESENTATION, OUTPUT, MOTION, CAMERA_VIEW, CALIBRATE, PAD_TEST, GAME_RATE, OUTPUT_RATE, VIEW_RATE };
bool mk8_camera_menu_enabled(void);
unsigned mk8_camera_menu_choice(unsigned seat);
void mk8_camera_f1_step(int direction);

static struct DriftSample {
    SDL_JoystickID pad, partner;
    uint64_t start;
    float peak;
    int samples, result;
} drift;
static struct FrameRates { uint64_t start, game, output; double fps, presented; } rates;

static int displays, presentation;
static char screens[33][48];
static unsigned output, outputs[33];
static int channel_mode=1;
int mk8_audio_mode(void) { return channel_mode; }
static char speakers[33][80];
static int devices;
static _Atomic bool reduced;
bool mk8_reduce_menu_motion(void) { return reduced; }

void mk8_pc_startup(SDL_Window *window) {
    presentation=g_settings.presentation;
    output=g_settings.audio_output;
    channel_mode=g_settings.audio_channels;
    int n=0;
    SDL_DisplayID *ids=SDL_GetDisplays(&n);
    displays=ids ? (n>32 ? 32 : n) : 0;
    for(int i=1;i<=displays;i++) {
        SDL_Rect bounds;
        if(SDL_GetDisplayBounds(ids[i-1],&bounds))
            snprintf(screens[i],sizeof screens[i],"#%d  %d x %d",i,bounds.w,bounds.h);
        else snprintf(screens[i],sizeof screens[i],"#%d",i);
        if(i==g_settings.monitor && !getenv("LARECOMP_HIDDEN") && !getenv("LARECOMP_WINDOW")) {
            int center=SDL_WINDOWPOS_CENTERED_DISPLAY(ids[i-1]);
            if(!SDL_SetWindowPosition(window,center,center) || !SDL_SyncWindow(window)) LOG("[display] %s\n",SDL_GetError());
        }
    }
    SDL_free(ids);
}

const char *mk8_present_request(const char *env) {
    static const char *const modes[]={NULL,"fifo","mailbox","immediate"};
    return env && *env ? env : modes[presentation];
}

// SDL device IDs expire when the game exits. Match the name again on launch.
static unsigned output_key(const char *name) { return name ? SDL_crc32(0,name,strlen(name)) : 0; }
SDL_AudioDeviceID mk8_playback_device(void) {
    if(output) {
        int n=0;
        SDL_AudioDeviceID *ids=SDL_GetAudioPlaybackDevices(&n), selected=0;
        for(int i=0;ids && i<n && !selected;i++)
            if(output_key(SDL_GetAudioDeviceName(ids[i]))==output) selected=ids[i];
        SDL_free(ids);
        if(selected) return selected;
        LOG("[audio] Selected output unavailable, using default\n");
    }
    return SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK;
}

SDL_AudioStream *mk8_open_output(const SDL_AudioSpec *spec) {
    if(output) {
        int n=0;
        SDL_AudioDeviceID *ids=SDL_GetAudioPlaybackDevices(&n);
        SDL_AudioStream *stream=NULL;
        for(int i=0;ids && i<n && !stream;i++)
            if(output_key(SDL_GetAudioDeviceName(ids[i]))==output)
                stream=SDL_OpenAudioDeviceStream(ids[i],spec,NULL,NULL);
        SDL_free(ids);
        if(stream) return stream;
        LOG("[audio] Selected output unavailable, using default\n");
    }
    return SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK,spec,NULL,NULL);
}

static void scan_outputs(void) {
    int n=0;
    SDL_AudioDeviceID *ids=SDL_GetAudioPlaybackDevices(&n);
    devices=0;
    for(int i=0;ids && i<n && devices<32;i++) {
        const char *name=SDL_GetAudioDeviceName(ids[i]);
        unsigned key=output_key(name);
        int k=0;
        while(k<=devices && outputs[k]!=key) k++;
        if(k<=devices) continue;
        outputs[++devices]=key;
        int prefix=snprintf(speakers[devices],sizeof speakers[0],"#%d ",devices);
        SDL_utf8strlcpy(speakers[devices]+prefix,name,sizeof speakers[0]-prefix);
    }
    SDL_free(ids);
}
static int selected_output(void) {
    for(int i=0;i<=devices;i++) if(outputs[i]==g_settings.audio_output) return i;
    return -1;
}
static void pc_step(int id,int step) {
    const char *env=getenv("LARECOMP_VK_PRESENT");
    if(id==PRESENTATION && env && *env) return;
    if(id==CAMERA_VIEW) { mk8_camera_f1_step(step); return; }
    if(id==MOTION) { g_settings.reduce_menu_motion=!g_settings.reduce_menu_motion; return; }
    int max=id==MONITOR ? displays : id==OUTPUT ? devices : 3;
    int pos=id==MONITOR ? g_settings.monitor : id==OUTPUT ? selected_output() : g_settings.presentation;
    if(pos<0 || pos>max) pos=0;
    else if((pos+=step)<0 || pos>max) return;
    if(id==MONITOR) g_settings.monitor=pos;
    else if(id==OUTPUT) g_settings.audio_output=outputs[pos];
    else g_settings.presentation=pos;
}

static void pc_row(Mk8Setting *v,int id,int pos,int max,const char *label,const char *value,const char *help) {
    v->id=id; v->enabled=max>0 || pos<0 || pos>max;
    v->kind=v->enabled ? SETTING_CHOICE : SETTING_INFO;
    v->current=pos>=0 && pos<=max ? pos : 0;
    v->maximum=max;
    snprintf(v->label,sizeof v->label,"%s",label);
    SDL_utf8strlcpy(v->value,value,sizeof v->value);
    snprintf(v->help,sizeof v->help,"%s",help);
}

static void performance_rows(Mk8Setting *v,uint64_t now,Mk8MenuLanguage lang) {
    if(!rates.start || now-rates.start>=1000) {
        if(rates.start && g_mk8_game_frames>=rates.game && g_mk8_output_frames>=rates.output) {
            double scale=1000.0/(now-rates.start);
            rates.fps=(g_mk8_game_frames-rates.game)*scale;
            rates.presented=(g_mk8_output_frames-rates.output)*scale;
        }
        rates.start=now;
        rates.game=g_mk8_game_frames;
        rates.output=g_mk8_output_frames;
    }
    pc_row(v,GAME_RATE,0,0,mk8_menu_text(lang,"Game frames","Quadros do jogo","Cuadros del juego"),"...",
           mk8_menu_text(lang,"Rendered FPS and mean frame time.","FPS e tempo médio por quadro.","FPS y tiempo medio por cuadro."));
    pc_row(v+1,OUTPUT_RATE,0,0,g_mk8_submitted_only ?
           mk8_menu_text(lang,"Submitted frames","Quadros enviados","Cuadros enviados") :
           mk8_menu_text(lang,"Output frames","Quadros de saída","Cuadros de salida"),"...",
           g_mk8_submitted_only ?
           mk8_menu_text(lang,"Provider output count unavailable.","Sem contagem de saída do provedor.","Sin recuento de salida del proveedor.") :
           mk8_menu_text(lang,"Includes generated frames.","Inclui quadros gerados.","Incluye cuadros generados."));
    pc_row(v+2,VIEW_RATE,0,0,mk8_menu_text(lang,"Per player","Por jogador","Por jugador"),"—",
           mk8_menu_text(lang,"Camera updates per second / target.",
                         "Atualizações por segundo / meta.",
                         "Actualizaciones por segundo / meta."));
    unsigned tenths, target;
    if(mk8_view_rate(&tenths,&target)) snprintf(v[2].value,sizeof v[2].value,"%.1f / %u Hz",tenths/10.0,target);
    if(rates.fps>0) snprintf(v->value,sizeof v->value,"%.0f FPS  %.1f ms",rates.fps,1000/rates.fps);
    if(rates.presented>0) snprintf(v[1].value,sizeof v[1].value,"%.0f FPS",rates.presented);
}

// Measure both sticks radially, just as the shared gameplay dead zone does.
static void measure_drift(SDL_Gamepad *g,SDL_Gamepad *right,uint64_t now) {
    if(!drift.start || drift.result) return;
    uint64_t elapsed=now-drift.start;
    if(elapsed<500) return;
    for(int i=0;i<4;i+=2) {
        float x=mk8_gamepad_axis(g,right,(SDL_GamepadAxis)i);
        float y=mk8_gamepad_axis(g,right,(SDL_GamepadAxis)(i+1));
        drift.peak=fmaxf(drift.peak,sqrtf(x*x+y*y));
    }
    drift.samples++;
    if(elapsed>=2500) {
        int percent=(int)ceilf(drift.peak*100/32767)+1;
        drift.result=drift.samples>=20 && percent<=MK8_STICK_DEADZONE_MAX ? percent : -1;
    }
}

static void pc_rows(Mk8Setting next[][MAX_ROWS],int *sizes,SDL_JoystickID pad) {
    Mk8MenuLanguage lang=mk8_menu_language();
    const char *automatic=mk8_menu_text(lang,"System default","Padrão do sistema","Predeterminado");
    const char *missing=mk8_menu_text(lang,"Unavailable","Indisponível","No disponible");
    const char *help=mk8_menu_text(lang,"Close and relaunch to apply.","Feche e abra o jogo para aplicar.","Cierra y abre el juego para aplicar.");
    int screen=g_settings.monitor, audio=selected_output();
    pc_row(&next[MK8_MENU_VIDEO][sizes[MK8_MENU_VIDEO]++],MONITOR,screen,displays,
           "Monitor",screen>displays ? missing : screen ? screens[screen] : automatic,help);
    const char *modes[]={mk8_menu_text(lang,"Automatic","Automático","Automático"),"VSync (FIFO)","Mailbox",
                        mk8_menu_text(lang,"Immediate","Imediato","Inmediato")};
    const char *env=getenv("LARECOMP_VK_PRESENT");
    pc_row(&next[MK8_MENU_VIDEO][sizes[MK8_MENU_VIDEO]++],PRESENTATION,env && *env ? 0 : g_settings.presentation,env && *env ? 0 : 3,
           mk8_menu_text(lang,"Presentation","Apresentação","Presentación"),env && *env ? env : modes[g_settings.presentation],
           env && *env ? "LARECOMP_VK_PRESENT" : help);
    pc_row(&next[MK8_MENU_AUDIO][sizes[MK8_MENU_AUDIO]++],OUTPUT,audio,devices,
           mk8_menu_text(lang,"Audio device","Dispositivo de áudio","Dispositivo de audio"),audio<0 ? missing : audio ? speakers[audio] :
           devices ? automatic : mk8_menu_text(lang,"No outputs found","Sem saída de áudio","Sin salidas"),
           !devices && !audio ? mk8_menu_text(lang,"Connect audio and reopen F1.","Conecte o áudio e reabra o F1.","Conecta audio y abre F1 de nuevo.") : help);
    pc_row(&next[MK8_MENU_INTERFACE][sizes[MK8_MENU_INTERFACE]++],MOTION,reduced,1,
           mk8_menu_text(lang,"Reduce menu motion","Reduzir animações","Reducir animaciones"),
           reduced ? mk8_menu_text(lang,"On","Sim","Sí") : mk8_menu_text(lang,"Off","Não","No"),
           mk8_menu_text(lang,"Skip F1 slides and selection pulses.","Sem deslizes e pulsos no F1.","Sin transiciones ni pulsos en F1."));
    uint64_t now=SDL_GetTicks();
    performance_rows(&next[MK8_MENU_ADVANCED][sizes[MK8_MENU_ADVANCED]],now,lang);
    sizes[MK8_MENU_ADVANCED]+=3;
    const char *views[]={mk8_menu_text(lang,"Third person","Terceira pessoa","Tercera persona"),
                         mk8_menu_text(lang,"Vehicle","Veículo","Vehículo"),
                         mk8_menu_text(lang,"Character","Personagem","Personaje")};
    unsigned view=mk8_camera_menu_choice(0);
    if(mk8_camera_menu_enabled())
        pc_row(&next[MK8_MENU_GAMEPLAY][sizes[MK8_MENU_GAMEPLAY]++],CAMERA_VIEW,view,2,
               mk8_menu_text(lang,"P1 camera","Câmera P1","Cámara J1"),views[view],
               mk8_menu_text(lang,"Same view as the pause menu.","Mesma câmera do menu de pausa.","Misma cámara que en pausa."));
    Mk8Setting *cal=&next[MK8_MENU_CONTROLS][sizes[MK8_MENU_CONTROLS]++];
    pc_row(cal,CALIBRATE,0,0,mk8_menu_text(lang,"Calibrate sticks","Calibrar analógicos","Calibrar palancas"),
           mk8_menu_text(lang,"No controller","Sem controle","Sin mando"),
           mk8_menu_text(lang,"First pad. Release both sticks.","Solte os analógicos do controle 1.","Suelta las palancas del mando 1."));
    Mk8Setting *v=&next[MK8_MENU_CONTROLS][sizes[MK8_MENU_CONTROLS]++];
    pc_row(v,PAD_TEST,0,0,mk8_menu_text(lang,"Controller test","Teste de controle","Probar mando"),
           mk8_menu_text(lang,"Not connected","Desconectado","Desconectado"),
           mk8_menu_text(lang,"First pad. Menu inputs still work.","1º. O menu continua ativo.","1º. El menú sigue activo."));
    if(!pad) { drift=(struct DriftSample){0}; return; }
    SDL_LockJoysticks();
    SDL_Gamepad *g=SDL_GetGamepadFromID(pad);
    if(!g) drift=(struct DriftSample){0};
    else {
        SDL_Gamepad *left=mk8_pair_side(g,"mk8.pair.left");
        SDL_Gamepad *right=left ? g : mk8_pair_side(g,"mk8.pair.right");
        if(left) g=left;
        SDL_JoystickID partner=right ? SDL_GetGamepadID(left ? left : right) : 0;
        if(pad!=drift.pad || partner!=drift.partner)
            drift=(struct DriftSample){.pad=pad,.partner=partner};
        measure_drift(g,right,now);
        cal->enabled=true; cal->kind=SETTING_ACTION;
        if(drift.result>0) {
            snprintf(cal->value,sizeof cal->value,"%s %d%%",mk8_menu_text(lang,"Apply","Aplicar","Aplicar"),drift.result);
            snprintf(cal->help,sizeof cal->help,"%s",mk8_menu_text(lang,"Sets dead zone for all pads.","Define a zona morta de todos.","Ajusta la zona muerta de todos."));
        } else if(drift.start && !drift.result) {
            snprintf(cal->value,sizeof cal->value,"%s",mk8_menu_text(lang,"Measuring...","Medindo...","Midiendo..."));
            snprintf(cal->help,sizeof cal->help,"%s",mk8_menu_text(lang,"Keep sticks still. Select to cancel.","Não mova. Selecione para cancelar.","No muevas. Selecciona para cancelar."));
        } else snprintf(cal->value,sizeof cal->value,"%s",drift.result<0 ?
            mk8_menu_text(lang,"Retry","Tentar de novo","Reintentar") : mk8_menu_text(lang,"Start","Iniciar","Iniciar"));
        uint32_t buttons=right ? mk8_pair_buttons(g,right) : 0;
        int b=0;
        while(b<SDL_GAMEPAD_BUTTON_COUNT && !(right ? buttons & (1u<<b) : SDL_GetGamepadButton(g,(SDL_GamepadButton)b))) b++;
        const char *button=b<SDL_GAMEPAD_BUTTON_COUNT ? SDL_GetGamepadStringForButton((SDL_GamepadButton)b) : NULL;
        int lt=right ? (buttons & (1u<<PADB_LTRIGGER) ? 100 : 0) : SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_LEFT_TRIGGER)*100/32767;
        int rt=right ? (buttons & (1u<<PADB_RTRIGGER) ? 100 : 0) : SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_RIGHT_TRIGGER)*100/32767;
        if(button) snprintf(v->value,sizeof v->value,"%s",button);
        else if(lt || rt) snprintf(v->value,sizeof v->value,"LT %d%%  RT %d%%",lt,rt);
        else snprintf(v->value,sizeof v->value,"L %d,%d  R %d,%d",
            mk8_gamepad_axis(g,right,SDL_GAMEPAD_AXIS_LEFTX)*100/32767,mk8_gamepad_axis(g,right,SDL_GAMEPAD_AXIS_LEFTY)*100/32767,
            mk8_gamepad_axis(g,right,SDL_GAMEPAD_AXIS_RIGHTX)*100/32767,mk8_gamepad_axis(g,right,SDL_GAMEPAD_AXIS_RIGHTY)*100/32767);
    }
    SDL_UnlockJoysticks();
}

// Sample on the renderer thread, including after a controller binding finishes.
// Coalesce held buttons and slider drags before replacing the launcher's INI.
void mk8_publish_settings(bool overlay, uint64_t now) {
    static bool watching,pending;
    static uint64_t next_write;
    static Settings seen;
    static int16_t pad[BIND_PAD_COUNT];
    static int16_t key[BIND_KEY_COUNT];
    if (!opened && !overlay) { watching=pending=false; return; }
    if (!watching || memcmp(&seen,&g_settings,sizeof seen) ||
        memcmp(pad,g_bind_pad,sizeof pad) || memcmp(key,g_bind_key,sizeof key)) {
        pending=watching;
        watching=true;
        next_write=now+350;
        memcpy(&seen,&g_settings,sizeof seen);
        memcpy(pad,g_bind_pad,sizeof pad);
        memcpy(key,g_bind_key,sizeof key);
    } else if (pending && now>=next_write) {
        pending=!mk8_settings_save_checked();
        if (pending) next_write=now+2000;
    }
}

RT_ON_RESET(settings_values_reset) {
    pthread_mutex_lock(&lock);
    requested=0; opened=dirty=boot_set=false; saved=0; capturing=main_menu=false; seen_binding=-1;
    pthread_mutex_unlock(&lock);
}

int mk8_settings_values_count(unsigned category) {
    if(category>=SETTINGS_CATEGORIES) return 0;
    pthread_mutex_lock(&lock); int n=counts[category]; pthread_mutex_unlock(&lock); return n;
}
bool mk8_settings_values_row(unsigned category,unsigned row,Mk8Setting *out) {
    if(category>=SETTINGS_CATEGORIES || !out) return false;
    pthread_mutex_lock(&lock);
    bool valid=row<(unsigned)counts[category];
    if(valid) *out=cached[category][row];
    pthread_mutex_unlock(&lock); return valid;
}
uint64_t mk8_settings_values_revision(void) { return revision; }
int mk8_settings_values_saved(void) { return saved; }
bool mk8_settings_values_capturing(void) { return capturing; }
void mk8_settings_values_context(bool value) { main_menu=value; }
bool mk8_settings_values_main_menu(void) { return main_menu; }
bool mk8_settings_values_request(int operation,int id,int value) {
    if(operation<SETTINGS_STEP || operation>SETTINGS_RESTART ||
       ((operation==SETTINGS_STEP || operation==SETTINGS_SET || operation==SETTINGS_ACTIVATE) && (id<0 || id>=PAD_TEST))) return false;
    if(operation==SETTINGS_SET && !(id==VOLUME && mk8_settings_volume_valid(value)) &&
       !(id==RUMBLE && value>=0 && value<=MK8_RUMBLE_MAX) &&
       !(id==MK8_MENU_STICK_DEADZONE && value>=0 && value<=MK8_STICK_DEADZONE_MAX) &&
       !(id==CAMERA_DISTANCE && value>=MK8_CAMERA_DISTANCE_MIN && value<=MK8_CAMERA_DISTANCE_MAX)) return false;
    if(operation==SETTINGS_STEP && (id==CALIBRATE || (id>=BINDING && id<MONITOR) || id==RESET || id==SHADERS || (value!=-1 && value!=1))) return false;
    if(operation==SETTINGS_ACTIVATE && id!=RESET && id!=CALIBRATE && (id<BINDING || id>=MONITOR)) return false;
    bool detached=operation==SETTINGS_FINISH && value==SETTINGS_DETACHED;
    if((operation==SETTINGS_FINISH || operation==SETTINGS_RESTART) && (id || (value!=0 && value!=1 && !detached))) return false;
    if(operation==SETTINGS_ACTIVATE && id>=BINDING && (id-BINDING)/BIND_KEY_COUNT==BIND_DEV_PAD &&
       (id-BINDING)%BIND_KEY_COUNT>=BIND_PAD_COUNT) return false;
    pthread_mutex_lock(&lock);
    bool room=requested<REQUEST_LIMIT+(unsigned)detached;
    if(room) { requests[requested++]=(Request){operation,id,value}; if(operation==SETTINGS_FINISH) saved=1; }
    pthread_mutex_unlock(&lock); return room || detached;
}

static void apply(Request r) {
    if(r.operation==SETTINGS_BEGIN) {
        if(!opened) {
            dirty=false; baseline=g_settings; scan_outputs();
            rates=(struct FrameRates){0};
            drift=(struct DriftSample){0};
        }
        opened=true; if(saved!=-1) saved=0; return;
    }
    if(r.operation==SETTINGS_FINISH) {
        bind_capture_cancel(); capturing=false;
        saved=!dirty || mk8_settings_save_checked() ? 2 : -1;
        if(saved==2) { dirty=false; opened=false; if(r.value==1 && main_menu && mk8_menu_restart_needed(&boot_settings)) saved=3; }
        else if(r.value==SETTINGS_DETACHED)
            menu_notice(mk8_menu_save_error(),8.0);
        return;
    }
    if(r.operation==SETTINGS_RESTART) {
        if(saved!=3) return;
        if(r.value && main_menu && mk8_menu_restart_needed(&boot_settings)) { saved=4; rt_request_reboot(RT_REBOOT_GAME); }
        else saved=2;
        return;
    }
    if(!opened) return;
    if(r.id<BINDING && !mk8_menu_option_enabled(r.id,main_menu)) return;
    if(r.id==CALIBRATE) {
        if(!drift.pad || !SDL_GetGamepadFromID(drift.pad) || (drift.partner && !SDL_GetGamepadFromID(drift.partner))) return;
        if(drift.result>0) {
            mk8_set_stick_deadzone(drift.result);
            dirty=true;
        }
        bool start=!drift.start || drift.result<0;
        drift=(struct DriftSample){.pad=drift.pad,.partner=drift.partner,.start=start ? SDL_GetTicks() : 0};
        return;
    }
    if(r.id>=MONITOR) {
        pc_step(r.id,r.value);
        dirty|=memcmp(&baseline,&g_settings,sizeof baseline)!=0;
        return;
    }
    if(r.id>=BINDING) {
        int dev=(r.id-BINDING)/BIND_KEY_COUNT, slot=(r.id-BINDING)%BIND_KEY_COUNT;
        if(r.operation==SETTINGS_ACTIVATE && slot<(dev==BIND_DEV_PAD ? BIND_PAD_COUNT : BIND_KEY_COUNT)) bind_capture_begin(dev,slot);
        return;
    }
    if(r.id==RESET) { if(r.operation==SETTINGS_ACTIVATE) { bind_reset(mapping_device); dirty=true; } return; }
    if(r.id==MK8_MENU_UPSCALER) {
        Mk8Upscalers list=mk8_upscaler_choices(g_settings.upscaler);
        int next=list.selected+r.value;
        if(next>=0 && next<list.count) { g_settings.upscaler=list.values[next]; dirty=true; }
        return;
    }
    if(r.id==SHADERS) return;
    if(r.id==DEVICE) { mapping_device=r.value<0 ? BIND_DEV_PAD : BIND_DEV_KEY; return; }
    if(r.id==VOLUME) {
        int pct=mk8_settings_volume_percent();
        int next=r.operation==SETTINGS_SET ? r.value : pct+MK8_VOLUME_STEP*r.value;
        if(next<MK8_VOLUME_MIN) next=MK8_VOLUME_MIN;
        if(next>MK8_VOLUME_MAX) next=MK8_VOLUME_MAX;
        mk8_settings_set_volume_percent(next); dirty|=next!=pct; return;
    }
    if(r.id==MK8_MENU_STICK_DEADZONE) {
        int current=mk8_stick_deadzone_percent();
        int next=r.operation==SETTINGS_SET ? r.value : current+r.value;
        if(next<0) next=0;
        if(next>MK8_STICK_DEADZONE_MAX) next=MK8_STICK_DEADZONE_MAX;
        mk8_set_stick_deadzone(next);
        dirty|=next!=current;
        return;
    }
    if(r.id==CAMERA_DISTANCE) {
        int current=mk8_settings_camera_distance();
        int next=r.operation==SETTINGS_SET ? r.value : current+10*r.value;
        if(next<MK8_CAMERA_DISTANCE_MIN) next=MK8_CAMERA_DISTANCE_MIN;
        if(next>MK8_CAMERA_DISTANCE_MAX) next=MK8_CAMERA_DISTANCE_MAX;
        mk8_settings_set_camera_distance(next);
        dirty|=next!=current;
        return;
    }
    if(r.id==RUMBLE) {
        int current=mk8_rumble_slider_percent();
        int next=r.operation==SETTINGS_SET ? r.value : current+MK8_RUMBLE_STEP*r.value;
        if(next<0) next=0;
        if(next>MK8_RUMBLE_MAX) next=MK8_RUMBLE_MAX;
        mk8_rumble_set_intensity(next);
        dirty|=next!=current;
        return;
    }
    const Mk8MenuOption *o=mk8_menu_option(r.id);
    if(o->toggle) {
        bool current=__atomic_load_n(o->toggle,__ATOMIC_RELAXED);
        __atomic_store_n(o->toggle,!current,__ATOMIC_RELAXED);
        dirty=true;
    }
    else if(o->choice) {
        int index=mk8_menu_choice_index(r.id);
        if(index<0) index=o->default_index;
        int next=index+(r.value<0 ? -1 : 1);
        next=next<0 ? 0 : next>=o->count ? o->count-1 : next;
        if(next!=index) { *o->choice=o->values ? o->values[next] : next; dirty=true; }
    }
    if(r.id==MK8_MENU_FULLSCREEN) mk8_settings_window_changed();
}

// Called by the existing menu renderer: all real settings writes share its thread.
void mk8_settings_values_sync(void) {
    native_theme=g_settings.theme;
    if(!boot_set) { boot_settings=g_settings; boot_set=true; }
    Request batch[REQUEST_LIMIT+1]; unsigned n;
    pthread_mutex_lock(&lock); n=requested; memcpy(batch,requests,n*sizeof *batch); requested=0; pthread_mutex_unlock(&lock);
    // Keep the initial snapshot for menu availability; rebuild it on open or queued work.
    if (!opened && !n && revision) return;
    int serial,kind=bind_last_result(NULL,NULL,NULL,&serial);
    if(opened && memcmp(&baseline,&g_settings,sizeof baseline)) dirty=true;
    if(opened && seen_binding>=0 && serial!=seen_binding && (kind==1 || kind==2 || kind==5)) dirty=true;
    seen_binding=serial;
    for(unsigned i=0;i<n;i++) apply(batch[i]);
    if(n) native_theme=g_settings.theme;
    int cd,cs,ms;
    capturing=bind_capture_active(&cd,&cs,&ms);
    Mk8Setting next[SETTINGS_CATEGORIES][MAX_ROWS]={0};
    Mk8Setting *fields[MK8_MENU_FIELD_COUNT];
    // Native Interface reserves its first row for the theme choice; the shared field IDs stay stable.
    int sizes[SETTINGS_CATEGORIES]={[MK8_MENU_INTERFACE]=1};
    int binding_count=mapping_device==BIND_DEV_PAD ? BIND_PAD_COUNT : BIND_KEY_COUNT;
    int family=mapping_device==BIND_DEV_PAD ? bind_label_family() : 0;
    static SDL_JoystickID pad;
    Mk8MenuLanguage lang=mk8_menu_language();
    static char device[41];
    static uint64_t refresh_device;
    uint64_t now=SDL_GetTicks();
    if (opened && (!refresh_device || now>=refresh_device)) {
        int count=0;
        SDL_JoystickID *ids=SDL_GetGamepads(&count);
        pad=ids && count ? ids[0] : 0;
        const char *name=ids && count ? SDL_GetGamepadNameForID(ids[0]) : NULL;
        SDL_utf8strlcpy(device,name ? name : "",sizeof device);
        SDL_free(ids);
        refresh_device=now+1000;
    }
    reduced=g_settings.reduce_menu_motion;
    for(int i=0;i<BINDING+binding_count;i++) {
        if(i==MK8_MENU_DEVICE) pc_rows(next,sizes,opened ? pad : 0);
        const Mk8MenuOption *o=mk8_menu_option(i);
        int group=o ? o->group : MK8_MENU_CONTROLS;
        Mk8Setting *v=i==MK8_MENU_THEME ? &next[group][0] : &next[group][sizes[group]++];
        if(o) fields[i]=v;
        v->id=i;
        v->enabled=!o || mk8_menu_option_enabled(i,main_menu);
        if(!o) {
            int slot=mk8_menu_bind_order[i-BINDING]; v->id=BINDING+mapping_device*BIND_KEY_COUNT+slot; v->kind=SETTING_BINDING;
            snprintf(v->label,sizeof v->label,"%s",mk8_setting_value(lang,bind_input_name(slot)));
            if(capturing && cd==mapping_device && cs==slot) {
                const char *prompt=mapping_device==BIND_DEV_PAD ?
                    mk8_menu_text(lang,"Press a button... %d","Pressione um botão... %d","Pulsa un botón... %d") :
                    mk8_menu_text(lang,"Press a key... %d","Pressione uma tecla... %d","Pulsa una tecla... %d");
                snprintf(v->value,sizeof v->value,prompt,(ms+999)/1000);
            } else {
                const char *name=mapping_device==BIND_DEV_PAD ? bind_pad_label(g_bind_pad[slot],family) : bind_key_label(g_bind_key[slot]);
                snprintf(v->value,sizeof v->value,"%s",mk8_setting_value(lang,name));
            }
            snprintf(v->help,sizeof v->help,"%s",bind_is_default_slot(mapping_device,slot) ?
                mk8_menu_text(lang,"Default binding. Conflicts swap.","Padrão. Conflitos trocam os comandos.","Original. Los conflictos se permutan.") :
                mk8_menu_text(lang,"Custom binding. Conflicts swap.","Alterado. Conflitos trocam os comandos.","Personalizado. Se permutan conflictos."));
            continue;
        }
        snprintf(v->label,sizeof v->label,"%s",mk8_setting_title(lang,o->label));
        snprintf(v->help,sizeof v->help,"%s",mk8_menu_label(lang,o->help));
        if(v->id==SHADERS) {
            AheadStatus a=shader_ahead_status(); v->kind=SETTING_INFO; v->enabled=false;
            snprintf(v->value,sizeof v->value,mk8_shader_status(lang,a.state),a.items);
        } else if(v->id==MK8_MENU_UPSCALER) {
            Mk8Upscalers list=mk8_upscaler_choices(g_settings.upscaler);
            v->maximum=list.count-1; v->current=list.selected;
            snprintf(v->value,sizeof v->value,"%s",list.names[list.selected]);
            if (list.linux_fsr) {
                snprintf(v->label,sizeof v->label,"%s",mk8_menu_text(lang,
                    "Fallback upscaler","Ampliação alternativa","Escalado alternativo"));
                snprintf(v->help,sizeof v->help,"%s %s",mk8_menu_text(lang,
                    "Launcher requested FSR","O launcher solicitou FSR","El lanzador solicitó FSR"),list.linux_fsr);
            } else if (list.count>2) snprintf(v->help,sizeof v->help,"%s",mk8_menu_text(lang,
                "Reopen game to load a new provider.","Reabra o jogo para trocar o provedor.","Reabre el juego para cambiar proveedor."));
        } else if(v->id==VOLUME) {
            v->kind=SETTING_NUMBER; v->current=mk8_settings_volume_percent(); v->minimum=MK8_VOLUME_MIN; v->maximum=MK8_VOLUME_MAX;
            snprintf(v->value,sizeof v->value,"%d%%",v->current);
        } else if(v->id==RUMBLE) {
            v->kind=SETTING_NUMBER; v->current=mk8_rumble_slider_percent(); v->minimum=0; v->maximum=MK8_RUMBLE_MAX;
            snprintf(v->value,sizeof v->value,"%d%%",v->current);
        } else if(v->id==MK8_MENU_STICK_DEADZONE) {
            v->kind=SETTING_NUMBER; v->current=mk8_stick_deadzone_percent();
            v->minimum=0; v->maximum=MK8_STICK_DEADZONE_MAX;
            snprintf(v->value,sizeof v->value,"%d%%",v->current);
        } else if(v->id==CAMERA_DISTANCE) {
            v->kind=SETTING_NUMBER; v->current=mk8_settings_camera_distance();
            v->minimum=MK8_CAMERA_DISTANCE_MIN; v->maximum=MK8_CAMERA_DISTANCE_MAX;
            snprintf(v->value,sizeof v->value,"%d%%",v->current);
        } else if(v->id==DEVICE) {
            v->current=mapping_device; v->maximum=1;
            if (opened) snprintf(v->help,sizeof v->help,"%s",*device ? device :
                mk8_menu_text(lang,"No controller connected","Nenhum controle conectado","Ningún mando conectado"));
            snprintf(v->value,sizeof v->value,"%s",mk8_setting_value(lang,mapping_device==BIND_DEV_PAD ? "Controller" : "Keyboard"));
        } else if(v->id==RESET) {
            v->kind=SETTING_RESET; snprintf(v->value,sizeof v->value,"%s",mk8_menu_text(lang,"Restore defaults","Restaurar padrão","Restaurar valores"));
        } else if(o->toggle) {
            v->maximum=1; v->current=__atomic_load_n(o->toggle,__ATOMIC_RELAXED);
            snprintf(v->value,sizeof v->value,"%s",mk8_setting_value(lang,v->current ? "On" : "Off"));
#ifdef _WIN32
            if (v->id==MK8_MENU_DUALSENSE_HD) {
                bool verified=g_settings.dualsense_verified;
                snprintf(v->value,sizeof v->value,"%s",mk8_dualsense_value(v->current,verified));
                snprintf(v->help,sizeof v->help,"%s",mk8_dualsense_help(v->current,verified));
            }
#endif
        } else {
            int index=mk8_menu_choice_index(v->id);
            v->maximum=o->count-1;
            if(index>=0) {
                const char *const *names=v->id==MK8_MENU_THEME ? mk8_theme_labels(lang) : o->names;
                v->current=index; snprintf(v->value,sizeof v->value,"%s",mk8_setting_value(lang,names[index]));
            }
            else snprintf(v->value,sizeof v->value,mk8_menu_text(lang,"Custom (%d)","Personalizado (%d)","Personalizado (%d)"),*o->choice);
        }
        if (v->id==MK8_MENU_RESOLUTION && opened) {
            float sx,sy; renderer_get_scale(&sx,&sy);
            // The requested dynamic factor can differ from the aligned target size.
            snprintf(v->help,sizeof v->help,mk8_menu_text(lang,"Rendering %.0fx%.0f.",
                    "Renderizando %.0fx%.0f.","Renderizado a %.0fx%.0f."),1920.f*sx,1080.f*sy);
        }
        if(!v->enabled && o->availability!=MK8_MENU_ALWAYS) {
            snprintf(v->help,sizeof v->help,"%s",mk8_menu_text(lang,"Exit the race to modify.","Saia da corrida para alterar.","Sal de la carrera para cambiarlo."));
        }
    }
    for (unsigned i=0;i<sizeof mk8_menu_quick/sizeof *mk8_menu_quick;i++)
        next[SETTINGS_QUICK][sizes[SETTINGS_QUICK]++]=*fields[mk8_menu_quick[i]];
    pthread_mutex_lock(&lock);
    if(memcmp(cached,next,sizeof cached) || memcmp(counts,sizes,sizeof counts)) { memcpy(cached,next,sizeof cached); memcpy(counts,sizes,sizeof counts); revision++; }
    pthread_mutex_unlock(&lock);
}
