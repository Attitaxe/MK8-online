"""Extend the prepared 4.0.1 settings layouts, preserving the original entries."""

import shutil
from struct import pack, pack_into, unpack_from

import camera_layout as ca
import settings_layout as sl
from ctgp_pack import (
    _gob,
    bntx_add_textures,
    bntx_textures,
    rgba8_linear,
    sarc_read,
    sarc_write,
)

from .archives import MENU_BUDGET, add_icons, check_menu, compress, image, menu_growth
from .archives import unpack as yaz0_decode
from .catalog import aliases, pages, paint, part_keys, parts, portraits


def files(b):
    return {n: v for n, _, _, v, _ in sarc_read(b)['files']}


def inn(m, name):
    return [v for _, _, _, v, _ in sarc_read(yaz0_decode(m[name + '.szs']))['files']]


def block(b, k):
    (arr,) = unpack_from('<Q', b, 0x28)
    return unpack_from('<Q', b, arr + 8 * list(bntx_textures(b)).index(k))[0]


def extract(b, k):
    fmt, w, h, mip, size, q, off = bntx_textures(b)[k]
    assert fmt == 0xB06 and mip == 1 and w == h
    return b[off : off + size]


def repack(src, replace):
    inner = sarc_read(yaz0_decode(src))
    return compress(sarc_write(inner, replace, by_index=True), int.from_bytes(src[8:12], 'big'))


def borrow_textures(texture, sources):
    # Use the stock descriptors and raw image data. The helper allocates one block per texture.
    info = bntx_textures(texture)
    tmp = bytearray(texture)
    additions = []
    templates = {}
    for i, (src, key, alias) in enumerate(sources):
        _, _, _, mips, size, _, offset = bntx_textures(src)[key]
        if size not in templates:
            templates[size] = list(info)[len(templates)]
        template = templates[size]
        assert mips == 1 and info[template][3] == 1, (key, size, mips)
        pack_into('<I', tmp, block(texture, template) + 0x50, size)
        additions.append((alias, template, src[offset : offset + size]))
    result = bytearray(bntx_add_textures(bytes(tmp), additions))
    for (_, template, pixels), (src, key, alias) in zip(additions, sources):
        pack_into('<I', result, block(result, template) + 0x50, info[template][4])
        target = block(result, alias)
        donor = block(src, key)
        result[target + 16 : target + 96] = src[donor + 16 : donor + 96]
        desc = bntx_textures(result)[alias]
        assert desc[:6] == bntx_textures(src)[key][:6] and result[desc[6] : desc[6] + desc[4]] == pixels
    return bytes(result)


player_colors = ['ffdb16ff', '30ffffff', 'ff3434ff', '59ff26ff']


def extra_panes(nodes, players):
    return players * sum(n[:4] in (b'pan1', b'pic1', b'wnd1', b'txt1') for n in nodes)


def build(rows, asset, rom, settings, root, language):
    panes = []
    drivers = [r for r in rows if 'slot' in r]
    fleet = [r for r in rows if 'uid' in r]

    def get(n):
        return files((settings / f'{n}.sarc').read_bytes())

    ui = root / 'UI/cmn'
    ui.mkdir(parents=True, exist_ok=True)
    for r in fleet:
        for role, _, alias in aliases(r):
            target = root / (alias + '.szs')
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(asset(r, role), target)
    for r in drivers:
        if 'texture' in r['assets']:
            target = root / f'DriverTex/{r["tag"]}_Tex{r["color"]:02d}.szs'
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(asset(r, 'texture'), target)
        for role, key in [('model', 'Driver/{}'), ('suit', 'Driver/{}Suit')] + [
            (f'paint{i}', pat) for i, pat in enumerate(paint)
        ]:
            if role not in r['assets']:
                continue
            target = root / (key.format(r['tag']) + '.szs')
            target.parent.mkdir(exist_ok=True, parents=True)
            src = asset(r, role)
            shutil.copyfile(src, target)
            assert target.read_bytes() == src.read_bytes()

    def portrait(row, role, k, b):
        ref = bntx_textures(b)[k]
        _, w, h, _, size, layout, _ = ref
        pix = image(asset(row, role), w, h, optional=True) if role in row['assets'] else None
        if pix is None:
            pix = bytes(
                sample[((y * 128 // h) * 128 + (x * 128 // w)) * 4 + c]
                for y in range(h)
                for x in range(w)
                for c in range(4)
            )
        assert len(pix) == 4 * w * h
        out = bytearray(size)
        for y in range(h):
            for x in range(w):
                i = _gob(x, y, w * 4, 4, 1 << layout)
                out[i : i + 4] = pix[(y * w + x) * 4 : (y * w + x) * 4 + 4]
        assert rgba8_linear(out, w, h, 1 << layout) == pix and len(out) == size
        return bytes(out)

    def patch_icons(archive, src, ns, side=None):
        ins = inn(archive, src)
        i = next(i for i, b in enumerate(ins) if b[:4] == b'BNTX')
        original = b = bytes(ins[i])
        if side:
            # The packaged block height is in 8-row GOBs. Tile whole blocks without padding.
            template = 'tc_Chara_Sample^l'
            assert bntx_textures(b)[template][:6] == (0xB06, 128, 128, 1, 65536, 4)
            dst_at = block(b, template)
            b = bytearray(original)
            pack_into('<II', b, dst_at + 0x24, side, side)
            pack_into('<I', b, dst_at + 0x34, {96: 2, 64: 3}[side])
            pack_into('<I', b, dst_at + 0x50, side * side * 4)
            b = bytes(b)
        items = []
        for r in drivers:
            for kind, role, _, _ in portraits:
                if ns == kind:
                    k = template if side else 'tc_' + role + '_' + r['ui'] + '^l'
                    items.append(('tc_' + role + '_' + r['tag'] + '^l', k, portrait(r, role, k, b)))
        new = add_icons(b, items) if items else b
        if side:
            new = bytearray(new)
            at = block(new, template)
            new[at + 16 : at + 96] = original[dst_at + 16 : dst_at + 96]
            new = bytes(new)
        for key, old, pixels in items:
            assert extract(new, key) == pixels and extract(new, old) == extract(original, old)
        return repack(archive[src + '.szs'], {i: new})

    menu = get('menu')
    icons = next(t for t in inn(menu, 'mn_L_CharaIcon_00') if t[:4] == b'BNTX')
    sample = rgba8_linear(extract(icons, 'tc_Chara_Sample^l'), 128, 128, 16)

    def add_grid_textures(data, names):
        images = []
        sources = {}
        for row, name in zip(badges, names):
            # Use the shared Inkling badge. The orange outfit uses a different texture format.
            key = 'Emblem_' + (row['kart'][:3] if row['slot'] in (41, 42) else row['kart'])
            emblem = yaz0_decode((rom / ('Kart/Emblem/' + key + '.szs')).read_bytes())[4096:]
            fmt, w, h, mips, size, tile, offset = bntx_textures(emblem)[key]
            assert (w, h, mips, tile) == (256, 256, 9, 3) and fmt in (0x1C01, 0x1C06, 0x1E01, 0x1E06)
            images.append(emblem[offset : offset + 65536])
            sources[name] = (emblem, key)
        assert all(len(p) == 65536 for p in images)
        first = next(iter(bntx_textures(data)))
        tmp = bytearray(data)
        pack_into('<I', tmp, block(data, first) + 0x50, 65536)
        out = bytearray(bntx_add_textures(bytes(tmp), [(name, first, p) for name, p in zip(names, images)]))
        pack_into('<I', out, block(out, first) + 0x50, bntx_textures(data)[first][4])
        for name, p in zip(names, images):
            i = block(out, name)
            source, key = sources[name]
            t = block(source, key)
            out[i + 0x10 : i + 0x60] = source[t + 0x10 : t + 0x60]
            pack_into('<H', out, i + 0x16, 1)
            pack_into('<I', out, i + 0x50, 65536)
            desc = bntx_textures(out)[name]
            assert desc[3:5] == (1, 65536) and out[desc[6] : desc[6] + 65536] == p
        return bytes(out)

    badges = [r for r in drivers if r['vid'] == r['slot']]

    def grid(archive, name):
        ins = inn(archive, name)
        li = next(i for i, b in enumerate(ins) if b[:4] == b'FLYT')
        ti = next(i for i, b in enumerate(ins) if b[:4] == b'BNTX')
        l = ins[li]
        parts = [b for _, b in sl.sections(l)]
        idx = lambda k: next(i for i, b in enumerate(parts) if b[:4] == k)
        tx = idx(b'txl1')
        table = parts[tx]
        (count,) = unpack_from('<H', table, 8)
        names = [table[12 + off :].split(b'\0')[0] for off in unpack_from('<%dI' % count, table, 12)]
        extra = ['rv' + r['tag'] + '^l' for r in badges]
        texture = add_grid_textures(ins[ti], extra)
        controls = []
        common = get('common')
        for layout, key in [
            ('cm_L_ChangeBtn_00', 'tc_ChangeArrowBase_T^s'),
            ('cm_L_NXBtnIconL_00', 'NXBtnIconL_00^t'),
            ('cm_L_NXBtnIconR_00', 'NXBtnIconR_00^t'),
        ]:
            assets = inn(common, layout)
            data = next(b for b in assets if b[:4] == b'BNTX')
            flyt = next(b for b in assets if b[:4] == b'FLYT')
            mat = ca._materials(next(b for _, b in sl.sections(flyt) if b[:4] == b'mat1'))[0]
            assert unpack_from('<H', mat, 44)[0] == 0 and list(bntx_textures(data))[0] == key
            controls.append((data, key, 'rvPage%d' % len(controls) + key[-2:], mat))
        texture = borrow_textures(texture, [c[:3] for c in controls])
        pager = len(extra)
        extra.extend(c[2] for c in controls)
        names.extend(n.encode() for n in extra)
        new = bytearray(b'txl1' + pack('<IHH', 0, len(names), 0) + bytes(4 * len(names)))
        for i, n in enumerate(names):
            pack_into('<I', new, 12 + i * 4, len(new) - 12)
            new += n + b'\0'
        new += bytes(-len(new) % 4)
        pack_into('<I', new, 4, len(new))
        parts[tx] = bytes(new)
        mi = idx(b'mat1')
        mats = ca._materials(parts[mi])
        first = len(mats)
        btn = next(x for x in inn(menu, 'mn_L_CharaWinSlctBtn_00') if x[:4] == b'FLYT')
        src = next(
            m
            for _, v in sl.sections(btn)
            if v[:4] == b'mat1'
            for m in ca._materials(v)
            if m.startswith(b'P_Chara_01')
        )
        for j in range(len(extra)):
            mat = bytearray(src if j < pager else controls[j - pager][3])
            mat[:28] = extra[j].encode().ljust(28, b'\0')
            pack_into('<H', mat, 44, count + j)
            mats.append(mat)
        parts[mi] = ca._material_table(parts[mi], mats)
        nodes = []

        def pic(name, x, y, w, h, mat, sx=1, tint='ffffffff'):
            p = bytearray(sl.pane(b'pic1', name, x, y))
            pack_into('<2f', p, 76, w, h)
            pack_into('<f', p, 68, sx)
            p += bytes.fromhex(tint) * 4 + pack('<HBB', mat, 1, 0)
            p += pack('<8f', 0, 0, 1, 0, 0, 1, 1, 1)
            pack_into('<I', p, 4, len(p))
            nodes.append(bytes(p))

        for j, r in enumerate(badges):
            for suffix, y, size in [('', 209, 106), ('2', 141, 74)]:
                tag = r['tag'] + suffix
                nodes.extend([sl.pane(b'pan1', 'N_Badge' + tag, 0, y, visible=False), ca.BEGIN])
                pic('P_Badge' + tag, 0, 0, size, size, first + j)
                nodes.append(ca.END)
        for i, color in enumerate(player_colors):
            for j, side in enumerate((-1, 1)):
                tag = f'{i}{j}'
                nodes.extend([sl.pane(b'pan1', 'N_DriverPage' + tag, side * 202, 0, visible=False), ca.BEGIN])
                pic('P_Drop' + tag, 1, 17, 42, 30, first + pager + 1 + j, tint='000000b0')
                pic('P_Key' + tag, 0, 20, 42, 30, first + pager + 1 + j, tint=color)
                pic('P_Shade' + tag, 1, -19, 38, 38, first + pager, -side, '000000a0')
                pic('P_Turn' + tag, 0, -16, 38, 38, first + pager, -side, color)
                nodes.append(ca.END)
        end = ca._children_end(parts, ca._pane_index(parts, b'pan1', 'N_Change_02'))
        panes.append(extra_panes(nodes, 4))
        parts[end:end] = nodes
        return repack(archive[name + '.szs'], {li: ca._layout(l, parts), ti: texture})

    def save(name, mods):
        orig = (settings / (name + '.sarc')).read_bytes()
        out = (
            sl.pack_entries((files(orig) | mods).items()) if name == 'menu' else sarc_write(sarc_read(orig), mods)
        )
        if len(out) > sl.LIMIT:
            raise ValueError(
                f'{name} archive requires {len(out) / 1048576:.1f} MiB, above the 32 MiB limit. Disable some variants and retry.'
            )
        verify = files(out)
        assert all(verify[k] == v for k, v in mods.items())
        (ui / (name + '.sarc')).write_bytes(out)

    updates = {'mn_L_CharaWin_00.szs': grid(menu, 'mn_L_CharaWin_00')} if drivers else {}
    # Character-specific thumbnails are separate from the three portrait icons.
    part = 'mn_L_KartParts_00'
    textures = inn(menu, part)
    ti = next(i for i, t in enumerate(textures) if t[:4] == b'BNTX')
    stock = textures[ti]
    template = 'tc_KP_K_Sbm^l'
    ref = bntx_textures(stock)[template]
    assert ref[:6] == (0xB06, 200, 128, 1, 106496, 4)
    stock = bytearray(stock)
    items = []
    for r in rows:
        for j, tag in enumerate(parts if 'slot' in r else [r['model']]):
            role = 'thumb' if 'uid' in r else f'thumb{j}'
            if role not in r['assets']:
                continue
            path = asset(r, role)
            key = 'vpAlt%d^l' % r['uid'] if role == 'thumb' else 'tc_KP_' + tag + '_' + r['tag'] + '^l'
            if path.suffix == '.bntx':
                b = path.read_bytes()
                info = bntx_textures(b)
                assert list(info) == [path.stem] and info[path.stem][:6] == ref[:6]
                offset = info[path.stem][6]
                pixels = b[offset : offset + ref[4]]
            else:
                raw = image(path, 200, 128)
                assert len(raw) == 200 * 128 * 4
                pixels = bytearray(ref[4])
                for y in range(128):
                    for x in range(200):
                        i = _gob(x, y, 800, 4, 16)
                        pixels[i : i + 4] = raw[(y * 200 + x) * 4 : (y * 200 + x + 1) * 4]
                assert rgba8_linear(pixels, 200, 128, 16) == raw
            assert len(pixels) == ref[4]
            items.append((key, template, bytes(pixels)))
    stock = bytes(stock)
    if items:
        new_parts = new = add_icons(stock, items)
        for key, _, pixels in items:
            desc = bntx_textures(new)[key]
            assert desc[:6] == ref[:6] and new[desc[6] : desc[6] + desc[4]] == pixels
        updates[part + '.szs'] = repack(menu[part + '.szs'], {ti: new})

    # Extend each player's own native kart slot, retaining the stock animation and transforms.
    def parts_popup(name):
        assets = inn(menu, name)
        li = next(i for i, v in enumerate(assets) if v[:4] == b'FLYT')
        ti = next(i for i, v in enumerate(assets) if v[:4] == b'BNTX')
        layout = assets[li]
        parts = [v for _, v in sl.sections(layout)]
        assert [s[:4] for s in parts[:4]] == [b'lyt1', b'txl1', b'mat1', b'pan1']

        def resource(arc, key, kind):
            return next(v for v in inn(arc, key) if v[:4] == kind)

        def sections(arc, key):
            return [v for _, v in sl.sections(resource(arc, key, b'FLYT'))]

        def find(src, key):
            return next(v for v in src if v[:4] == key)

        font = sections(get('race'), ca.BUTTON)
        label = next(v for v in font if v[:4] == b'txt1' and ca._name(v) == 'T_BtnText_00')
        pic = sections(menu, 'mn_L_CharaWinSlctBtn_00')
        material = next(m for m in ca._materials(find(pic, b'mat1')) if m.startswith(b'P_Chara_01'))
        sources = [
            (resource(menu, 'mn_L_ItemSwitch_Item_00', b'BNTX'), 'tc_Item_Star^l', 'vpStar^l'),
            (resource(get('common'), 'cm_L_NXBtnIconX_00', b'BNTX'), 'NXBtnIconX_00^t', 'vpBtnX^t'),
        ]
        tiles = {}
        for r in fleet:
            key = r['model']
            if key not in tiles:
                icon = 'tc_KP_' + key + '^l'
                src = stock
                if icon not in bntx_textures(stock):
                    candidates = sorted((rom / 'UI/cmn/menu').glob('tc_KP_' + key + '_*^l.bntx'))
                    path = next((p for p in candidates if p.stem.endswith('_Mro^l')), candidates[0])
                    src, icon = path.read_bytes(), path.stem
                tiles[key] = len(sources)
                sources.append((src, icon, 'vp' + key + '^l'))
            if 'thumb' in r['assets']:
                icon = 'vpAlt%d^l' % r['uid']
                tiles[r['uid']] = len(sources)
                sources.append((new_parts, icon, icon))
        win = sections(menu, 'mn_L_CharaWin_00')
        common = get('common')
        cursor = sections(common, 'cm_L_KPSlotCursor_00')
        arrow = sections(common, 'cm_L_ChangeBtn_00')
        donor_ids = {}

        def borrow(arc, layout, keys):
            data = resource(arc, layout, b'BNTX')
            for key in keys:
                assert key not in donor_ids
                donor_ids[key] = len(sources)
                sources.append((data, key, 'vpD%d' % len(sources) + key[-2:]))

        borrow(
            menu,
            'mn_L_CharaWin_00',
            [
                'tc_MtBlock_8x8^r',
                'tc_MtCarbon_16x16^s',
                'tc_MtMarioKartLogo_00^s',
                'tc_FrameSh_Frame_BL^s',
                'tc_FrameSh_Frame_TL^s',
                'tc_FrameSh_out_BL^q',
                'tc_FrameSh_out_TL^q',
                'ym_RankingBase_T_00^s',
                'ym_RankingBaseCover_B_00^t',
                'ym_RankingBaseCover_T_00^t',
            ],
        )
        borrow(
            common,
            'cm_L_KPSlotCursor_00',
            ['ym_SlotCursorBase_T^d', 'ym_SlotCursorCover_B^f', 'ym_SlotCursorCover_T^f', 'ym_SlotCursorGlw_T^d'],
        )
        borrow(common, 'cm_L_ChangeBtn_00', ['tc_ChangeArrowBase_T^s'])
        symbols = ['tc_SettingsIcon_Machine^s', 'ym_MachineIcon_T_Std^s', 'ym_MachineIcon_G_Std^s']
        borrow(menu, 'mn_L_SlctName_00', symbols)
        btn = sections(common, 'cm_L_OkBtn_00')
        borrow(
            common,
            'cm_L_OkBtn_00',
            ['tc_UnderBtn_Base_L^s', 'tc_UnderBtn_Base_R^s', 'tc_UnderBtn_Cover_L^f', 'tc_UnderBtn_Cover_R^f'],
        )
        result = borrow_textures(assets[ti], sources)
        table = parts[1]
        (count,) = unpack_from('<H', table, 8)
        names = [table[12 + off :].split(b'\0')[0] for off in unpack_from('<%dI' % count, table, 12)]
        names.extend(alias.encode() for _, _, alias in sources)
        new = bytearray(b'txl1' + pack('<IHH', 0, len(names), 0) + bytes(4 * len(names)))
        for i, k in enumerate(names):
            pack_into('<I', new, 12 + i * 4, len(new) - 12)
            new += k + b'\0'
        new += bytes(-len(new) % 4)
        pack_into('<I', new, 4, len(new))
        mats = ca._materials(parts[2])
        start = len(mats)
        for i, (_, _, alias) in enumerate(sources):
            m = bytearray(material)
            m[:28] = alias.encode().ljust(28, b'\0')
            pack_into('<H', m, 44, count + i)
            mats.append(m)
        solid = next(k for k, m in enumerate(mats) if m.startswith(b'W_SlotGraduation_00C ') and len(m) == 44)
        textmat = len(mats)
        mats.append(ca._materials(find(font, b'mat1'))[unpack_from('<H', label, 88)[0]])

        def copy_mats(layout, ids):
            tx = find(layout, b'txl1')
            offsets = unpack_from('<%dI' % unpack_from('<H', tx, 8)[0], tx, 12)
            keys = [tx[12 + off :].split(b'\0')[0].decode() for off in offsets]
            originals = ca._materials(find(layout, b'mat1'))
            remap = {}
            for j in ids:
                m = bytearray(originals[j])
                m[:28] = ('vpMat%d' % len(mats)).encode().ljust(28, b'\0')
                for index in range(m[28] & 3):
                    pos = 44 + 4 * index
                    key = keys[unpack_from('<H', m, pos)[0]]
                    pack_into('<H', m, pos, count + donor_ids[key])
                remap[j] = len(mats)
                mats.append(m)
            return remap

        frame_mats = copy_mats(win, [*range(1, 21), *range(22, 27), *range(51, 56), *range(58, 68)])
        cursor_mats = copy_mats(cursor, range(5))
        arrow_mats = copy_mats(arrow, [0, 1])
        button_mats = copy_mats(btn, range(1, 7))
        parts[1:3] = [bytes(new), find(font, b'fnl1'), ca._material_table(parts[2], mats)]
        nodes = []

        def group(key, x=0, y=0):
            nodes.extend([sl.pane(b'pan1', key, x, y, visible=False), ca.BEGIN])

        def box(x, y, w, h, top='ffffffff', bottom=None, mat=solid):
            p = bytearray(sl.pane(b'pic1', 'P_Vp' + str(len(nodes)), x, y))
            pack_into('<2f', p, 76, w, h)
            p += bytes.fromhex(top) * 2 + bytes.fromhex(bottom or top) * 2 + pack('<HBB', mat, 1, 0)
            p += pack('<8f', 0, 0, 1, 0, 0, 1, 1, 1)
            pack_into('<I', p, 4, len(p))
            nodes.append(bytes(p))

        def text(value, x, y, width, size):
            pane = ca._text(label, 'T_Vp' + str(len(nodes)), value, x, y, width, size)
            pack_into('<H', pane, 88, textmat)
            pack_into('<f', pane, 80, size * 1.6)
            nodes.append(bytes(pane))

        def pane_id(p, group):
            p[12:36] = ('V' + group + str(len(nodes))).encode().ljust(24, b'\0')
            p[8] |= 3

        def window(idx, w, h, y=0, colors=None, opacity=None, source=win, mapping=frame_mats, scale=1):
            p = bytearray(source[idx])
            assert p[:4] == b'wnd1' and p[100] in (2, 4)
            pane_id(p, 'Frm')
            pack_into('<2f', p, 68, scale, scale)
            pack_into('<f', p, 48, y)
            pack_into('<2f', p, 76, w, h)
            content, frames = unpack_from('<II', p, 104)
            if colors:
                p[content : content + 16] = bytes.fromhex(colors[0]) * 2 + bytes.fromhex(colors[1]) * 2
            if opacity is not None:
                p[10] = opacity
            for offset in [content + 16, *unpack_from('<%dI' % p[100], p, frames)]:
                pack_into('<H', p, offset, mapping[unpack_from('<H', p, offset)[0]])
            nodes.append(bytes(p))

        def native_pic(source, idx, remap, x=0, y=0, scale=1, opacity=None):
            p = bytearray(source[idx])
            assert p[:4] == b'pic1'
            pane_id(p, 'Pic')
            pack_into('<2f', p, 44, x, y)
            sx, sy = unpack_from('<2f', p, 68)
            pack_into('<2f', p, 68, sx * scale, sy * scale)
            pack_into('<H', p, 100, remap[unpack_from('<H', p, 100)[0]])
            if opacity is not None:
                p[10] = opacity
            nodes.append(bytes(p))

        def frame(i, color):
            group('N_VPop' + str(i))
            window(11, width, height, -7, ('000000ff', '000000ff'), 120)
            window(11, width, height)
            window(12, width, height)
            window(22, width, height, colors=(color[:6] + '00', color), opacity=40)
            for idx in (51, 53, 54):
                window(idx, 558, 224 if small else 244, cy)
            window(79, width, height)
            window(80, width - 4, height - 4)
            for j, x in enumerate([-135, 135, 0]):
                group(f'N_VCur{i}{j}', x, cy)
                # Keep the slot's glow and highlights, excluding its vertical arrows and straight edges.
                for sx in [-1, 1]:
                    for sy in [-1, 1]:
                        for idx in (11, 12, 13 if sy > 0 else 14, 17):
                            native_pic(
                                cursor,
                                idx,
                                cursor_mats,
                                107 * sx,
                                (82 if small else 91) * sy - (3 if idx == 11 else 0),
                                0.84,
                                135 if idx == 17 else None,
                            )
                            p = bytearray(nodes[-1])
                            pack_into('<2f', p, 76, 48, 48)
                            if i and idx in (12, 17):
                                p[84:100] = bytes.fromhex(color) * 4
                            u = 0 if sx < 0 else 1 - 48 / 256
                            v = 0.10 if sy > 0 else 0.70
                            if idx in (13, 14):
                                v = 2 * v - (1 if sy < 0 else 0)
                            right = u + 48 / 256
                            bottom = v + (0.4 if idx in (13, 14) else 0.2)
                            pack_into('<8f', p, 104, u, v, right, v, u, bottom, right, bottom)
                            nodes[-1] = bytes(p)
                nodes.append(ca.END)
            nodes.append(ca.END)

        def draw_page(kind, key, page, total, pair):
            icon = start + donor_ids[symbols[kind]]
            emblem = (76, 46) if small else (98, 60)
            top = 130 if small else 155
            box(0, top - 4, *emblem, '00000090', mat=icon)
            box(0, top, *emblem, 'ffed58ff', 'ffb400ff', mat=icon)
            if total > 1:
                for j, x in enumerate([-313, 313] if small else [-306, 306]):
                    native_pic(arrow, [12, 25][j], arrow_mats, x, cy, 0.74)
                text(f'{page + 1} / {total}', 217 if small else 0, top if small else -171, 152, 30)
            for x, row in zip([0] if len(pair) == 1 else [-135, 135], pair):
                uid = row and row['uid']
                box(x, cy + 27, 200, 128, mat=start + tiles.get(uid, tiles[key]))
                if uid and uid not in tiles:
                    box(x + 74, cy + 67, 42, 42, mat=start)
                title = row['label'] if row else 'Original'
                if len(title) > 21:
                    title = title[:18] + '...'
                text(title, x, cy - 64, 245, min(34 if multi else 29, 362 / len(title)))

        small = name == 'mn_L_KartPartsSlctS_00'
        for kind in range(3):
            group('N_VMark' + str(kind), -154 + kind * 230, 41)
            box(0, 0, 51, 51, mat=start)
            nodes.append(ca.END)
        multi = name == 'mn_L_KartPartsSlct_00'
        colors = player_colors[: 4 if multi else 2 if small else 1]
        width = 674 if multi else 710 if small else 688
        height = 316 if small else 438 if multi else 420
        cy = -21 if small else -16
        for i, color in enumerate(colors):
            for kind in range(3):
                group(f'N_VHint{i}{kind}', (kind - 1) * 230, 177 if small else (275 if multi else 308))
                for idx in (12, 13):
                    window(
                        idx,
                        330 if multi or small else 364,
                        92,
                        source=btn,
                        mapping=button_mats,
                        scale=0.65 if multi or small else 0.60,
                    )
                diameter = 36 if multi or small else 34
                box(-60, 0, diameter, diameter, color, mat=start + 1)
                text({'pt-BR': 'Variantes', 'es': 'Variantes'}.get(language, 'Variants'), 20, 1, 145, 31)
                nodes.append(ca.END)
        group('N_VSheet', 0, 28 if small else 6 if multi else 0)
        for i, color in enumerate(colors):
            frame(i, color)
        for kind, part, page, total, pair in pages(fleet):
            group(f'N_VPg{kind}_{part}_{page}')
            draw_page(kind, part_keys[kind][part], page, total, pair)
            nodes.append(ca.END)
        nodes.append(ca.END)
        end = ca._children_end(parts, ca._pane_index(parts, b'pan1', 'N_All_00'))
        panes.append(extra_panes(nodes, len(colors)))
        parts[end:end] = nodes
        return repack(menu[name + '.szs'], {li: ca._layout(layout, parts), ti: bytes(result)})

    if fleet:
        for k in ['mn_L_KartPartsSlct_01', 'mn_L_KartPartsSlctS_00', 'mn_L_KartPartsSlct_00']:
            updates[k + '.szs'] = parts_popup(k)
    if drivers:
        for side in (None, 96, 64):
            updates['mn_L_CharaIcon_00.szs'] = patch_icons(menu, 'mn_L_CharaIcon_00', 'menu', side)
            if menu_growth(menu, updates, sum(panes)) <= MENU_BUDGET:
                break
    check_menu(menu, updates, sum(panes))
    save('menu', updates)
    if drivers:
        common = get('common')
        save('common', {'cm_L_CharaIcon_00.szs': patch_icons(common, 'cm_L_CharaIcon_00', 'common')})

    for name in ('race.sarc', 'common.sarc'):
        if not (ui / name).exists():
            shutil.copyfile(settings / name, ui / name)
    return [k for k, _, _ in items if k.startswith('tc_KP_')]
