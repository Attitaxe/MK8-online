#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <string>
#include <strings.h>
#include <utility>
#include <vector>
#include "usermods.h"
#include "gamebanana.h"
#include "net/netcfg.h"
#include "net/nextendo.h"

#define GAME_TITLE "fixture"
static bool saved=true, back, changed, connection, disabled;
static int reboots, exits, closes, messages, signins, signouts;
static std::string action, observed;
static bool pressed(const char *label) {
    observed += std::string(label)+"\n";
    bool match=action==label && !disabled; disabled=false;
    if (match) action.clear();
    return match;
}
static bool saw(const char *label) {return observed.find(label)!=std::string::npos;}
enum { ImGuiKey_GamepadFaceRight, ImGuiKey_Escape };
namespace ImGui {
static bool IsKeyPressed(int key,bool) {return back && key==ImGuiKey_Escape;}
static bool IsItemClicked() { return false; }
static unsigned scope;
static void PushID(const char *id) {scope=(unsigned)std::hash<std::string>{}(id);}
static void PopID() {scope=0;}
static void TextWrapped(const char *, const char *msg) {assert(*msg); ++messages;}
}
#include "ui/menu_exit.h"
extern "C" bool mk8_settings_save_checked(void) {return saved;}
static void opt_begin(const char *,float) {} static void opt_end() {}
static void opt_section(const char *l) {
    if (mk8_collecting_rows()) mk8_collect_section(l);
    else observed+=std::string(l)+"\n";
}
static void opt_heading(const char *l) { opt_section(l); }
static void opt_disable_next() { disabled=true; }
static int step(const char *l,const char *v,const char *desc,bool adjust=false,bool named=true) {
    if (!mk8_collecting_rows()) return pressed(l) ? 2 : 0;
    bool enabled=!disabled; disabled=false;
    return mk8_collect_row(ImGui::scope,l,v,desc,enabled,adjust,named);
}
static bool opt_action(const char *l,const char *v,const char *d,bool named=true) {return step(l,v,d,false,named)==2;}
static bool opt_button(const char *l,const char *d) {return step(l,"",d)==2;}
static bool opt_toggle(const char *l,bool *v,bool,const char *d) {if(!step(l,*v?"On":"Off",d)) return false; *v=!*v; return true;}
static bool opt_choice(const char *l,int *v,const char *const *names,int count,int,const char *d,bool wrap=true) {
    int s=step(l,names[*v],d,true); if (!s) return false;
    int next=*v+(s==2 ? 1:s);
    if (!wrap && (next<0 || next>=count)) return false;
    *v=(next+count)%count; return true;
}
static void opt_text(const char *l,char *buf,size_t cap,const char *,const char *d) {
    if (mk8_collecting_rows()) mk8_collect_text(0,l,buf,cap,d);
}
static void rt_request_reboot(int mode) {reboots=mode;}
static void set_open(bool open) {assert(!open); ++closes;}
static void menu_close() {set_open(false);}
static void menu_toggle() {++closes;}
struct SDL_Event {int type;};
enum {SDL_EVENT_QUIT=1};
static void SDL_PushEvent(SDL_Event *e) {assert(e->type==SDL_EVENT_QUIT);++exits;}
static void SDL_OpenURL(const char *) {abort();}

static std::vector<UserMod> entries;
int usermods_count() {return (int)entries.size();}
bool usermods_get(int i,UserMod *out) {
    if ((unsigned)i>=entries.size()) return false;
    *out=entries[i]; return true;
}
const char *usermods_crash_note() {return "";}
bool usermods_changed_since_start() {return changed;}
static bool variants_changed;
bool mk8_variants_changed() {return variants_changed;}
int mk8_shared_mods(int i,int *out,int cap) {
    if(entries.size()!=2 || !entries[1-i].enabled || !cap) return 0;
    *out=1-i; return 1;
}
static bool writable=true;
bool mk8_mod_preset(int slot,int action,char *name) {
    assert(slot>=0 && slot<3);
    return writable && action!=MK8_PRESET_READ && *name;
}
bool usermods_set_enabled(int i,bool on,char *,size_t) {
    if(writable) entries.at(i).enabled=on;
    return writable;
}
bool usermods_move(int i,int dir) {
    if(writable) std::swap(entries.at(i),entries.at(i+dir));
    return writable;
}

static NxStatus account;
static NetBackend backend=NET_BACKEND_OURS;
extern "C" bool mk8_nextendo_enabled(void) {return connection;}
NetBackend net_backend_setting() {return backend;}
bool net_backend_restart_needed() {return backend!=NET_BACKEND_OURS;}
bool net_backend_select(NetBackend n) {backend=n; return true;}
int net_backend_options(const NetBackendOption **out) {
    static const NetBackendOption choices[]={{NET_BACKEND_OURS,"off","Offline","Local play",true},
                                     {NET_BACKEND_NEXTENDO,"nx","Nextendo","Online play",true}};
    *out=choices; return 2;
}
void nextendo_status(NxStatus *out) { *out=account; }
static void sign_in() {++signins;account.state=NX_WAITING_BROWSER;}
void nextendo_sign_out() {++signouts;account.state=NX_SIGNED_OUT;}
#include "prepared_actions.inc"
#include "ui/menu_play.h"
static Mk8PlaySession play_session;
void mk8_menu_play_session(Mk8PlaySession *out) { *out=play_session; }
static void nextendo_game(bool on) {
#ifdef _WIN32
    _putenv_s("MK8_NEXTENDO_TEST",on?"1":"0");
#else
    setenv("MK8_NEXTENDO_TEST",on?"1":"0",1);
#endif
}
static int native_exits;
static std::string typed;
static void menu_keyboard_title(const char *) {}
static int mk8_native_text_keyboard(const char *,int,char *out,int cap) { snprintf(out,cap,"%s",typed.c_str()); return 1; }
extern "C" void mk8_native_menu_exit() {++native_exits;}
static bool online_rows_available() {return connection;}
static void tab_mods() {mods_page();}
static void tab_online() {online_rows();}
extern "C" bool mk8_settings_shared_race(void) {return false;}
#include "ui/native_rows.inc"

static int find_row(const char *label,unsigned &rev,unsigned &depth) {
    int n=mk8_native_rows_count(&rev,&depth);
    for (int i=0;i<n;++i) {
        Mk8NativeRow row;
        assert(mk8_native_rows_get(i,rev,&row));
        if (!strcmp(row.label,label)) return i;
    }
    return -1;
}
static void select_row(const char *label,int step=0) {
    unsigned rev,depth; int i=find_row(label,rev,depth);
    assert(i>=0 && mk8_native_rows_activate(i,rev,step));
    mk8_native_rows_pump(1);
}
static Mk8NativeRow stock_row(const char *label) {
    unsigned rev,depth; int i=find_row(label,rev,depth); Mk8NativeRow row;
    assert(i>=0 && mk8_native_rows_get(i,rev,&row));
    return row;
}
static void read_only(const char *label) {
    unsigned rev,depth; int i=find_row(label,rev,depth);
    assert(i>=0 && !stock_row(label).enabled && !mk8_native_rows_activate(i,rev,0));
}
static void stock_rows() {
    for (const auto &entry : mk8_stock_labels) if (entry.tip.en) {
        for (auto lang : {MK8_MENU_EN,MK8_MENU_PT,MK8_MENU_ES}) {
            const char *tip=mk8_menu_label(lang,entry.tip);
            int units=0;
            for (const unsigned char *p=(const unsigned char *)tip;*p;++p) if ((*p&0xc0)!=0x80) units+=*p>=0xf0?2:1;
            assert(units<=40);
        }
    }
    mk8_native_rows_open(MENU_QUIT); mk8_native_rows_pump(1);
    assert(mk8_native_rows_count(nullptr,nullptr)==3);
    unsigned rev,depth; int i=find_row("Quit to Desktop",rev,depth); assert(i>=0 && !depth);
    select_row("Quit to Desktop"); unsigned before; assert(find_row("Cancel",before,depth)==0 && depth==1);
    assert(mk8_native_rows_count(nullptr,nullptr)==2);
    Mk8NativeRow warning; int yes=find_row("Yes, quit to Desktop",before,depth);
    assert(yes>=0 && mk8_native_rows_get(yes,before,&warning) && !strcmp(warning.help,mk8_progress_warning.en));
    assert(!mk8_native_rows_activate(i,rev,0) && mk8_native_rows_back());
    mk8_native_rows_pump(1); assert(find_row("Quit to Desktop",rev,depth)>=0 && !depth);
    select_row("Quit to Desktop"); saved=false; select_row("Yes, quit to Desktop");
    assert(!native_exits && find_row("Save failed",rev,depth)>=0);
    saved=true; select_row("Yes, quit to Desktop"); assert(native_exits==1);
    mk8_native_rows_open(MENU_ACCOUNT); connection=false; mk8_native_rows_pump(1);
    read_only("Infinity"); assert(!strcmp(stock_row("Infinity").value,"Offline"));
    assert(!strcmp(stock_row("Infinity").help,"Infinity: use Start game."));
    play_session.infinity=true;
    play_session.connected=play_session.signed_in=true; strcpy(play_session.username,"Kart_1"); mk8_native_rows_pump(1);
    read_only("Infinity"); assert(!strcmp(stock_row("Infinity").value,"Kart_1"));
    play_session={}; nextendo_game(true); mk8_native_rows_pump(1);
    i=find_row("Nextendo",rev,depth); assert(i>=0 && !mk8_native_rows_activate(i,rev,0));
    connection=true; mk8_native_rows_pump(1);
    read_only("Nextendo");
    assert(!strcmp(stock_row("Nextendo account").help,"Sign in through your browser"));
    select_row("Nextendo account");
    assert(!strcmp(stock_row("Nextendo account").help,"Finish signing in through your browser"));
#ifdef NX_SHEET
    read_only("Nextendo account");
#else
    int first_attempt=signins;
    select_row("Nextendo account"); assert(signins==first_attempt+1);
#endif
    select_row("Cancel sign-in");
    account.state=NX_SIGNED_IN; strcpy(account.username,"Local racer"); mk8_native_rows_pump(1);
    auto signed_in=stock_row("Nextendo account");
    assert(!strcmp(signed_in.value,account.username) && !strcmp(signed_in.help,"Your Nextendo username"));
    read_only("Nextendo account"); assert(stock_row("Sign out").enabled);
    account.state=NX_ERROR; strcpy(account.message,"Fixture error"); mk8_native_rows_pump(1);
    assert(!strcmp(stock_row("Nextendo account").help,account.message));
    mk8_native_rows_open(MENU_MODS); mk8_native_rows_pump(1);
    select_row("Mod presets"); read_only("Load preset");
    select_row("Save current setup"); assert(mk8_mods_depth()==2);
    select_row("Cancel"); read_only("Load preset");
    typed="Test setup"; select_row("Preset name"); typed.clear();
    select_row("Save current setup"); select_row("Save preset"); read_only("Preset saved");
    assert(!strcmp(stock_row("Load preset").value,"Test setup"));
    select_row("Load preset"); writable=false; select_row("Load preset"); read_only("Preset failed");
    writable=true; select_row("Load preset"); select_row("Load preset"); read_only("Preset loaded");
    select_row("Preset slot",1); read_only("Load preset");
    assert(mk8_native_rows_back()); mk8_native_rows_pump(1);
    select_row("A mod");
    for (auto row : {"Category","Licence","Overrides","Code patches"}) read_only(row);
    assert(stock_row("A mod").enabled && stock_row("Load order").adjustable);
    select_row("Load order",1); assert(g_mod==1);
    select_row("Load order",-1); assert(g_mod==0); read_only("Overridden by");
    assert(!strcmp(stock_row("Overridden by").value,"#2  B mod"));
    changed=false;
    assert(mk8_native_rows_back()); mk8_native_rows_pump(1);
    i=find_row("A mod",rev,depth);
    assert(i==2 && mk8_native_mod_return_row(rev)==i && mk8_native_mod_return_row(rev-1)<0);
    select_row("A mod"); select_row("Load order",1);
    assert(find_row("Remove",rev,depth)<0);
    i=find_row("A mod",rev,depth);
    assert(mk8_native_rows_activate(i,rev,0)); strcpy(entries[g_mod].id,"replacement-with-same-display-name");
    mk8_native_rows_pump(1); assert(entries[g_mod].enabled);
    writable=false; select_row("Load order",-1); read_only("Save failed"); assert(g_mod==1);
    writable=true;
    assert(mk8_native_rows_back()); mk8_native_rows_pump(1);
    typed="A mod"; select_row("Search installed"); assert(find_row("B mod",rev,depth)<0);
    typed.clear(); select_row("Clear search"); assert(find_row("B mod",rev,depth)>=0);
    i=find_row("A mod",rev,depth); assert(mk8_native_rows_activate(i,rev,0));
    mk8_native_rows_close(); mk8_native_rows_pump(1);
    assert(g_mod==-1 && mk8_native_rows_count(nullptr,nullptr)==0);
    entries.clear(); mk8_native_rows_open(MENU_MODS); mk8_native_rows_pump(1); read_only("No mods installed");
    for (int n=0;n<40;n++) {
        UserMod m={};
        snprintf(m.name,sizeof m.name,"Mod %d",n);
        strcpy(m.id,m.name); strcpy(m.category,m.name);
        entries.push_back(m);
    }
    mk8_native_rows_pump(1);
    assert(find_row("Mod 39",rev,depth)>=0);
}

static void quit(const char *which) {
    observed.clear(); action=which; tab_quit(.65f,true);
    assert(!saw("About") && !saw("Version"));
}
static void mods(const char *which) {action=which;mods_page();}
static void online(const char *which) {action=which;online_rows();}
int main() {
    quit(""); assert(!saw("Return to Launcher"));
#ifdef _WIN32
    _putenv_s("MK8_LAUNCHER_QUIT","1");
#else
    setenv("MK8_LAUNCHER_QUIT","1",1);
#endif
    quit("Quit to Desktop"); assert(mk8_quit_choice==3);
    quit("Cancel"); assert(mk8_quit_consumed_back && !mk8_quit_choice && !exits);
    assert(mk8_quit_detail_back() && !exits);
    quit("Restart Game"); back=true; quit(""); back=false;
    assert(mk8_quit_detail_back() && !reboots);
    for (int i=1;i<=3;++i) {
        quit(i==1 ? "Restart Game" : i==2 ? "Return to Launcher" : "Quit to Desktop");
        const char *yes=i==1 ? "Yes, restart the game" : i==2 ? "Yes, return to launcher" : "Yes, quit to Desktop";
        reboots=0; saved=false; quit(yes); assert(!reboots && !exits && messages);
        saved=true; quit(yes);
        assert(i==1 ? reboots==1 && !exits : !reboots && exits==1 && mk8_quit_status()==(i==2 ? 81 : 82));
        exits=0;
    }

    mods(""); assert(saw("No mods installed") && !mk8_mods_detail_back());
    UserMod one={},two={}; strcpy(one.name,"A mod"); strcpy(two.name,"B mod");
    strcpy(one.license,"MIT"); strcpy(one.category,"Racing"); one.has_exefs=true;
    strcpy(one.id,"mod-a"); strcpy(two.id,"mod-b"); one.has_romfs=two.has_romfs=true; one.nfiles=two.nfiles=1; two.enabled=true;
    entries={one,two}; mods("A mod"); assert(g_mod==0);
    mods("A mod"); assert(entries[0].enabled);
    mods("Load order"); assert(g_mod==1 && !strcmp(entries[1].name,"A mod"));
    back=true; mods(""); back=false; assert(g_mod==-1 && mods_page_used_back());
    changed=true; variants_changed=true; observed.clear(); mods("");
    assert(observed.find("Variant changes")!=std::string::npos && observed.find("Restart the game to apply")==std::string::npos);
    variants_changed=false; saved=false; reboots=0; mods("Restart the game to apply"); assert(!reboots);
    mods("Cancel"); assert(!confirm_restart && !reboots);
    mods("Restart the game to apply"); mods("Yes, restart the game"); assert(!reboots && confirm_restart);
    saved=true; mods("Yes, restart the game"); assert(reboots==1 && !confirm_restart);
    connection=false; online("Nextendo account"); assert(!signins);
    connection=true; online("Nextendo account"); assert(signins==1 && account.state==NX_WAITING_BROWSER);
    online("Cancel sign-in"); assert(signouts==1);
    account.state=NX_SIGNED_IN; online("Sign out"); assert(signouts==2);
    online("Online backend"); assert(backend==NET_BACKEND_NEXTENDO);
    saved=false; reboots=0; online("Restart the game now"); assert(!reboots);
    saved=true; online("Restart the game now"); assert(reboots==1);
    stock_rows();
}
