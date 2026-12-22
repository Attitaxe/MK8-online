"""Version-locked 4.0.1 cosmetic hooks. Patch build copies after all other guest adapters."""

import re
from functools import cache
from pathlib import Path

from guest_source import verified_bytes

HEADERS = Path(__file__).resolve().parents[1] / 'runtime/mk8/variants'
# The generator writes CRLF on Windows and LF on Linux.
ORIGINAL = {
    23: '43ce69890fca2f0ea84aba592b760223edd6907a735e7be2ffd15f9b64a79a8d',
    39: '856d93d5730fbd4679c3cac1e599f2fbb72f44513f075992b1b94026792fbcce',
    43: '3d3ac64cbefbc3ac33d2ab8838dfee065be0c0bc1be50af5dac32c033697bb7a',
    78: '1747939c15bd64f57f465d97b8e316601ad4c10d065cbf39fde5b6a1da14a167',
    82: 'bcacfa659a58ddf02404e9923512e29ae324fa507b9187ba8fd7218660389f13',
    84: 'e12f3b7f0fe95b474b9ad0e36a2c55746693197cac9e7188d517027b15fafcc4',
    90: 'c4453bf41ffb70113caa06960f8a9b054237598c99becf4c69727bccd9c98643',
    92: 'e9121a1dd2c77d067c9ef5d886bb9120641a2fae8b53139aa1330fee84dabea4',
    95: '2a5c2cb3f8b0eed924735ee9a67e8ccf7a6b0a87d221863cf3c3a37248120b38',
    96: '26ea43f5b7f5cd48d5091ce5269e641de62931f605ffd1ece247639aede6f67f',
    102: '0279ac7c16968a46b634f85b194a0c76a595e69d8753e7becd99c06af410e451',
    103: '3dc46a06603c7b19cb5a9defe64cb0076c5fb53008231313f8bb99edc0874f62',
    104: '94fa5ebf09aab1bfa04c4361072588e666fdd43155fc0296b5615896ac73fe2f',
    108: 'ac17f16300f484e1837ea1094ca6b7da0e7712d75263c6a0c27b090d7f6c69b1',
    123: 'e82dcf395d3ca90bd6d3f640bab777a238931df2ff19c95f14f9e557743a4f22',
    140: 'a53881e585152ff4dc0af23df4020a9dba81d11c2a73a115f1b318ca8d959b24',
    165: '605ddf6a7a25b3d155a13e6542c1231327eff7d43040907652eda1837a328c7d',
    181: 'db277311f3d3d04374348608952e24e8b52440fda9200f1fa8817835a77e6fbe',
    185: '8f0f7647437a277c7de5a23e7db848894cdee95ede448180c7e89eebec6bb56d',
    186: 'db7fd27817b7f336a83ee3e8bf23ffbb8864c41a3db6a31e88668b6f0098002d',
    234: 'bc0054fde03f21f9c9d04de4f9c27f549be7eb01b2bdd9ce7a55eaac33f5df7d',
}


def replace(text, site, code):
    if text.count(site) != 1:
        raise ValueError(f'Unexpected 4.0.1 variant site {site[:80]}')
    return text.replace(site, code)


def patch_unit(src, original, output):
    match = re.fullmatch(r'main_(\d{3})\.c', original.name)
    if original.parent.name != 'main' or not match or int(match[1]) not in ORIGINAL:
        return src
    index = int(match[1])
    verified_bytes(original, ORIGINAL[index], f'Unexpected 4.0.1 variant unit {original.name}')
    text = src.read_bytes().decode().replace('\r', '')
    for site, code in hooks()[index]:
        text = replace(text, site, code)
    if index == 78:
        text = preview_keys(text)
    if index == 186:
        text = worker_keys(text)
    target = output / 'variants' / original.name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        '#include <stdlib.h>\n#include <string.h>\nint variants_enabled(void);\n' + text,
        encoding='utf-8',
        newline='\n',
    )
    return target


def enabled(code):
    return '\n    if (variants_enabled()) {\n' + code.strip('\n') + '\n    }'


def preview_keys(s):
    # Match the paint key in the grid check, the protected-record pass and the worker.
    for start, base in [('3ddbdc', 8), ('3dc014', 8), ('3dc368', 88)]:
        i = s.index('0x7000' + start + 'ull; f_7000399e84(c);')
        j = s.index('\n}', i)
        n = 0

        def paint(match):
            nonlocal n
            n += 1
            return (
                match[0]
                + f'\n    if (variants_enabled()) {{ extern int registered(unsigned); if(LD32(c->sp+{base}+12)>16 && registered(LD32(c->sp+{base}+8))) c->x[{match[1]}]=LD32(c->sp+{base}+12); }}'
            )

        area = re.sub(
            r'    \{ uint64_t ea = c->x\[(?:19|20)\] \+ 0x10ull; uint64_t v = LD8\(ea\); c->x\[(\d+)\] = \(uint64_t\)\(v\); \}',
            paint,
            s[i:j],
            count=2,
        )
        if n != 2:
            raise ValueError('Unexpected preview paint keys')

        # Only extend the cache keys, never the player's equipment IDs or the stat tables.
        def cache_key(match):
            reg = match[2]
            kind = {'0x0ull': 0, '0x4ull': 1, '8': 2, '0x8ull': 2}[match[1]]
            return (
                match[0]
                + f'\n    if (variants_enabled()) {{ extern unsigned vehicle_key(uint64_t,unsigned,unsigned); c->x[{reg}]=vehicle_key(c->sp+{base},{kind},c->x[{reg}]); }}'
            )

        area, count = re.subn(
            r' \{ uint64_t ea = c->x\[(?:19|20)\] \+ (0x0ull|0x4ull|8|0x8ull); uint64_t (?:a|v) = LD32\(ea\)[^;\n]*; c->x\[(\d+)\] = .*',
            cache_key,
            area,
            count=3,
        )
        if count != 3:
            raise ValueError('Unexpected preview part keys')
        s = s[:i] + area + s[j:]
    return s


def worker_keys(s):
    anchor = '0x70008923a4ull; f_700085b484(c);'
    i = s.index(anchor)
    j = s.index('\n}', i)
    needle = '    { uint64_t ea = c->x[20] + 0x10ull; uint64_t v = LD8(ea); c->x[23] = (uint64_t)(v); }'
    return (
        s[:i]
        + replace(
            s[i:j],
            needle,
            needle
            + enabled(r"""
        extern int registered(unsigned);
        if(registered(c->x[25])){
            if(c->x[28]>16) c->x[23]=c->x[28];
        }"""),
        )
        + s[j:]
    )


@cache
def hooks():
    edits = {index: [] for index in ORIGINAL}

    def raw(index, site, code):
        edits[index].append((site, site + '\n' + code))

    def add(index, site, code):
        edits[index].append((site, site + enabled(code)))

    def sub(index, site, code):
        edits[index].append((site, enabled(code) + ' else {\n' + site + '\n    }'))

    raw(181, '#include "cpu.h"', '_Thread_local int variant_seat;')
    call = '    c->x[30] = 0x700085e624ull; f_700085f394(c);'
    sub(
        181,
        call,
        """    {
    uint64_t obj=c->x[2], owner=c->x[19];
    int driver=c->x[1]==0x7000f0c80cull && obj && !(obj&7) && owner+0x30==obj;
"""
        + call
        + """
    char *path=driver?(char *)LD64(obj+8):NULL;
    extern int model_path(unsigned,unsigned,char *);
    int uid=path ? model_path(variant_seat-1,LD32(owner+8),path):0;
    if(uid){
        ST32(owner+12,uid+16);
    }
    }""",
    )

    # Only stage matching paint assets for this driver.
    for addr in ('684', '6a0', '6ac', '6d0', '6dc', '6f8', '704', '71c'):
        line = f'    c->x[30] = 0x700085e{addr}ull; f_700085f394(c);'
        sub(
            181,
            line,
            """    {uint64_t part=c->x[2], desc=c->x[19];
"""
            + line
            + r"""
    extern void paint_path(unsigned,const char *,char *);
    if(LD32(desc+12)>16)paint_path(LD32(desc+8),(const char*)LD64(desc+0x38),(char*)LD64(part+8));
    }""",
        )

    for site, kind, offset in [('634', 0, 0x88), ('644', 2, 0x138), ('664', 1, 0xE0), ('674', 1, 0x190)]:
        line = f'    c->x[30] = 0x700085e{site}ull; f_700085f394(c);'
        sub(
            181,
            line,
            """    {uint64_t obj=c->x[2],desc=c->x[19];
"""
            + line
            + r"""
   extern void vehicle_path(unsigned,unsigned,char*);
   if(obj==desc+%d)vehicle_path(variant_seat-1,%d,(char*)LD64(obj+8));}"""
            % (offset, kind),
        )

    raw(78, '#include "cpu.h"', 'static uint64_t variant_view[4];')
    site = '    c->x[30] = 0x70003defbcull; f_700013d540(c);'
    query = '    c->pc = c->x[8]; c->x[30] = 0x70003df140ull; rt_dispatch(c);'
    add(
        78,
        site,
        r"""
    static int last[4];
    if(c->x[0] && c->x[20]<4 && c->x[0]==variant_view[c->x[20]] && LD32(c->x[0]+0x358)==3){
        unsigned player=(unsigned)c->x[20];
        extern int variant_model(unsigned);
        extern unsigned vehicle_change(unsigned);
        int pick=variant_model(player)+256*vehicle_change(player);
        if(pick!=last[player]){
            // The preview cache outlives the roster. Mirror 86e8e4 and 89fc4c before requesting a redraw.
            Cpu saved=*c;
            f_70008ace28(c);
            uint64_t roster=c->x[0];
            *c=saved;
            int active=0;
            if(roster && !(roster&7)){
                unsigned index=LD32(roster+0x1cc+4*player), count=LD32(roster+0x50);
                uint64_t entries=LD64(roster+0x58);
                active=index<12 && index<count && entries && !(entries&7) && LD64(entries+8*index);
            }
            if(active){
                ST8(c->x[0]+0x350,1);
            }else{
                variant_view[player]=0;
            }
            last[player]=pick;
        }
    }""",
    )
    sub(
        78,
        query,
        r"""    if(c->x[20]<4){
        unsigned player=(unsigned)c->x[20];
        variant_view[player]=LD32(c->x[1]+12)<52 ? c->x[21] : 0;
    }
    { extern _Thread_local int variant_seat;
    int old=variant_seat;
    variant_seat=(int)c->x[20]+1;
"""
        + query
        + '\n    variant_seat=old; }',
    )
    for site, fn, idx in [
        ('3050', '892338', 21),
        ('3078', '8920ec', 21),
        ('30a0', '892338', 21),
        ('30b8', '892080', 21),
        ('3284', '8920ec', 22),
    ]:
        line = f'    c->x[30] = 0x700088{site}ull; f_7000{fn}(c);'
        sub(
            185,
            line,
            """    {
    extern _Thread_local int variant_seat;
    int old=variant_seat;
    extern unsigned variant_pad(unsigned);
    variant_seat=variant_pad(c->x[%d]);
%s
    variant_seat=old;
    }"""
            % (idx, line),
        )
    for addr, reg, slot in [('884b38', 9, 20), ('882f74', 8, 22)]:
        line = f'    c->pc = c->x[{reg}]; c->x[30] = 0x7000{addr}ull; rt_dispatch(c);'
        # 884b38 receives a roster entry directly. The asynchronous worker uses a model slot.
        owner = 'variant_record_pad(c->x[8],NULL)' if addr == '884b38' else f'variant_pad(c->x[{slot}])'
        sub(
            185,
            line,
            f"""    {{ extern _Thread_local int variant_seat;
    extern unsigned variant_pad(unsigned);
    extern unsigned variant_record_pad(uint64_t,unsigned *);
    int old=variant_seat;
    variant_seat={owner};
{line}
    variant_seat=old; }}""",
        )

    # 16fab4 stores the seat. 14c5e4 reads BODY flag 1 for the lamp constructor at 170540.
    add(
        43,
        '    c->x[30] = 0x7000170524ull; f_700014c5e4(c);',
        r"""
    if(c->x[0]==1 && c->x[19] && !(c->x[19]&7) && c->x[23] && !(c->x[23]&7)){
        uint64_t spec=LD64(c->x[23]+8);
        if(spec && !(spec&7) && LD16(spec+0xfac)==0xfb8 && LD32(spec+0x14)<41){
            extern unsigned selected_body(unsigned,unsigned);
            extern int hidden_lamps(unsigned,unsigned);
            unsigned seat=LD32(c->x[19]+0xa8),id=LD32(spec+0x14),uid=selected_body(seat,id);
            if(hidden_lamps(id,uid))c->x[0]=0;
        }
    }""",
    )
    # 4.0.1, 8821c0 rebuilds the model roster. Both loader branches can skip empty slots.
    add(185, '    FN_ENTER(0x70008821c0ull);', '    { extern void variant_begin_roster(void); variant_begin_roster(); }')
    # 882394 and 882430. The loader remaps a ghost to slot zero in View Ghost.
    for reg in (26, 21):
        add(
            185,
            f'    {{ uint64_t ea = c->x[8] + (c->x[{reg}] << 3); uint64_t v = LD64(ea); c->x[8] = (uint64_t)(v); }}',
            '    { extern void variant_owner(unsigned,uint64_t); variant_owner(c->x[22],c->x[8]); }',
        )
    header = '\n'.join((HEADERS / name).read_text() for name in ('registry.h', 'preferences.h', 'selector.h'))
    raw(108, '#include "cpu.h"', header)
    add(108, '    FN_ENTER(0x70004bbd18ull);', '    variant_focus(c->x[0],c->x[1]);')
    add(108, '    FN_ENTER(0x70004ba77cull);', '    variant_tick(c);')
    add(108, '    FN_ENTER(0x70004bb6a0ull);', '    if(c->x[0]==page) variant_leave();')
    for addr, reg, kind in [('2568', 22, 1), ('2644', 21, 0), ('2720', 25, 2)]:
        code = '    if((uint32_t)c->x[21]!=~0u)c->x[21]&=0xffffu;\n' if kind == 2 else ''
        add(
            186,
            'L_700089' + addr + ':;',
            code
            + """    {extern unsigned vehicle_key(uint64_t,unsigned,unsigned);
   c->x[%d]=vehicle_key(LD64(c->x[19]+0xd38),%d,c->x[%d]);}"""
            % (reg, kind, reg),
        )
    # W3 sizes both the name pool and the texture array before the 4.0.1 preload loops.
    for slots, menu in ((0x126, 0), (0x176, 1)):
        add(
            82,
            f'    c->x[3] = (uint32_t)({slots:#x}ull);',
            f'        extern unsigned variant_icon_slots(int);\n        c->x[3] += variant_icon_slots({menu});',
        )
    raw(
        84,
        '#include "cpu.h"',
        r"""
extern const char *icon_tag(const char *,unsigned);
extern int variant_icon_name(char *, unsigned, const char *);""",
    )
    for address in ('414ad0', '414bec'):
        add(
            84,
            f'    c->x[30] = 0x7000{address}ull; f_70008b63f8(c);',
            r"""
    { uint64_t buf=c->x[29]-0xa8;
    char *name=(char*)LD64(buf+8);
    for(unsigned uid=1;name && uid<=255;uid++){
        const char *tag=icon_tag(name,uid);
        if(!tag)continue;
        Cpu saved=*c;
        char original[64];
        if(LD32(buf+16)!=sizeof original || !memchr(name,0,sizeof original))break;
        strcpy(original,name);
        if(!variant_icon_name(name,LD32(buf+16),tag))continue;
        c->x[0]=c->x[20]; c->x[1]=buf; c->x[2]=0; c->x[3]=c->sp+0xa8;
        ST32(c->x[3],0);
        c->x[30]=0x7000%sull;
        f_70008b63f8(c);
        strcpy(name,original);
        *c=saved;
    }}"""
            % address,
        )
    raw(
        84,
        '    FN_ENTER(0x70004157b8ull);',
        r"""
    extern unsigned variant_record_pad(uint64_t,unsigned *);
    uint64_t origin=c->x[30];
    unsigned player=!variants_enabled() ? ~0u : origin==0x70005207c4ull ? (unsigned)c->x[21] :
        origin==0x700050afd4ull || origin==0x7000519468ull ? (unsigned)c->x[20] :
        origin==0x7000517e68ull ? (unsigned)c->x[19] :
        origin==0x70005237d4ull ? variant_record_pad(c->x[25],NULL)-1u : ~0u;""",
    )
    add(
        84,
        '    c->x[30] = 0x7000415860ull; f_7000414c68(c);',
        r"""
    {char *name=(char*)LD64(c->sp+0x30);
    extern int variant_model(unsigned);
    extern int race_model(unsigned);
    unsigned choice=origin==0x70005237d4ull?variant_model(player):race_model(player);
    const char *tag=choice?icon_tag(name,choice):NULL;
    if(tag){
        variant_icon_name(name,LD32(c->sp+0x38),tag);
    }}""",
    )

    result = '    c->x[30] = 0x700052081cull; f_7000423a0c(c);'
    sub(
        123,
        result,
        r"""    {
    extern const void *result_name(unsigned,const uint16_t*);
    uint64_t old_sp=c->sp;
    const void *label=result_name((unsigned)c->x[21],(const uint16_t*)c->x[1]);
    if(label){
        c->sp-=128;
        memcpy((void*)c->sp,label,116);
        c->x[1]=c->sp;
    }
"""
        + result
        + """
    c->sp=old_sp;
    }""",
    )

    # A successful Gold unlock branches around the normal launch point at 4bc590.
    add(
        108,
        'L_70004bc0ec:;',
        r"""
    if(c->x[20]==page && LD32(c->x[19]+44)<4){
        unsigned i=LD32(c->x[19]+44),driver=LD32(c->x[29]-52);
        slots[i].gold=focus_id(i)==13 && (driver==13 || driver==37) && LD32(c->x[29]-56)==5;
    }""",
    )
    add(
        108,
        'L_70004bc590:;',
        r"""
    if(c->x[20]==page && LD32(c->x[19]+44)<4){
        unsigned i=LD32(c->x[19]+44),driver=LD32(c->x[29]-52),mode=LD32(c->x[29]-56);
        slots[i].gold=0;
        if(slots[i].focused && family(driver)==focus_id(i) && (driver!=44 || mode==8) &&
           (focus_id(i)!=13 || registered(13) || mode==5)){
            // Birdo must have passed the game's DLC check before opening the custom grid.
            slots[i].gold=focus_id(i)==13 && mode==5;
            ST32(c->x[29]-56,5);
        }
    }
""",
    )
    add(
        108,
        'L_70004bc624:;',
        r"""
    if(c->x[20]==page && c->x[8] && LD32(c->x[19]+44)<4){
        unsigned id=LD32(c->x[19]+44);
        win[id]=c->x[8];
    }
""",
    )

    # 4.0.1 mode 5 uses 18h-byte cells. Extend its one row before native positioning.
    # The native two-choice button otherwise looks up driver -1 for the third tile.
    add(
        92,
        'L_7000467fc4:;',
        r"""
    {extern int variant_picture(uint64_t,unsigned*);
    if(c->x[8]>=2 && variant_picture(LD64(c->x[19]+0x138),NULL)>=0)c->x[8]=1;}""",
    )
    add(
        92,
        'L_70004699d8:;',
        r"""
    { extern void grid_bounds(uint64_t,uint64_t,uint64_t);
      grid_bounds(c->x[19],c->x[1],c->x[2]); }""",
    )
    # Center the last partial row and its cursor by the same cell spacing.
    add(
        90,
        """    fp_op_s(c, FOP_ADD, 0, 0, 1);
    { uint64_t ea = c->sp + 0x38ull; ST32(ea, VS32(0)); }""",
        '    {extern void center_row(uint64_t,unsigned,unsigned,void*);center_row(c->x[19],c->x[24],c->x[26],(void*)(c->sp+0x38));}',
    )
    add(
        90,
        """    { uint64_t ea = c->x[21] + 0x110ull; c->v[0] = LD32(ea); }
    (void)(subs32(c, (uint32_t)c->x[9], (uint32_t)((uint32_t)c->x[8])));
    fp_op_s(c, FOP_ADD, 1, 1, 4);""",
        '    {extern void center_row(uint64_t,unsigned,unsigned,void*);center_row(c->x[21],c->x[8],LD32(c->x[21]+0x168),&c->v[1]);}',
    )
    site = '    c->x[30] = 0x700046b040ull; f_7000453f94(c);'
    sub(92, site, '    {extern void grid_cells(Cpu *);grid_cells(c); }\n' + site)
    site = '    { uint64_t ea = c->x[8] + 0x2034ull; ST32(ea, (uint32_t)c->x[21]); }'
    sub(
        103,
        site,
        r"""    { extern int variant_window(uint64_t); extern void pick_variant(uint64_t,unsigned,uint64_t);
    if(variant_window(c->x[19])>=0) pick_variant(c->x[19],c->x[21],c->x[8]+0x2034);
    else
"""
        + site
        + """
    }""",
    )
    add(
        103,
        'L_70004b3b34:;',
        r"""    { extern int variant_window(uint64_t);extern unsigned focus_id(unsigned);
    int i=variant_window(c->x[19]);if(i>=0)ST32(c->x[1],focus_id(i)); }""",
    )
    add(
        103,
        'L_70004b4158:;',
        r"""    { extern int variant_window(uint64_t);extern unsigned focus_id(unsigned);
    int i=variant_window(c->x[19]);if(i>=0)ST32(c->x[2],focus_id(i)); }""",
    )
    add(
        84,
        '    c->x[30] = 0x7000415860ull; f_7000414c68(c);',
        r"""
    {extern int variant_picture(uint64_t,unsigned*);
    char *name=(char*)LD64(c->sp+0x30);
    if(name && origin==0x7000468598ull && (!strcmp(name,"tc_Chara_GoldMario^l.bntx")||!strcmp(name,"tc_Chara_MetalMario^l.bntx"))){
        unsigned cell=0;
        int seat=variant_picture(LD64(c->sp+0xa8),&cell);
        if(seat>=0){
            extern const char *picker_icon(unsigned,unsigned);
            variant_icon_name(name,LD32(c->sp+0x38),picker_icon(seat,cell));
        }
    }}""",
    )
    add(
        104,
        'L_70004b52d0:;',
        r"""    { extern int variant_window(uint64_t);extern unsigned focus_id(unsigned);
    int i=variant_window(c->x[19]);if(i>=0)ST32(c->x[2],focus_id(i)); }""",
    )

    # Mode 5 restores Metal Mario's name during the closing animation. A custom
    # window already has the committed label from variant_tick, including on B.
    site = '    c->x[30] = 0x70004b5580ull; f_70004b43b4(c);'
    sub(
        104,
        site,
        r"""    { extern int variant_window(uint64_t);
    if(variant_window(c->x[19])<0){
"""
        + site
        + """
    }}""",
    )

    # The 4.0.1 stock name resolver normally writes straight to the panel.
    # Capture its UTF-16 text only for the matching synchronous preview request.
    site = '    c->x[30] = 0x70004b4cc0ull; f_70004be370(c);'
    sub(
        104,
        site,
        r"""    { extern int variant_name(uint64_t,const uint16_t*);
    if(!variant_name(c->x[0],(const uint16_t*)c->x[1])){
"""
        + site
        + """
    }}""",
    )

    site = '    c->x[30] = 0x70004b2e78ull; f_70004694fc(c);'
    sub(
        102,
        site,
        r"""    {extern int variant_window(uint64_t);extern void variant_init(uint64_t,int);
    int seat=variant_window(c->x[19]);
    if(seat>=0)variant_init(c->x[0],seat);}
"""
        + site,
    )

    add(
        140,
        '    { uint64_t ea = c->x[25] + 0x58ull; ST8(ea, (uint32_t)c->x[20]); }',
        '    {extern void bind_wave(Cpu *);bind_wave(c);}',
    )

    raw(165, '#include "cpu.h"', '_Thread_local uint64_t emitter;')
    site = '    c->x[30] = 0x700073d230ull; f_70007674b8(c);'
    sub(165, site, '    {uint64_t old=emitter;emitter=c->x[19];\n' + site + '\n    emitter=old;}')

    # These IDs have per-driver thumbnails in 4.0.1. All other icons follow the original lookup.
    raw(
        84,
        '#include "cpu.h"',
        r"""
extern const char *variant_thumb(unsigned,unsigned *,unsigned *,unsigned *);
static _Thread_local uint64_t part_panels[4][3];
void variant_parts(uint64_t panel,unsigned seat){
    if(panel && seat<4 && LD32(panel+0x274)<3)part_panels[seat][LD32(panel+0x274)]=panel;
}""",
    )
    add(
        95,
        '    FN_ENTER(0x7000474bf0ull);',
        r"""
    if(c->x[30]>=0x70004c0544ull && c->x[30]<=0x70004c07acull){
        extern void variant_parts(uint64_t,unsigned);
        variant_parts(c->x[0],(unsigned)c->x[20]);
    }""",
    )
    add(
        84,
        '    c->x[30] = 0x700040f32cull; f_70008b63f8(c);',
        r"""
    for(unsigned k=0;;k++){
        const char *thumb=variant_thumb(k,NULL,NULL,NULL);
        if(!thumb)break;
        Cpu saved=*c;
        c->sp-=64;
        c->x[0]=c->x[20];c->x[1]=c->sp;c->x[2]=0;c->x[3]=c->sp+56;
        ST64(c->sp,LD64(saved.sp+0x48));ST64(c->sp+8,c->sp+16);
        strcpy((char*)c->sp+16,thumb);
        ST32(c->x[3],0);
        c->x[30] = 0x700040f32cull; f_70008b63f8(c);
        *c=saved;
    }""",
    )
    raw(
        84,
        '    FN_ENTER(0x700041071cull);',
        r"""
    unsigned driver=variants_enabled()?LD32(c->x[3]):~0u, seat=~0u;
    const char *alternate=NULL;
    uint64_t origin=c->x[30];
    if(driver<52 && (origin==0x7000474178ull || origin==0x7000474258ull || origin==0x7000474330ull)){
        extern int variant_model(unsigned);
        unsigned kind=(unsigned)c->x[1],part=(unsigned)c->x[2];
        for(unsigned i=0;i<4;i++)if(kind<3 && LD64(c->x[20])==part_panels[i][kind])seat=i;
        for(unsigned k=0;;k++){
            unsigned tk,tp,td;
            const char *thumb=variant_thumb(k,&tk,&tp,&td);
            if(!thumb)break;
            if(variant_model(seat)==td+1 && kind==tk && part==tp)alternate=thumb;
        }
    }""",
    )
    add(84, '    c->x[30] = 0x700041074cull; f_700040f884(c);', '    if(alternate)goto L_7000410770;')
    add(
        84,
        '    c->x[30] = 0x70004107d4ull; f_700040f544(c);',
        '    if(alternate)strcpy((char*)LD64(c->sp+0x20),alternate);',
    )

    add(
        39,
        '    c->x[30] = 0x700013db14ull; f_700016ca28(c);',
        r"""
    if(c->x[21]<12){
        uint64_t unit=LD64(LD64(c->x[19]+0xc8)+c->x[26]);
        extern void variant_actor(unsigned,uint64_t);
        variant_actor(c->x[21],LD64(unit+0x28));
    }""",
    )

    site = '    c->x[30] = 0x70000a5d1cull; f_70000a2548(c);'
    sub(
        23,
        site,
        r"""    {extern _Thread_local uint64_t kart_actor;
    uint64_t old=kart_actor;
    kart_actor=c->x[19];
"""
        + site
        + """
    kart_actor=old;}""",
    )
    add(
        165,
        '    c->x[30] = 0x700073bca8ull; f_700075be90(c);',
        r"""
    {extern _Thread_local uint64_t kart_actor;
    extern void variant_source(uint64_t,uint64_t);
    if(kart_actor)variant_source(kart_actor,LD64(c->x[21]+0x170));}""",
    )

    add(
        96,
        'L_7000476708:;',
        r"""
    {extern int variant_model(unsigned);
    uint64_t panel=c->x[19], entries=LD64(panel+0xc0);
    unsigned n=LD32(panel+0xcc),seat=LD32(panel+0x1e8);
    extern unsigned paired_part(unsigned);
    unsigned wanted=paired_part(seat);
    if(wanted<41 && LD32(panel+0x274)==0 && LD32(panel+0x278)==2 && entries &&
       LD32(panel+0xb8)==1 && n<=LD32(panel+0xbc) && n<=42){
        for(unsigned j=0;j<n;j++)if(LD32(entries+16*j)==wanted){
            ST64(panel+0x110,(uint64_t)j<<32); ST64(panel+0x118,(uint64_t)j<<32);
            ST64(panel+0x120,0);break;
        }
    }}""",
    )
    add(
        140,
        'L_70005fc114:;',
        r"""
    if(c->x[28]<5 && c->x[26]<4){
        extern void driver_input(unsigned,uint64_t);
        driver_input(c->x[26],c->x[19]+0x58+c->x[26]*0xc40);
        extern void kart_input(unsigned,uint64_t);
        kart_input(c->x[26],c->x[19]+0x58+c->x[26]*0xc40);
    }""",
    )

    add(108, '    FN_ENTER(0x70004c24f4ull);', '    kart_tick(c);')
    raw(108, '    FN_ENTER(0x70004c1fe0ull);', '    unsigned vehicle_player=(unsigned)c->x[1];')
    for kind, (pc, part) in enumerate([('2404', 'c->x[29]-0x14'), ('23a8', 'c->sp+0x1c'), ('2364', 'c->sp+0x18')]):
        line = f'    c->x[30] = 0x70004c{pc}ull; f_70004be370(c);'
        sub(
            108,
            line,
            """    {
   uint64_t saved_sp=c->sp;
   unsigned uid=selection(vehicle_player,%d,LD32(%s));
   if(uid){
       c->sp-=128;
       memcpy((void*)c->sp,fleet[uid].label,sizeof fleet[uid].label);
       c->x[1]=c->sp;
   }
%s
   c->sp=saved_sp;
   }"""
            % (kind, part, line),
        )
    # 4.0.1 FMAT. A missing animation sampler is 0xff. Take the native
    # missing-texture branch before indexing either material array.
    site = '    c->x[30] = 0x7000ad0898ull; f_700062d73c(c);'
    sub(
        234,
        site,
        r"""    {
        uint64_t mat=LD64(c->x[21]);
        if(mat && !(mat&7) && LD64(c->x[19])==mat && LD32(mat)==0x54414d46u &&
           c->x[1]>=LD8(mat+0xa9))goto L_7000ad08c8;
    }
"""
        + site,
    )
    return edits
