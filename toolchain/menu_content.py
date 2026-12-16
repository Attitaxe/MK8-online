"""Expose each shared page's innermost Back action to Native pointer navigation."""
from settings_menu import ROOT, replace


def prepare_stock_rows(runtime):
    ui = runtime/'ui'
    for name in ('settings_children.h','native_rows_host.h','menu_row_labels.h','native_rows.inc'):
        (ui/name).write_bytes((ROOT/'runtime/mk8/ui'/name).read_bytes())
    declarations = ui/'option_rows.h'
    signature = 'void opt_section(const char *title);'
    declarations.write_text(replace(declarations.read_text(encoding='utf-8'), signature,
                                    signature + '\nvoid opt_heading(const char *title);'), encoding='utf-8')
    rows = ui/'option_rows.mm'
    text = '#include "menu_language.h"\n#include "native_rows_host.h"\n' + rows.read_text(encoding='utf-8')
    for signature, code in (
        ('void opt_begin(const char *id, float scale)', 'g_next_disabled=false; ImGui::PushID(id); return;'),
        ('void opt_end(void)', 'ImGui::PopID(); return;'),
        ('void opt_section(const char *title)', 'mk8_collect_section(title); return;'),
        ('bool opt_text_editing(const char *label)', 'return false;'),
        # (settings_menu.py adds the optional arrow step used by the camera distance row)
        ('bool opt_text(const char *label, char *buf, size_t cap, const char *hint, const char *desc, int *step)',
         'return mk8_collect_text(ImGui::GetID(label),label,buf,cap,desc);'),
    ):
        marker = signature + ' {'
        text = replace(text,marker,marker+'\n    if (mk8_collecting_rows()) { '+code+' }')
    marker = '               bool arrows = false) {'
    text = replace(text,marker,marker+'''
    if (mk8_collecting_rows()) {
        const bool enabled=!g_next_disabled;
        g_next_disabled=g_held=false;
        return mk8_collect_row(ImGui::GetID(label),label,value.c_str(),desc,enabled,arrows,upper);
    }''')
    # Keep the original ID for focus and text entry, and never translate user mod names.
    marker = '    ImGui::PushID(label);'
    text = text.replace(marker,marker+'\n    if (upper) label=mk8_setting_title(mk8_menu_language(),label);',1)
    rows.write_text(text,encoding='utf-8')

    menu = ui/'menu.mm'
    text = '#include "native_rows_host.h"\n' + menu.read_text(encoding='utf-8')
    marker = 'void opt_heading(const char *t) {'
    text = replace(text,marker,marker+'\n    t=mk8_setting_title(mk8_menu_language(),t);')
    # Keep the existing widgets, including provider choices and live shader progress.
    start = text.index('    opt_heading("Display");')
    end = text.index('    opt_end();', start)
    video = text[start:end]
    text = replace(text, 'static void tab_display(void) {', 'static void tab_display(int section = -1) {')
    blocks = [
        ('INTERFACE', '    opt_heading("Display");'),
        ('VIDEO', '    mk8_video_choice(MK8_MENU_ASPECT,'),
        ('GAMEPLAY', '    opt_toggle(mk8_menu_option(MK8_MENU_SPLIT_SCREEN_60FPS)'),
        ('ADVANCED', '    mk8_video_toggle(MK8_MENU_FRAME_SKIPPING,'),
        ('GRAPHICS', '    opt_toggle(mk8_menu_option(MK8_MENU_BLOOM)'),
        ('GAMEPLAY', '    int distance = mk8_settings_camera_distance();'),
        ('VIDEO', '    bool fs = g_settings.fullscreen;'),
        ('INTERFACE', '    mk8_video_toggle(MK8_MENU_SHOW_FPS,'),
        ('VIDEO', '    mk8_video_toggle(MK8_MENU_AUTO_HIDE_CURSOR,'),
        ('GRAPHICS', '    opt_heading("Rendering");'),
        ('GAMEPLAY', '    opt_heading("Game");'),
        ('ADVANCED', '    {   // the shader compile-ahead'),
    ]
    offsets = [video.index(marker) for _, marker in blocks] + [len(video)]
    if offsets != sorted(offsets):
        raise ValueError('Unexpected video control order')
    grouped = []
    for i, (group, _) in enumerate(blocks):
        part = video[offsets[i]:offsets[i+1]]
        grouped.append(f'    if (section < 0 || section == MENU_{group}) {{\n{part}    }}\n')
    text = replace(text, video, ''.join(grouped))
    for title in ('Display', 'Rendering', 'Game', 'Shaders'):
        marker = f'opt_heading("{title}");'
        text = replace(text, marker, 'if (section < 0) ' + marker)
    start = text.index('    opt_heading("System language");')
    end = text.index('    opt_heading("Controls");',start)
    language = text[start:end].replace('choice(language.label,', 'choice(mk8_setting_title(mk8_menu_language(),language.label),')
    text = replace(text,text[start:end],'')
    marker = 'static void tab_display(int section = -1) {'
    text = replace(text, marker, 'static void mk8_language_options() {\n' + language + '}\n' + marker)
    marker = '    opt_begin("##video", scale);'
    text = replace(text,marker,marker+'\n    if (section == MENU_INTERFACE || section < 0) mk8_language_options();')
    text = replace(text,'#include "mk8_hub.h"','#include "mk8_hub.h"\n#include "native_rows.inc"')
    text = replace(text,'if (!open && !kbd && !g_settings.show_fps','if (!open && !kbd && !mk8_native_rows_active() && !g_settings.show_fps')
    text = replace(text,'    ImGui::NewFrame();','    ImGui::NewFrame();\n    if (!kbd && mk8_native_rows_active()) mk8_native_rows_pump(scale);')
    text = replace(text,'void menu_toggle(void) { if (!g_open.load()', 'void menu_toggle(void) { if (mk8_collecting_rows()) return; if (!g_open.load()')
    text = replace(text,'mk8_quit_consumed_back=ask &&','mk8_quit_consumed_back=!mk8_collecting_rows() && ask &&')
    # The same game keyboard can clear a search filter. Stock name entry continues to require a nonempty name.
    sig = 'extern "C" int menu_keyboard_run(const char *initial, int max_len, char *out, int cap)'
    text = replace(text,sig+' {','extern "C" void nvn_represent(void);\nstatic int mk8_keyboard_run(const char *initial,int max_len,char *out,int cap,bool allow_empty) {')
    text = replace(text,'    extern void nvn_represent(void);  // runtime/nvn/objects.c\n','')
    text = replace(text,'bool ok = g_kbd.load() == 2 && g_kbd_text[0];','bool ok = g_kbd.load() == 2 && (allow_empty || g_kbd_text[0]);')
    marker = '// The tab bar and its pages,'
    text = replace(text,marker,sig+' { return mk8_keyboard_run(initial,max_len,out,cap,false); }\n'
                   'static int mk8_native_text_keyboard(const char *initial,int max_len,char *out,int cap) { return mk8_keyboard_run(initial,max_len,out,cap,true); }\n\n'+marker)
    menu.write_text(text,encoding='utf-8')

def prepare(runtime):
    header = ROOT/'runtime/mk8/ui/menu_exit.h'
    (runtime/'ui/menu_exit.h').write_bytes(header.read_bytes())
    menu = runtime / 'ui/menu.mm'
    text = menu.read_text(encoding='utf-8')
    start = text.index('static void tab_quit(float scale, bool in_game) {')
    end = text.index('    const char *lost', start)
    original = text[start:end]
    marker = '    if (ask && (ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight, false) || ImGui::IsKeyPressed(ImGuiKey_Escape, false)))'
    if original.count(marker) != 1:
        raise ValueError('Quit confirmation Back handling changed')
    text = replace(text, original, """#include "menu_exit.h"
static int mk8_quit_choice;
static bool mk8_quit_save_failed;
static bool mk8_quit_consumed_back;
static bool mk8_quit_detail_back(void) {
    bool pending=mk8_quit_choice!=0 || mk8_quit_consumed_back;
    mk8_quit_choice=0; mk8_quit_consumed_back=mk8_quit_save_failed=false;
    return pending;
}
static void tab_quit(float scale, bool in_game) {
    int &ask=mk8_quit_choice;
    mk8_quit_consumed_back=ask && (ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight,false) || ImGui::IsKeyPressed(ImGuiKey_Escape,false));
    if (mk8_quit_consumed_back) ask=0;
    if (!ask) mk8_quit_save_failed=false;
""")
    text = replace(text, 'if (opt_action(ask == 3 ?', 'if (mk8_menu_exit_ready(opt_action(ask == 3 ?')
    text = replace(text, 'if (opt_action("Cancel", "", "Stays where you are.")) ask = 0;',
                   'if (opt_action("Cancel", "", "Stays where you are.")) { ask=0; mk8_quit_consumed_back=true; }')
    text = replace(text, 'ask == 1 ? d1 : d2)) {\n            settings_save();',
                   'ask == 1 ? d1 : d2), mk8_quit_save_failed)) {')
    text = replace(text, '''    opt_section("About");
    opt_action("Version", app_version(), "This program's version (and build number, in an app). Please include it "
               "in bug reports.", false);
''', '')
    start = text.index('// "v0.5.3" and, in an app bundle')
    end = text.index('#include "menu_exit.h"',start)
    text = text[:start] + text[end:]
    menu.write_text(text,encoding='utf-8')

    mods = runtime / 'ui/mods_page.mm'
    text = mods.read_text(encoding='utf-8')
    # Keep the pinned online rows. MK8 uses the launcher to install and delete mods.
    start = text.index('static bool g_back_used;')
    end = text.index('// The Online tab', start)
    installed = (ROOT/'runtime/mk8/ui/installed_mods.inc').read_text(encoding='utf-8')
    text = text[:start] + installed + text[end:]
    text = replace(text, '#include "option_rows.h"', '#include "option_rows.h"\n#include "menu_exit.h"')
    mods.write_text(text,encoding='utf-8')

    online = runtime/'ui/online_rows.mm'
    text = online.read_text(encoding='utf-8')
    text = replace(text,'''    if (opt_action("Nextendo account", val, ad)) {
#ifdef NX_SHEET
        if (st.state != NX_SIGNED_IN && st.state != NX_WAITING_BROWSER) sign_in();  // (the sheet may be up)
#else
        if (st.state != NX_SIGNED_IN) sign_in();
#endif
    }''','''    bool can_sign_in=st.state!=NX_SIGNED_IN;
#ifdef NX_SHEET
    can_sign_in=can_sign_in && st.state!=NX_WAITING_BROWSER;
#endif
    if (!can_sign_in) opt_disable_next();
    if (opt_action("Nextendo account",val,ad) && can_sign_in) sign_in();''')
    text = replace(text, '#include "option_rows.h"', '#include "option_rows.h"\n#include "imgui.h"\n#include "menu_exit.h"')
    text = replace(text, '        if (opt_action("Restart the game now",',
                   '        static bool failed;\n        if (mk8_menu_exit_ready(opt_action("Restart the game now",')
    text = replace(text, 'last save is lost."))\n            rt_request_reboot(1 /* RT_REBOOT_GAME */), menu_toggle();',
                   'last save is lost."), failed))\n            rt_request_reboot(1 /* RT_REBOOT_GAME */), menu_toggle();')
    online.write_text(text,encoding='utf-8')
    prepare_stock_rows(runtime)
