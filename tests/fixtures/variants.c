#include <assert.h>
#include "registry.h"
#include "preferences.h"

static _Bool mounted;
_Bool mk8_variant_overlay(void) {
    return mounted;
}

int main(int argc, char **argv) {
    assert(argc == 2);
    assert(!variants_enabled());
    mounted = 1;
    assert(variants_enabled() == atoi(argv[1]));
    if (variants_enabled()) {
        assert(variants()->h.drivers == 1 && !strcmp(registry[1].model, "Luigi"));
        remember(&prefs.drivers[0][1], pack_key(registry[1].token));
    }

    char name[64] = "tc_Chara_GoldMario^l.bntx";
    assert(variant_icon_name(name, sizeof name, "AnimalGirlA"));
    assert(!strcmp(name, "tc_Chara_AnimalGirlA^l.bntx"));
    assert(variant_icon_name(name, sizeof name, "SplatoonGirl02"));
    assert(!strcmp(name, "tc_Chara_SplatoonGirl02^l.bntx"));
    assert(!variant_icon_name(name, 16, "XYZ"));
    char large[65];
    memset(large, 'x', sizeof large - 1);
    large[64] = 0;
    assert(!variant_icon_name(name, sizeof name, large));
    assert(!strcmp(name, "tc_Chara_SplatoonGirl02^l.bntx"));
    memset(name, 'x', sizeof name);
    assert(!variant_icon_name(name, sizeof name, "XYZ"));
    return 0;
}
