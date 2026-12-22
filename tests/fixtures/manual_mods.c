#include "mods.h"
#include "romfs_build.h"
#include "usermods.h"
#include "hle.h"
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void rt_log(const char *fmt, ...) { (void)fmt; }
void game_modules_loaded(void) {}
void rt_fatal_trace(void) { abort(); }
bool plat_exe_path(char *path, size_t cap) { return snprintf(path,cap,"./lookup.exe") < (int)cap; }
bool plat_remove_tree(const char *path) { (void)path; abort(); }
bool mk8_nextendo_enabled(void) { return !strcmp(getenv("MK8_NEXTENDO_TEST"),"1"); }
void mk8_settings_button_build(uint64_t page) { abort(); }
void mk8_settings_button_hover(uint64_t page,unsigned instant) { abort(); }
void mk8_settings_page_build(uint64_t page) { abort(); }
void mk8_settings_page_tick(uint64_t page,bool open) { abort(); }
bool mk8_settings_layout_available(void);  // (romfs_overlay.c: the native Menu layout is layered)
bool mk8_controller_layout_available(void);
bool mk8_variant_overlay(void);

__attribute__((section(".rst$a"),used)) static const ResetFn resets_start[1];
__attribute__((section(".rst$z"),used)) static const ResetFn resets_end[1];
static void soft_reset(void) {
    const ResetFn *start=resets_start, *end=resets_end;
    __asm__("" : "+r"(start), "+r"(end));
    for (const ResetFn *p=start; p<end; ++p) if (*p) (*p)();
}

static void check_file(const char *path, const char *expected) {
    char data[128]={0};
    FILE *f=fopen(path,"rb");
    assert(f);
    size_t n=fread(data,1,sizeof data,f);
    fclose(f);
    assert(n==strlen(expected) && !memcmp(data,expected,n));
}

static void read_asset(const char *asset,const char *expected) {
    char why[256], host[1024];
    RomfsIndex ix={0};
    assert(romfs_index("base",mods_overlay(),&ix,why,sizeof why));
    for(int i=0;i<ix.nfiles;i++) {
        if(strcmp(ix.files[i].path,asset)) continue;
        check_file(ix.files[i].host,expected);
        if(mods_romfs_override(asset,host,sizeof host)) check_file(host,expected);
        else assert(!strcmp(expected,"base"));
        return;
    }
    assert(!"asset missing from RomFS index");
}

extern bool mk8_active_romfs_mods(void);
int main(int argc, char **argv) {
    if (argc==2 && !strcmp(argv[1],"crash-snapshot")) {
        read_asset("Course/sample.bin","second");
        assert(usermods_set_enabled(0,true,NULL,0) && usermods_set_enabled(1,false,NULL,0));
        assert(usermods_move(0,1));
        usermods_note_crash();
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"variant-enable")) {
        read_asset("Course/sample.bin","first");
        assert(!mk8_variants_changed() && usermods_set_enabled(1,true,NULL,0));
        assert(mk8_variants_changed());
        soft_reset();
        read_asset("Course/sample.bin","first");
        assert(!mk8_variant_overlay() && mk8_variants_changed());
        usermods_note_crash();
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"variant-changes")) {
        read_asset("Course/sample.bin","first");
        char name[MK8_PRESET_NAME]="Both";
        int shared=-1;
        assert(!mk8_shared_mods(0,&shared,1) && !mk8_shared_mods(1,&shared,1));
        assert(!mk8_variants_changed() && mk8_mod_preset(0,MK8_PRESET_SAVE,name));
        assert(usermods_set_enabled(1,false,NULL,0) && mk8_variants_changed());
        soft_reset();
        read_asset("Course/sample.bin","first");
        assert(mk8_variants_changed() && usermods_changed_since_start());
        usermods_note_crash();
        assert(mk8_mod_preset(0,MK8_PRESET_LOAD,name) && !mk8_variants_changed());
        assert(!usermods_changed_since_start());
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"preset")) {
        char name[MK8_PRESET_NAME]="Rain and snow";
        UserMod mod;
        assert(!mk8_mod_preset(-1,MK8_PRESET_SAVE,name));
        assert(!mk8_mod_preset(3,MK8_PRESET_SAVE,name));
        assert(mk8_mod_preset(0,MK8_PRESET_SAVE,name));
        assert(usermods_set_enabled(0,true,NULL,0) && usermods_move(0,1));
        name[0]=0;
        assert(mk8_mod_preset(0,MK8_PRESET_READ,name) && !strcmp(name,"Rain and snow"));
        assert(mk8_mod_preset(0,MK8_PRESET_LOAD,name));
        assert(usermods_get(0,&mod) && !strcmp(mod.id,"A") && !mod.enabled);
        assert(usermods_get(1,&mod) && !strcmp(mod.id,"B") && mod.enabled);
        assert(mk8_mod_preset(0,MK8_PRESET_SAVE,name));
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"reject-preset")) {
        char name[MK8_PRESET_NAME]="Test";
        UserMod mod;
        assert(!mk8_mod_preset(0,MK8_PRESET_LOAD,name));
        assert(usermods_get(0,&mod) && !strcmp(mod.id,"A") && !mod.enabled);
        assert(usermods_get(1,&mod) && !strcmp(mod.id,"B") && mod.enabled);
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"blocked")) {
        UserMod mod;
        assert(!usermods_set_enabled(0,true,NULL,0));
        assert(!usermods_move(0,1));
        assert(usermods_get(0,&mod) && !mod.enabled && !strcmp(mod.id,"A"));
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"priority")) {
        UserMod mod;
        assert(usermods_set_enabled(0,true,NULL,0));
        assert(usermods_get(1,&mod) && mod.enabled);
        read_asset("Course/sample.bin","second");
        int shared=-1;
        assert(mk8_shared_mods(0,&shared,1)==1 && shared==1);
        assert(mk8_shared_mods(0,&shared,1)==1 && shared==1);
        assert(usermods_move(0,1));
        assert(mk8_shared_mods(1,&shared,1)==1 && shared==0);
        assert(usermods_set_enabled(0,false,NULL,0));
        assert(mk8_shared_mods(1,&shared,1)==0);
        return 0;
    }
    if (argc==3 && !strcmp(argv[1],"full-list")) {
        assert(usermods_count()==128);
        const char *last=argv[2];
        read_asset("Course/sample.bin",last);
        assert(!usermods_changed_since_start());
        usermods_set_enabled(127,false,NULL,0);
        assert(usermods_changed_since_start());
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"soft-reset")) {
        read_asset("Course/sample.bin","base");
        usermods_set_enabled(0,true,NULL,0);
        assert(!mk8_active_romfs_mods() && usermods_changed_since_start());
        read_asset("Course/sample.bin","base");
        soft_reset();
        read_asset("Course/sample.bin","first");
        assert(!usermods_changed_since_start());
        assert(mk8_active_romfs_mods());
        usermods_set_enabled(0,false,NULL,0);
        soft_reset();
        read_asset("Course/sample.bin","base");
        assert(!usermods_changed_since_start());
        return 0;
    }
    if (argc==2) {
        assert(usermods_count()==2);
        UserMod mod;
        assert(usermods_get(0,&mod) && !strcmp(mod.id,"A"));
        bool enable=!strcmp(argv[1],"enable");
        assert(mod.enabled!=enable);
        usermods_set_enabled(0,enable,NULL,0);
        return 0;
    }
    assert(argc==4 || argc==6);
    read_asset(argv[2],argv[3]);
    if (getenv("EXPECT_VARIANTS"))
        assert(mk8_variant_overlay()==atoi(getenv("EXPECT_VARIANTS")));
    if (argc==6) {
        assert(mk8_settings_layout_available()==atoi(argv[4]));
        assert(mk8_controller_layout_available()==atoi(argv[5]));
    }
    return 0;
}
