"""Exercise real settings, bindings and INI persistence through the native menu bridge."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'toolchain'))
from native import DEFAULT_COMPILER, cflags, compiler_env, sdl3_flags
from host import DEPS,prepare_host_sources


@unittest.skipUnless(DEFAULT_COMPILER.is_file(),'Native compiler required')
class SettingsValuesTests(unittest.TestCase):
    def test_real_settings_remaps_checked_save_and_reload(self):
        deps=DEPS
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            runtime=prepare_host_sources(ROOT/'upstream/smm2recomp/recomp',root/'host')
            fallback=(runtime/'ui/menu.mm').read_text(encoding='utf-8')
            self.assertNotIn('Controllers start at player 2',fallback)
            self.assertNotIn('Joy-Con mode',fallback)
            self.assertIn('players = mk8_view_rate(&tenths, &target)',fallback)
            self.assertIn('&& !mk8_settings_split_pause()',fallback)
            self.assertIn('bool compact = players == 5 || players == 6;',fallback)
            self.assertIn(r'%.0f FPS | %.1f ms\n%s %.0f',fallback)
            self.assertIn('if (players) ImGui::Text("%s %.1f / %u Hz"',fallback)
            (root/'test.c').write_text(r'''
#include "rt.h"
#include "settings.h"
#include "input_bind.h"
#include "settings_values.h"
#include "settings_catalog.h"
#include "paired_input.h"
#include "nvn/shader_ahead.h"
#include <SDL3/SDL.h>
#include <assert.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define deny_writes(p) ((void)0)
#define allow_writes(p) ((void)0)
#else
#include <sys/stat.h>
#include <unistd.h>
// POSIX can replace a held or read-only file. Occupy the writer's temporary path.
static char blocked[4096];
static void deny_writes(const char *p) {
    int n=snprintf(blocked,sizeof blocked,"%s.tmp",p);
    assert(n>0 && (size_t)n<sizeof blocked && !mkdir(blocked,0700));
}
static void allow_writes(const char *p) { (void)p; assert(!rmdir(blocked)); }
#endif
#ifdef _WIN32
#define set_env(k, v) _putenv_s((k), (v))
#else
#define set_env(k, v) setenv((k), (v), 1)
#endif
const char *const g_tunic_colours[N_TUNIC_COLOURS]={"Default"};
const char *const g_heart_colours[N_HEART_COLOURS]={"Default"};
static int windows,reboots,notices;
uint64_t g_mk8_game_frames, g_mk8_output_frames;
bool g_mk8_submitted_only;
unsigned mk8_view_rate(unsigned *tenths,unsigned *target) { *tenths=298; *target=60; return 4; }
static unsigned view;
bool mk8_camera_menu_enabled(void) { return true; }
unsigned mk8_camera_menu_choice(unsigned seat) { assert(!seat); return view; }
void mk8_camera_f1_step(int step) { view=(view+3+step)%3; }
void mk8_publish_settings(bool overlay,uint64_t ticks);
void mk8_rumble_set_intensity(int percent) { g_settings.rumble_automatic=false; g_settings.rumble_intensity=percent; }
void menu_notice(const char *message,double seconds) {
    assert(!strcmp(message,"Settings could not be saved. Check the settings folder, then reopen the Menu and close it to retry."));
    assert(seconds>0); ++notices;
}
void rt_request_reboot(int kind) { assert(kind==RT_REBOOT_GAME); reboots++; }
static int family_queries;
int input_pad_family(void) { family_queries++; return 0; }

void rt_log(const char *fmt,...) { (void)fmt; }
void mk8_settings_window_changed(void) { windows++; }
void renderer_get_scale(float *sx,float *sy) { *sx=.75f; *sy=.75f; }
AheadStatus shader_ahead_status(void) { return (AheadStatus){2,10,10}; }
void rt_on_reset(void (*fn)(void)) { (void)fn; }
static Mk8Setting find(unsigned group,const char *label) {
    for(int i=0;i<mk8_settings_values_count(group);i++) {
        Mk8Setting r; assert(mk8_settings_values_row(group,i,&r));
        if(!strcmp(r.label,label)) return r;
    }
    assert(0); return (Mk8Setting){0};
}
static void request(int op,int id,int value) {
    assert(mk8_settings_values_request(op,id,value)); mk8_settings_values_sync();
}
static void check_tips(void) {
    for(unsigned g=0;g<SETTINGS_CATEGORIES;g++) for(int i=0;i<mk8_settings_values_count(g);i++) {
        Mk8Setting r; assert(mk8_settings_values_row(g,i,&r));
        assert(SDL_utf8strlen(r.help)<=40); // Native footer counts characters, not UTF-8 bytes.
    }
}
int main(int argc,char **argv) {
    assert(argc==3 || argc==4); settings_load();
    if(argc==4 && !strncmp(argv[3],"bloom:",6)) {
        assert(mk8_bloom_enabled()==(argv[3][6]=='1'));
        return 0;
    }
    if(argc==4 && !strncmp(argv[3],"deadzone:",9)) {
        assert(mk8_stick_deadzone_percent()==atoi(argv[3]+9));
        return 0;
    }
    if(argc==4 && !strncmp(argv[3],"aniso:",6)) {
        assert(g_settings.anisotropy==atoi(argv[3]+6));
        return 0;
    }
    assert(mk8_settings_input_native());
    mk8_settings_values_context(true); mk8_settings_values_sync();
    if(argc==4 && !strncmp(argv[3],"pc:",3)) {
        extern void mk8_pc_startup(SDL_Window *);
        extern const char *mk8_present_request(const char *);
        extern SDL_AudioStream *mk8_open_output(const SDL_AudioSpec *);
        assert(SDL_Init(SDL_INIT_VIDEO|SDL_INIT_GAMEPAD|SDL_INIT_AUDIO));
        SDL_VirtualJoystickDesc d; SDL_INIT_INTERFACE(&d);
        d.type=SDL_JOYSTICK_TYPE_GAMEPAD; d.naxes=SDL_GAMEPAD_AXIS_COUNT; d.nbuttons=SDL_GAMEPAD_BUTTON_COUNT;
        d.button_mask=(1u<<SDL_GAMEPAD_BUTTON_COUNT)-1; d.axis_mask=(1u<<SDL_GAMEPAD_AXIS_COUNT)-1;
        d.name="F1 input test";
        SDL_JoystickID id=SDL_AttachVirtualJoystick(&d); assert(id);
        SDL_Gamepad *pad=SDL_OpenGamepad(id); assert(pad);
        SDL_Joystick *j=SDL_GetGamepadJoystick(pad);
        SDL_Window *window=SDL_CreateWindow("Test",320,200,SDL_WINDOW_HIDDEN); assert(window);
        mk8_pc_startup(window);
        request(SETTINGS_BEGIN,0,0);
        if(!strcmp(argv[3],"pc:set")) {
            assert(!g_settings.monitor && !g_settings.presentation && !g_settings.audio_output && !mk8_reduce_menu_motion());
            assert(!mk8_present_request(NULL));
            request(SETTINGS_STEP,find(0,"Monitor").id,1);
            request(SETTINGS_STEP,find(0,"Presentation").id,1);
            assert(find(1,"Audio Output").current==1);
            request(SETTINGS_STEP,find(1,"Audio Output").id,1);
            assert(g_settings.audio_channels==2);
            assert(strstr(find(1,"Audio Output").help,"relaunch"));
            request(SETTINGS_STEP,find(MK8_MENU_GRAPHICS,"Anisotropic filtering").id,1);
            assert(strstr(find(MK8_MENU_GRAPHICS,"Anisotropic filtering").help,"relaunch"));
            request(SETTINGS_STEP,find(1,"Audio device").id,1);
            request(SETTINGS_STEP,find(MK8_MENU_INTERFACE,"Reduce menu motion").id,1);
            assert(!mk8_present_request(NULL));
            assert(SDL_SetJoystickVirtualButton(j,SDL_GAMEPAD_BUTTON_SOUTH,true));
            SDL_UpdateJoysticks(); mk8_settings_values_sync();
            int n=0;
            SDL_JoystickID *ids=SDL_GetGamepads(&n);
            assert(ids && n);
            if(ids[0]==id) {
                assert(!strcmp(find(2,"Controller test").value,SDL_GetGamepadStringForButton(SDL_GAMEPAD_BUTTON_SOUTH)));
                assert(SDL_SetJoystickVirtualButton(j,SDL_GAMEPAD_BUTTON_SOUTH,false));
                assert(SDL_SetJoystickVirtualAxis(j,SDL_GAMEPAD_AXIS_LEFTX,32767));
                SDL_UpdateJoysticks(); mk8_settings_values_sync();
                assert(strstr(find(2,"Controller test").value,"L 100,0"));
                assert(SDL_SetJoystickVirtualAxis(j,SDL_GAMEPAD_AXIS_LEFT_TRIGGER,32767));
                SDL_UpdateJoysticks(); mk8_settings_values_sync();
                assert(strstr(find(2,"Controller test").value,"LT 100%"));
                SDL_JoystickID left_id=SDL_AttachVirtualJoystick(&d);
                SDL_Gamepad *left=SDL_OpenGamepad(left_id); assert(left);
                mk8_link_pair(left,pad,true);
                assert(SDL_SetJoystickVirtualAxis(j,SDL_GAMEPAD_AXIS_LEFTX,983));
                assert(SDL_SetJoystickVirtualAxis(j,SDL_GAMEPAD_AXIS_LEFTY,1310));
                SDL_UpdateJoysticks(); mk8_settings_values_sync();
                assert(strstr(find(2,"Controller test").value,"R 3,-2"));
                int id_cal=find(2,"Calibrate sticks").id;
                assert(!mk8_settings_values_request(SETTINGS_STEP,id_cal,1));
                request(SETTINGS_ACTIVATE,id_cal,0);
                assert(!strcmp(find(2,"Calibrate sticks").value,"Measuring..."));
                request(SETTINGS_ACTIVATE,id_cal,0);
                assert(!strcmp(find(2,"Calibrate sticks").value,"Start"));
                request(SETTINGS_ACTIVATE,id_cal,0);
                for(int t=0;t<60;t++) {
                    SDL_Delay(45);
                    g_mk8_game_frames+=3; g_mk8_output_frames+=6;
                    mk8_settings_values_sync();
                }
                assert(strstr(find(MK8_MENU_ADVANCED,"Game frames").value,"ms"));
                assert(strstr(find(MK8_MENU_ADVANCED,"Output frames").value,"FPS"));
                g_mk8_submitted_only=true;
                mk8_settings_values_sync();
                assert(strstr(find(MK8_MENU_ADVANCED,"Submitted frames").help,"unavailable"));
                g_mk8_submitted_only=false;
                assert(!strcmp(find(2,"Calibrate sticks").value,"Apply 6%"));
                assert(mk8_stick_deadzone_percent()==10);
                request(SETTINGS_ACTIVATE,id_cal,0);
                assert(mk8_stick_deadzone_percent()==6);
                mk8_link_pair(left,pad,false);
                SDL_CloseGamepad(left); SDL_DetachVirtualJoystick(left_id);
            }
            SDL_free(ids);
            request(SETTINGS_FINISH,0,1); assert(mk8_settings_values_saved()==2 && !reboots);
        } else {
            assert(find(1,"Audio Output").current==2);
            assert(g_settings.anisotropy==2);
            assert(!strcmp(mk8_present_request(NULL),"fifo"));
            assert(!strcmp(mk8_present_request("mailbox"),"mailbox"));
            assert(find(1,"Audio device").current==1);
            SDL_AudioSpec spec={SDL_AUDIO_F32,2,48000};
            SDL_AudioStream *stream=mk8_open_output(&spec); assert(stream);
            SDL_DestroyAudioStream(stream);
        }
        assert(g_settings.monitor==1 && g_settings.presentation==1 && g_settings.audio_output && mk8_reduce_menu_motion());
        SDL_CloseGamepad(pad); SDL_DetachVirtualJoystick(id); SDL_DestroyWindow(window); SDL_Quit();
        return 0;
    }
#ifdef _WIN32
    if(argc==4 && !strncmp(argv[3],"usb:",4)) {
        const char *label="DualSense HD Rumble (USB)";
        request(SETTINGS_BEGIN,0,0);
        if (!strcmp(argv[3],"usb:first")) {
            assert(!find(2,label).current);
            request(SETTINGS_STEP,find(2,label).id,1);
            request(SETTINGS_FINISH,0,1);
            assert(mk8_settings_values_saved()==2 && !reboots);
            // In-place reboot keeps the host process and its original supervisor state.
            settings_load();
            request(SETTINGS_BEGIN,0,0);
        }
        Mk8Setting row=find(2,label);
        assert(row.current && g_settings.dualsense_hd);
        assert(g_settings.dualsense_verified==(!strcmp(argv[3],"usb:ready")));
        if (g_settings.dualsense_verified) {
            assert(!strcmp(row.value,"On") && strstr(row.help,"installed"));
            assert(find(2,"Rumble intensity").current==50);
        } else {
            assert(!strcmp(row.value, getenv("MK8_RENHDRUM_FAILED") ? "Setup failed" : "Pending"));
            assert(strstr(row.help,"Reopen") && strstr(row.help,"launcher"));
            assert(find(2,"Rumble intensity").current==25);
        }
        check_tips();
        request(SETTINGS_STEP,row.id,-1);
        assert(!strcmp(find(2,label).value,"Off"));
        request(SETTINGS_STEP,row.id,1);
        assert(!strcmp(find(2,label).value,row.value));
        return 0;
    }
#endif
    if(argc==4 && !strncmp(argv[3],"theme:",6)) {
        const char *name=argv[3]+6;
        assert(!strcmp(find(MK8_MENU_INTERFACE,"Menu theme").value,name));
        assert(mk8_settings_style_active());
        return 0;
    }
    if(argc==4 && !strcmp(argv[3],"cross-platform")) {
        assert(g_settings.res_mode==4 && g_settings.frame_gen==FRAMEGEN_REPLAY);
        Mk8Setting fg=find(MK8_MENU_GRAPHICS,"Frame generation");
        assert(fg.current==1 && !strcmp(fg.value,"120 FPS"));
        assert(mk8_menu_choice_index(fg.id)==1);
        request(SETTINGS_BEGIN,0,0);
        request(SETTINGS_STEP,fg.id,1); // Already at Vulkan's highest choice.
        assert(g_settings.frame_gen==FRAMEGEN_REPLAY);
        request(SETTINGS_SET,find(1,"Master Volume").id,150);
        request(SETTINGS_FINISH,0,0); assert(mk8_settings_values_saved()==2);
        return 0;
    }
    assert(mk8_settings_values_count(SETTINGS_QUICK)==5);
    assert(find(SETTINGS_QUICK,"Master Volume").id==find(1,"Master Volume").id);
    assert(find(SETTINGS_QUICK,"Show FPS").id==find(MK8_MENU_INTERFACE,"Show FPS").id);
    assert(g_bind_key[BIND_A]==SDL_SCANCODE_F10);
    if(argc==4) {
        assert(g_settings.aspect==ASPECT_ULTRAWIDE && g_settings.theme==THEME_NATIVE && mk8_settings_style_active());
        assert(g_settings.volume==1.5f && g_settings.show_fps && g_settings.fullscreen);
        Mk8Setting volume=find(1,"Master Volume");
        assert(volume.current==150 && !strcmp(volume.value,"150%"));
        assert(mk8_settings_camera_distance()==117);
        assert(mk8_stick_deadzone_percent()==17);
        assert(mk8_split_screen_60fps_enabled());
        assert(!mk8_bloom_enabled());
        assert(!g_settings.auto_hide_cursor && !g_settings.home_opens_menu);
        assert(g_settings.res_mode==RES_Q75 && g_settings.antialias==AA_SMAA);
        assert(g_bind_key[BIND_ZL]==SDL_SCANCODE_SPACE && g_bind_key[BIND_ZR]==SDL_SCANCODE_LALT);
        return 0;
    }
#ifdef _WIN32
    enum { EXTRA_USB_ROW=1 };
#else
    enum { EXTRA_USB_ROW=0 };
#endif
    assert(mk8_settings_values_count(0)==5 && mk8_settings_values_count(1)==7 && mk8_settings_values_count(2)==24+EXTRA_USB_ROW);
    Mk8Setting video_row;
    assert(mk8_settings_values_row(MK8_MENU_INTERFACE,0,&video_row) && video_row.id==MK8_MENU_THEME);
    assert(mk8_settings_values_row(MK8_MENU_VIDEO,0,&video_row) && video_row.id==MK8_MENU_ASPECT);
    for(int id=0;id<MK8_MENU_FIELD_COUNT;id++) {
        const Mk8MenuOption *o=mk8_menu_option(id);
        Mk8Setting row=find(o->group,o->label);
        assert(row.id==id && row.enabled==mk8_menu_option_enabled(id,true));
    }
    Mk8Setting camera=find(MK8_MENU_GAMEPLAY,"Driving camera distance");
    assert(camera.kind==SETTING_NUMBER && camera.minimum==75 && camera.maximum==150);
    assert(camera.current==100 && mk8_settings_camera_distance()==100 && !strcmp(camera.value,"100%"));
    for(int i=0;i<mk8_settings_values_count(2);i++) {
        Mk8Setting row; assert(mk8_settings_values_row(2,i,&row));
        assert(strcmp(row.label,"Controllers start at P2") && strcmp(row.label,"Joy-Con mode"));
    }
    assert(!find(2,"Controller test").enabled);
    assert(!find(2,"Calibrate sticks").enabled);
    assert(!find(MK8_MENU_ADVANCED,"Game frames").enabled);
    assert(!strcmp(find(MK8_MENU_ADVANCED,"Per player").value,"29.8 / 60 Hz"));
    assert(!strcmp(find(0,"Presentation").value,"Automatic"));
    assert(!strcmp(find(1,"Audio device").value,"No outputs found"));
    check_tips();
    assert(!strcmp(find(0,"Aspect ratio").value,"Original 16:9"));
    // The launcher may read the INI while the overlay remains open. A drag
    // publishes its settled value, and an idle menu never rewrites the file.
    mk8_publish_settings(true,100);
    g_settings.volume=1.50f;
    mk8_publish_settings(true,120);
    g_settings.volume=1.75f;
    mk8_publish_settings(true,200);
    mk8_publish_settings(true,550);
    FILE *live=fopen(argv[1],"rb"); assert(live);
    char live_text[4096]={0}; assert(fread(live_text,1,sizeof live_text-1,live)>0);
    fclose(live); assert(strstr(live_text,"volume = 1.75"));
    g_settings.volume=1.0f;
    mk8_publish_settings(false,570);
    assert(!mk8_settings_values_row(SETTINGS_CATEGORIES,0,&(Mk8Setting){0}));
    assert(!mk8_settings_values_request(SETTINGS_SET,find(1,"Master Volume").id,201));
    assert(!mk8_settings_values_request(SETTINGS_SET,1,0));
    assert(!mk8_settings_values_request(SETTINGS_ACTIVATE,999,0));
    int before=family_queries;
    assert(before>0);
    mk8_settings_values_sync();
    assert(family_queries==before);
    request(SETTINGS_BEGIN,0,0);
    assert(family_queries>before);
    request(SETTINGS_STEP,find(MK8_MENU_GAMEPLAY,"P1 camera").id,1);
    assert(!strcmp(find(MK8_MENU_GAMEPLAY,"P1 camera").value,"Vehicle"));
    request(SETTINGS_STEP,find(MK8_MENU_GAMEPLAY,"P1 camera").id,-1);
    assert(!view);
    assert(!strcmp(find(MK8_MENU_GRAPHICS,"Internal resolution").help,"Rendering 1440x810."));
    int old_mode=g_settings.res_mode;
    g_settings.res_mode=RES_DYNAMIC;
    mk8_settings_values_sync();
    assert(!strcmp(find(MK8_MENU_GRAPHICS,"Internal resolution").help,"Rendering 1440x810."));
    g_settings.res_mode=old_mode;
    mk8_settings_values_sync();
    assert(*find(2,"Mapping device").help);
    assert(!set_env("MK8_SETTINGS_LANGUAGE","pt-BR"));
    mk8_settings_values_sync(); check_tips();
    assert(!strcmp(find(MK8_MENU_GRAPHICS,"Resolução interna").help,"Renderizando 1440x810."));
    assert(!strcmp(find(MK8_MENU_ADVANCED,"Preparação de shaders").value,"Pronto"));
    assert(strstr(find(MK8_MENU_CONTROLS,"Direcional para cima").help,"comandos"));
    assert(!set_env("MK8_SETTINGS_LANGUAGE","es"));
    mk8_settings_values_sync(); check_tips();
    assert(strstr(find(MK8_MENU_AUDIO,"Canales de audio").help,"abre el juego"));
    assert(!strcmp(find(MK8_MENU_CONTROLS,"Restablecer controles").value,"Restaurar valores"));
    assert(!strcmp(find(MK8_MENU_ADVANCED,"Preparación de shaders").value,"Listo"));
    assert(!set_env("MK8_SETTINGS_LANGUAGE",""));
    mk8_settings_values_sync();
    for (unsigned i=0;i<sizeof mk8_menu_quick/sizeof *mk8_menu_quick;i++) {
        Mk8Setting shortcut; assert(mk8_settings_values_row(SETTINGS_QUICK,i,&shortcut));
        assert(shortcut.id==mk8_menu_quick[i]);
        Mk8Setting full=find(mk8_menu_option(shortcut.id)->group,shortcut.label);
        assert(!memcmp(&shortcut,&full,sizeof full));
    }
    int theme=find(MK8_MENU_INTERFACE,"Menu theme").id;
    const char *labels[]={"Native","Neon","Glacier","Ember"};
    const char *tokens[]={"Native","Neon","Glacier","Ember"};
    assert(g_settings.theme==THEME_NATIVE);
    request(SETTINGS_STEP,theme,1); request(SETTINGS_STEP,theme,-1);
    for(int i=0;i<4;i++) {
        if(i) request(SETTINGS_STEP,theme,1);
        assert(!strcmp(find(MK8_MENU_INTERFACE,"Menu theme").value,labels[i]));
        assert(!strcmp(g_theme_names[g_settings.theme],tokens[i]));
        assert(mk8_settings_style_active() && mk8_settings_variant()==i);

        request(SETTINGS_FINISH,0,0); assert(mk8_settings_values_saved()==2);
        FILE *saved=fopen(argv[1],"rt"); assert(saved);
        char contents[4096]={0},expected[48];
        assert(fread(contents,1,sizeof contents-1,saved)>0); fclose(saved);
        snprintf(expected,sizeof expected,"theme = %s\n",tokens[i]); assert(strstr(contents,expected));
        request(SETTINGS_BEGIN,0,0);
    }
    for(int i=3;i>0;i--) request(SETTINGS_STEP,theme,-1);
    Mk8Setting rate=find(MK8_MENU_GAMEPLAY,"Split-screen 60 FPS");
    assert(rate.id==MK8_MENU_SPLIT_SCREEN_60FPS && !mk8_split_screen_60fps_enabled() && !strcmp(rate.value,"Off"));
    request(SETTINGS_STEP,rate.id,1);
    assert(mk8_split_screen_60fps_enabled() && !strcmp(find(MK8_MENU_GAMEPLAY,"Split-screen 60 FPS").value,"On"));
    Mk8Setting skip=find(MK8_MENU_ADVANCED,"Frame skipping");
    assert(skip.id==MK8_MENU_FRAME_SKIPPING && !g_settings.frame_skipping && !strcmp(skip.value,"Off"));
    request(SETTINGS_STEP,skip.id,1);
    assert(g_settings.frame_skipping && !strcmp(find(MK8_MENU_ADVANCED,"Frame skipping").value,"On"));
    Mk8Setting af=find(MK8_MENU_GRAPHICS,"Anisotropic filtering");  // (#311)
    assert(af.id==MK8_MENU_ANISOTROPY && g_settings.anisotropy==0 && !strcmp(af.value,"Game default") && af.enabled);
    request(SETTINGS_STEP,af.id,1);
    request(SETTINGS_STEP,af.id,1);
    assert(g_settings.anisotropy==4 && !strcmp(find(MK8_MENU_GRAPHICS,"Anisotropic filtering").value,"4x"));
    // back to the running value, so the restart checks below concern the options they change
    request(SETTINGS_STEP,af.id,-1);
    request(SETTINGS_STEP,af.id,-1);
    assert(g_settings.anisotropy==0);
    Mk8Setting bloom=find(MK8_MENU_GRAPHICS,"Bloom");
    assert(bloom.id==MK8_MENU_BLOOM && mk8_bloom_enabled() && !strcmp(bloom.value,"On"));
    request(SETTINGS_STEP,bloom.id,1);
    assert(!mk8_bloom_enabled() && !strcmp(find(MK8_MENU_GRAPHICS,"Bloom").value,"Off"));
    Mk8Setting cursor=find(0,"Auto-hide cursor");
    assert(cursor.id==MK8_MENU_AUTO_HIDE_CURSOR && cursor.current==1);
    request(SETTINGS_STEP,cursor.id,1);
    assert(!g_settings.auto_hide_cursor && find(0,"Auto-hide cursor").current==0);
    Mk8Setting home=find(2,"Home opens settings");
    assert(home.id==MK8_MENU_HOME_OPENS_MENU && home.current==1);
    request(SETTINGS_STEP,home.id,1);
    assert(!g_settings.home_opens_menu);
    Mk8Setting rumble=find(2,"Rumble intensity");
    assert(rumble.id==MK8_MENU_RUMBLE_INTENSITY && rumble.kind==SETTING_NUMBER && !strcmp(rumble.value,"25%"));
#ifdef _WIN32
    int usb_id=find(2,"DualSense HD Rumble (USB)").id;
    assert(strstr(find(2,"DualSense HD Rumble (USB)").help,"RenHDrum"));
    request(SETTINGS_STEP,usb_id,1);
    assert(!strcmp(find(2,"DualSense HD Rumble (USB)").value,"Pending"));
    assert(find(2,"Rumble intensity").current==25);
    request(SETTINGS_STEP,usb_id,-1);
    assert(find(2,"Rumble intensity").current==25);
#endif
    request(SETTINGS_STEP,rumble.id,-1);
    assert(g_settings.rumble_intensity==20);
    assert(!mk8_settings_values_request(SETTINGS_SET,rumble.id,101));
    request(SETTINGS_SET,rumble.id,37);
    assert(g_settings.rumble_intensity==37 && !strcmp(find(2,"Rumble intensity").value,"37%"));
    request(SETTINGS_SET,rumble.id,0);
    assert(!g_settings.rumble_intensity && !strcmp(find(2,"Rumble intensity").value,"0%"));
#ifdef _WIN32
    Mk8Setting hd=find(2,"DualSense HD Rumble (USB)");
    assert(!hd.current && !g_settings.dualsense_hd);
    request(SETTINGS_STEP,hd.id,1);
    assert(g_settings.dualsense_hd && find(2,"DualSense HD Rumble (USB)").current);
    assert(!find(2,"Rumble intensity").current);
#endif
    Mk8Setting deadzone=find(2,"Stick dead zone");
    assert(deadzone.id==MK8_MENU_STICK_DEADZONE && deadzone.kind==SETTING_NUMBER);
    assert(deadzone.current==10 && deadzone.minimum==0 && deadzone.maximum==50);
    assert(!mk8_settings_values_request(SETTINGS_SET,deadzone.id,51));
    request(SETTINGS_STEP,deadzone.id,1);
    assert(mk8_stick_deadzone_percent()==11);
    request(SETTINGS_SET,deadzone.id,17);
    assert(!strcmp(find(2,"Stick dead zone").value,"17%"));
    int aspect=find(0,"Aspect ratio").id;
    int scaler=find(MK8_MENU_GRAPHICS,"Upscaler").id;
    assert(find(MK8_MENU_GRAPHICS,"Upscaler").maximum==1);
    assert(!set_env("MK8_READY_FSR3","1"));
    request(SETTINGS_STEP,scaler,1); assert(g_settings.upscaler==UPSCALE_FSR3);
    assert(!strcmp(find(MK8_MENU_GRAPHICS,"Upscaler").value,"AMD FSR 3.1.6"));
    request(SETTINGS_STEP,scaler,1); assert(g_settings.upscaler==UPSCALE_FSR3);
    assert(!set_env("MK8_READY_DLSS","1"));
    mk8_publish_settings(true,1000);
    request(SETTINGS_STEP,scaler,1); assert(g_settings.upscaler==UPSCALE_DLSS);
    mk8_publish_settings(true,1010);
    mk8_publish_settings(true,1400);
    live=fopen(argv[1],"rb"); assert(live);
    memset(live_text,0,sizeof live_text); assert(fread(live_text,1,sizeof live_text-1,live)>0);
    fclose(live); assert(strstr(live_text,"upscaler = dlss"));
    assert(!set_env("MK8_READY_DLSS",""));
    mk8_settings_values_sync();
    assert(!strcmp(find(MK8_MENU_GRAPHICS,"Upscaler").value,"NVIDIA DLSS SR"));
    request(SETTINGS_STEP,scaler,-1); assert(g_settings.upscaler==UPSCALE_FSR3);
    assert(!set_env("MK8_READY_FSR4","1"));
    request(SETTINGS_STEP,scaler,1); assert(g_settings.upscaler==UPSCALE_FSR4);
    request(SETTINGS_STEP,scaler,-1); assert(g_settings.upscaler==UPSCALE_FSR3);
    assert(!set_env("MK8_READY_FSR4",""));
    request(SETTINGS_STEP,scaler,-1); assert(g_settings.upscaler==UPSCALE_FSR1);
    assert(!set_env("MK8_READY_FSR3",""));
    request(SETTINGS_STEP,camera.id,1);
    assert(find(MK8_MENU_GAMEPLAY,"Driving camera distance").current==110);
    request(SETTINGS_SET,camera.id,78);
    request(SETTINGS_STEP,camera.id,-1);
    assert(find(MK8_MENU_GAMEPLAY,"Driving camera distance").current==75);
    request(SETTINGS_SET,camera.id,147);
    request(SETTINGS_STEP,camera.id,1);
    assert(find(MK8_MENU_GAMEPLAY,"Driving camera distance").current==150);
    assert(!mk8_settings_values_request(SETTINGS_SET,camera.id,74));
    assert(!mk8_settings_values_request(SETTINGS_SET,camera.id,151));
    request(SETTINGS_SET,camera.id,117);
    assert(mk8_settings_camera_distance()==117);
    request(SETTINGS_STEP,aspect,-1); assert(g_settings.aspect==ASPECT_UNLOCKED);
    request(SETTINGS_STEP,aspect,1); assert(g_settings.aspect==ASPECT_ORIGINAL);
    request(SETTINGS_STEP,aspect,1); assert(g_settings.aspect==ASPECT_ULTRAWIDE);
    assert(find(0,"Aspect ratio").maximum==2 && !strcmp(find(0,"Aspect ratio").value,"Ultrawide (experimental)"));
    check_tips();
    mk8_settings_values_context(false); mk8_settings_values_sync();
    assert(!find(MK8_MENU_GAMEPLAY,"Skip intro").enabled && !find(MK8_MENU_ADVANCED,"Full-speed shaders").enabled);
    assert(!find(MK8_MENU_GRAPHICS,"Anisotropic filtering").enabled);  // (samplers are cached: next start, outside races)
    assert(!find(MK8_MENU_INTERFACE,"Game language").enabled);
    assert(!strcmp(find(MK8_MENU_INTERFACE,"Game language").help,"Exit the race to modify."));
    int language=g_settings.language;
    request(SETTINGS_STEP,find(MK8_MENU_INTERFACE,"Game language").id,1); assert(g_settings.language==language);
    request(SETTINGS_RESTART,0,1); assert(!reboots);
    mk8_settings_values_context(true);
    assert(mk8_settings_values_request(SETTINGS_STEP,find(MK8_MENU_INTERFACE,"Game language").id,1));
    mk8_settings_values_context(false); mk8_settings_values_sync(); assert(g_settings.language==language);
    mk8_settings_values_context(true); mk8_settings_values_sync();
    request(SETTINGS_STEP,find(MK8_MENU_INTERFACE,"Show FPS").id,1); assert(g_settings.show_fps);
    request(SETTINGS_STEP,find(0,"Fullscreen").id,1); assert(g_settings.fullscreen && windows==1);
    request(SETTINGS_STEP,find(MK8_MENU_GRAPHICS,"Internal resolution").id,-1); assert(g_settings.res_mode==RES_Q75);
    assert(find(MK8_MENU_GRAPHICS,"Upscaler").enabled);
    request(SETTINGS_STEP,find(MK8_MENU_GRAPHICS,"Upscaler").id,-1); assert(g_settings.upscaler==UPSCALE_BILINEAR);
    request(SETTINGS_STEP,find(MK8_MENU_GRAPHICS,"Anti-aliasing").id,1); assert(g_settings.antialias==AA_SMAA);
    request(SETTINGS_STEP,find(MK8_MENU_GRAPHICS,"Frame generation").id,1); assert(g_settings.frame_gen==FRAMEGEN_120);
    Mk8Setting master=find(1,"Master Volume");
    assert(master.minimum==0 && master.maximum==200 && master.current==100);
    request(SETTINGS_SET,master.id,198);
    request(SETTINGS_STEP,master.id,1); assert(g_settings.volume==2.0f);
    request(SETTINGS_SET,master.id,2);
    request(SETTINGS_STEP,master.id,-1); assert(g_settings.volume==0);
    request(SETTINGS_SET,find(1,"Master Volume").id,80); assert(g_settings.volume==.8f);
    request(SETTINGS_STEP,find(1,"Movie audio").id,1); assert(!g_settings.movie_audio);
    request(SETTINGS_STEP,find(MK8_MENU_INTERFACE,"Game language").id,1); assert(g_settings.language==1);
    request(SETTINGS_STEP,find(2,"Button icons").id,1); assert(g_settings.prompts==1);
    request(SETTINGS_STEP,find(2,"Mapping device").id,1); assert(mk8_settings_values_count(2)==32+EXTRA_USB_ROW);
    check_tips();
    assert(g_bind_key[BIND_ZL]==SDL_SCANCODE_LALT && g_bind_key[BIND_ZR]==SDL_SCANCODE_SPACE);
    request(SETTINGS_ACTIVATE,find(2,"ZL").id,0); assert(mk8_settings_values_capturing());
    SDL_Event e={0}; e.type=SDL_EVENT_KEY_DOWN; e.key.scancode=SDL_SCANCODE_SPACE;
    assert(bind_capture_event(&e)); mk8_settings_values_sync();
    assert(!mk8_settings_values_capturing());
    assert(g_bind_key[BIND_ZL]==SDL_SCANCODE_SPACE && g_bind_key[BIND_ZR]==SDL_SCANCODE_LALT);
    request(SETTINGS_FINISH,0,0); assert(mk8_settings_values_saved()==2);
    request(SETTINGS_BEGIN,0,0);
    request(SETTINGS_SET,find(1,"Master Volume").id,65);
    assert(!set_env("LARECOMP_SETTINGS",argv[2]));
    request(SETTINGS_FINISH,0,0); assert(mk8_settings_values_saved()==-1 && g_settings.volume==.65f);
    assert(!set_env("LARECOMP_SETTINGS",argv[1]));
    FILE *held=fopen(argv[1],"rb"); assert(held);
    deny_writes(argv[1]);
    request(SETTINGS_FINISH,0,0); assert(mk8_settings_values_saved()==-1);
    char previous[4096]={0}; assert(fread(previous,1,sizeof previous-1,held)>0);
    assert(strstr(previous,"volume = 0.80")); fclose(held); allow_writes(argv[1]);
    request(SETTINGS_FINISH,0,0); assert(mk8_settings_values_saved()==2);
    request(SETTINGS_BEGIN,0,0);
    for(int i=0;i<32;i++) assert(mk8_settings_values_request(SETTINGS_STEP,find(2,"Mapping device").id,1));
    assert(!mk8_settings_values_request(SETTINGS_FINISH,0,0));
    mk8_settings_values_sync(); request(SETTINGS_FINISH,0,0); assert(mk8_settings_values_saved()==2);
    // Start Race can end a lobby edit while every ordinary queue slot is occupied.
    assert(!notices);
    request(SETTINGS_BEGIN,0,0);
    int volume=find(1,"Master Volume").id;
    for(int i=0;i<32;i++) assert(mk8_settings_values_request(SETTINGS_SET,volume,69));
    assert(!mk8_settings_values_request(SETTINGS_FINISH,0,0));
    assert(mk8_settings_values_request(SETTINGS_FINISH,0,SETTINGS_DETACHED));
    assert(mk8_settings_values_request(SETTINGS_FINISH,0,SETTINGS_DETACHED));
    assert(mk8_settings_values_saved()==1);
    held=fopen(argv[1],"rb"); assert(held); deny_writes(argv[1]);
    mk8_settings_values_sync();
    assert(mk8_settings_values_saved()==-1 && notices==1 && g_settings.volume==.69f);
    memset(previous,0,sizeof previous);
    assert(fread(previous,1,sizeof previous-1,held)>0 && strstr(previous,"volume = 0.65"));
    fclose(held); allow_writes(argv[1]);
    // The retry must persist the unsaved value even without another edit.
    request(SETTINGS_BEGIN,0,0); request(SETTINGS_FINISH,0,0);
    assert(mk8_settings_values_saved()==2 && notices==1);
    held=fopen(argv[1],"rb"); assert(held); memset(previous,0,sizeof previous);
    assert(fread(previous,1,sizeof previous-1,held)>0 && strstr(previous,"volume = 0.69"));
    fclose(held);
    request(SETTINGS_BEGIN,0,0);
    request(SETTINGS_SET,find(1,"Master Volume").id,66);
    assert(!set_env("LARECOMP_SETTINGS",argv[2]));
    request(SETTINGS_FINISH,0,1); assert(!reboots && mk8_settings_values_saved()==-1);
    request(SETTINGS_RESTART,0,1); assert(!reboots && mk8_settings_values_saved()==-1);
    assert(!set_env("LARECOMP_SETTINGS",argv[1]));
    request(SETTINGS_SET,master.id,150);
    request(SETTINGS_FINISH,0,1); assert(!reboots && mk8_settings_values_saved()==3);
    request(SETTINGS_RESTART,0,0); assert(!reboots && mk8_settings_values_saved()==2);
    request(SETTINGS_BEGIN,0,0); request(SETTINGS_FINISH,0,1); assert(mk8_settings_values_saved()==3);
    mk8_settings_values_context(false); request(SETTINGS_RESTART,0,1); assert(!reboots && mk8_settings_values_saved()==2);
    mk8_settings_values_context(true); request(SETTINGS_BEGIN,0,0);
    request(SETTINGS_STEP,find(MK8_MENU_INTERFACE,"Game language").id,-1);
    request(SETTINGS_FINISH,0,1); assert(mk8_settings_values_saved()==2); // Reverting to the running settings needs no restart.
    request(SETTINGS_BEGIN,0,0); request(SETTINGS_STEP,find(MK8_MENU_INTERFACE,"Game language").id,1);
    request(SETTINGS_FINISH,0,1); assert(mk8_settings_values_saved()==3);
    request(SETTINGS_RESTART,0,1); assert(reboots==1 && mk8_settings_values_saved()==4);
}
''',encoding='utf-8')
            exe=root/'test.exe'
            result=subprocess.run([*cflags(),'-O2','-UNDEBUG',
                '-I'+str(runtime),'-I'+str(ROOT/'runtime/mk8/support'),'-I'+str(deps/'include'),
                str(root/'test.c'),str(ROOT/'runtime/mk8/support/settings_values.c'),str(runtime/'settings.c'),
                str(runtime/'hle/bindings.c'),*sdl3_flags(),'-o',str(exe)],
                env=compiler_env(),capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr[-4000:])
            ini=root/'settings.ini'
            ini.write_text('pads_from_p2 = 1\r\njoycon_mode = horizontal\r\nbind_key_a = F10\r\nbind_key_zl = Left Alt\r\nbind_key_zr = Space\r\n',encoding='utf-8',newline='')
            env=dict(os.environ,LARECOMP_SETTINGS=str(ini),
                     PATH=str(deps/'bin')+os.pathsep+os.environ.get('PATH',''))
            pc=root/'pc.ini'
            launcher=['eight_players','parallel_record','prefetch_thread','chunk_submit','occlusion_visible','occlusion_known']
            options=[f'{key} = {int(i!=2)}' for i,key in enumerate(launcher)]
            pc.write_text('monitor = -1\npresentation = 99\naudio_output = 42junk\nreduce_menu_motion = 1junk\n'
                          'eight_players = 0\n' + '\n'.join(options) + '\n')
            for stage in ('pc:set','pc:load'):
                result=subprocess.run([exe,pc,root/'missing/settings.ini',stage],
                    env={**env,'LARECOMP_SETTINGS':str(pc),'SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS':'1','SDL_VIDEO_DRIVER':'dummy','SDL_AUDIO_DRIVER':'dummy'},
                    capture_output=True,text=True,timeout=25)
                self.assertEqual(result.returncode,0,result.stderr[-2000:])
            saved=pc.read_text().splitlines()
            self.assertEqual([line for line in saved if line.split(' = ')[0] in launcher],options)
            env.pop('MK8_GAMEPAD_LAYOUT', None)
            for key in ('MK8_RENHDRUM_DLL','MK8_RENHDRUM_FAILED','MK8_SETTINGS_LANGUAGE'):
                env.pop(key,None)
            if os.name == 'nt':
                usb_ini=root/'dual.ini'
                for mode, flags in [('first',{}), ('pending',{}), ('fail',{'MK8_RENHDRUM_FAILED':'1'}),
                                    ('ready',{'MK8_RENHDRUM_DLL':str(root/'renhdrum.dll')})]:
                    with self.subTest(usb=mode):
                        result=subprocess.run([exe,usb_ini,root/'missing/settings.ini','usb:'+mode],
                            env={**env,**flags,'LARECOMP_SETTINGS':str(usb_ini)},capture_output=True,text=True,timeout=25)
                        self.assertEqual(result.returncode,0,result.stderr[-2000:])
                        text=usb_ini.read_text()
                        self.assertIn('dualsense_hd = 1',text)
                        self.assertNotIn('dualsense_verified',text)
                        self.assertNotIn('rumble_intensity =',text)
            result=subprocess.run([str(exe),str(ini),str(root/'missing/settings.ini')],env=env,capture_output=True,text=True,timeout=25)
            self.assertEqual(result.returncode,0,result.stderr[-2000:])
            reload=subprocess.run([str(exe),str(ini),str(root/'missing/settings.ini'),'reload'],env=env,capture_output=True,text=True,timeout=25)
            self.assertEqual(reload.returncode,0,reload.stderr[-2000:])
            probe = root/'bloom.ini'
            for value,expected in [('0',0), ('0  \t',0), ('1',1), ('',1), ('off',1), ('00',1), ('0junk',1)]:
                probe.write_bytes(f'bloom = {value}\r\n'.encode())
                subprocess.run([exe,probe,root/'missing/settings.ini',f'bloom:{expected}'],
                               env={**env,'LARECOMP_SETTINGS':str(probe)},check=True,timeout=25)
            for value,expected in [('50  \t',50), ('51',10), ('-1',10), ('17.5',10), ('',10)]:
                probe.write_bytes(f'stick_deadzone = {value}\r\n'.encode())
                subprocess.run([exe,probe,root/'missing/settings.ini',f'deadzone:{expected}'],
                               env={**env,'LARECOMP_SETTINGS':str(probe)},check=True,timeout=25)
            # (#311) only the menu's levels are read; anything else keeps the game's own anisotropy
            for value,expected in [('16',16), ('2',2), ('8  ',8), ('3',0), ('32',0), ('-4',0), ('x',0), ('',0)]:
                probe.write_bytes(f'anisotropy = {value}\r\n'.encode())
                subprocess.run([exe,probe,root/'missing/settings.ini',f'aniso:{expected}'],
                               env={**env,'LARECOMP_SETTINGS':str(probe)},check=True,timeout=25)
            text=ini.read_text()
            self.assertNotIn('eight_players =',text)
            self.assertIn('theme = Native',text)
            self.assertIn('aspect = ultrawide',text)
            self.assertIn('volume = 1.50',text)
            self.assertIn('split_screen_60fps = 1',text)
            self.assertIn('frame_skipping = 1',text)
            self.assertIn('anisotropy = 0',text)
            self.assertIn('bloom = 0',text)
            self.assertIn('auto_hide_cursor = 0',text)
            self.assertIn('controller_vibration = 0',text)
            if os.name == 'nt':
                self.assertIn('dualsense_hd = 1',text)
            self.assertIn('rumble_intensity = 0',text)
            self.assertIn('camera_distance = 117',text)
            self.assertIn('stick_deadzone = 17',text)
            self.assertNotIn('joycon_mode',text)
            self.assertNotIn('pads_from_p2',text)
            self.assertIn('bind_key_zl = Space',text)
            self.assertIn('bind_key_a = F10',text)
            self.assertIn('bind_key_zr = Left Alt',text)
            check=root/'theme.ini'
            for token,label in [(None,'Native'), ('','Native'), ('unknown','Native'), ('Native','Native'),
                                ('Default','Native'), ('SimpleLight','Native'), ('NES','Native'), ('NESLight','Native'),
                                ('Neon','Neon'), ('Glacier','Glacier'), ('Ember  \t','Ember')]:
                with self.subTest(theme=token):
                    content=None if token is None else f'theme = {token}\n'.encode()
                    if content is not None: check.write_bytes(content)
                    subprocess.run([exe,str(check),str(root/'missing/settings.ini'),'theme:'+label],
                                   env={**env,'LARECOMP_SETTINGS':str(check)},check=True,timeout=25)
                    self.assertEqual(check.read_bytes() if check.exists() else None,content)
            legacy=root/'legacy.ini'
            legacy.write_text('resolution = 8x\nframe_gen = replay\n',encoding='utf-8')
            subprocess.run([exe,str(legacy),str(root/'missing/settings.ini'),'cross-platform'],
                           env={**env,'LARECOMP_SETTINGS':str(legacy)},check=True,timeout=25)
            text=legacy.read_text()
            self.assertIn('resolution = 4x',text)
            self.assertIn('frame_gen = replay',text)
            self.assertIn('volume = 1.50',text)


if __name__=='__main__': unittest.main()
