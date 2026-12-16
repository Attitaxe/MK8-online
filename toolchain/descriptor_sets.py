"""Share immutable zero uniform data and collect late bindings in one reflection scan."""


ZERO_UNIFORM = '''
static uint64_t mk8_zero_uniform_seq, mk8_zero_uniform_size;
static VkSpan mk8_zero_uniform_span;

static VkSpan mk8_zero_uniform(uint64_t size) {
    static const uint8_t zeros[0x10000];
    uint64_t seq = vk_pending_seq();
    if (prof) mk8_zero_uniform_calls++;
    if (mk8_zero_uniform_seq == seq && mk8_zero_uniform_size >= size) {
        if (prof) mk8_zero_uniform_hits++;
        return mk8_zero_uniform_span;
    }
    // The transient allocation belongs to the open submission and is immutable.
    mk8_zero_uniform_span = vk_transient_copy(zeros, size, 256);
    mk8_zero_uniform_seq = seq;
    mk8_zero_uniform_size = size;
    return mk8_zero_uniform_span;
}

'''


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Descriptor setup boundary changed: {old.strip()[:85]}')
    return text.replace(old, new)


def patch(text):
    text = replace(text, 'static char stats_text[2048];', '''static char stats_text[2048];
static uint64_t mk8_zero_uniform_calls, mk8_zero_uniform_hits;''')
    text = replace(text, '    stat_draws = stat_skipped = stat_passes = stat_dispatches = stat_flushes = stat_wait_ns = 0;',
                   '''    if (prof) {
        size_t n = strlen(stats_text);
        snprintf(stats_text + n, sizeof stats_text - n, " | zero uniforms reused %llu/%llu",
                 (unsigned long long)mk8_zero_uniform_hits, (unsigned long long)mk8_zero_uniform_calls);
    }
    mk8_zero_uniform_calls = mk8_zero_uniform_hits = 0;
    stat_draws = stat_skipped = stat_passes = stat_dispatches = stat_flushes = stat_wait_ns = 0;''')
    marker = '// Constant buffer k of a stage (renderer.m bind_cbufs), copied into transient memory.'
    text = replace(text, marker, ZERO_UNIFORM + marker)
    text = replace(text, '''    static const uint8_t zeros[0x10000];
    if (k == 0) {
        uint32_t drv[0x800 / 4] = {0};''', '''    if (k == 0) {
        uint32_t drv[0x800 / 4] = {0};
        uint64_t size = si->cbuf_size[0] > sizeof drv ? sizeof drv : (si->cbuf_size[0] ? si->cbuf_size[0] : 256);''')
    text = replace(text, '''            uint32_t base = 0x110 + 0x100 * (stage == 1 ? 4 : 0);
            for (int i''', '''            uint32_t base = 0x110 + 0x100 * (stage == 1 ? 4 : 0);
            // Graphics storage-buffer records start at base; the shader's shorter prefix is all zero.
            if (size <= base) return ubo_span(mk8_zero_uniform(size), size);
            for (int i''')
    text = replace(text, '''        uint64_t size = si->cbuf_size[0] > sizeof drv ? sizeof drv : (si->cbuf_size[0] ? si->cbuf_size[0] : 256);
        if (size < 0x500 && stage == 5)''', '''        if (size < 0x500 && stage == 5)''')
    text = replace(text, '    if (!r.addr) return ubo_span(vk_transient_copy(zeros, size, 256), size);',
                   '    if (!r.addr) return ubo_span(mk8_zero_uniform(size), size);')
    text = replace(text, 'void vk_exec_reset(void) {\n', 'void vk_exec_reset(void) {\n    mk8_zero_uniform_seq = 0;\n')

    start = text.index('static VkDescriptorSet stage_set(')
    end = text.index('\n}\n', start) + len('\n}\n')
    stage = text[start:end]
    if 'scan_n2' in stage:
        # MK8 merge adaptation: descriptor_scan.py already partitions the late
        # bindings (scan2_idx), so the late[] collection would collect nothing;
        # keep the zero-uniform sharing above and skip the stage_set edits.
        return text
    stage = replace(stage, '    int n = 0;', '''    int n = 0, late_count = 0;
    const VkBindingInfo *late[MAX_BIND];''')
    stage = replace(stage, '''        } else {
            continue;  // rscale / tint: written below, once the textures (and their scales) are known
        }''', '''        } else {
            if (b->type == VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER &&
                (b->binding == 18 || b->binding == 19 || b->binding == GMAP_BUFFER_INDEX))
                late[late_count++] = b;  // These bindings depend on the resolved textures or storage buffers.
            continue;
        }''')
    stage = replace(stage, '''    for (int i = 0; i < p->nbinds; i++) {
        VkBindingInfo *b = &p->binds[i];
        if (b->set != set || b->type != VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER ||
            (b->binding != 18 && b->binding != 19 && b->binding != GMAP_BUFFER_INDEX)) continue;''', '''    for (int i = 0; i < late_count; i++) {
        const VkBindingInfo *b = late[i];''')
    return text[:start] + stage + text[end:]


def prepare(runtime):
    path = runtime / 'nvn/vulkan/exec.c'
    path.write_text(patch(path.read_text(encoding='utf-8')), encoding='utf-8')
