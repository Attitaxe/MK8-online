"""Decide dynamic resolution on the median frame time, not the mean (runtime only; nvn/output_scale.c).

Dynamic resolution lowers the render scale when a half-second window of 30 frames runs long. On Vulkan it has no GPU
time, so it decided on the window's mean frame time, and one course-load or shader-compile frame lifted the mean
over 17.4 ms: on an RX 580 with ample headroom it changed scale 8 times in 50 s of Time Trial. At a 1080p display the
factor steps between 1.0 and 0.8 of the render size, and each change reallocates the render targets, a hitch of its
own. The median ignores single long frames and still follows a GPU that is slow on every frame. Skip steps
that round to the same render targets, so only a real size change starts the cooldown.
"""

DECLARE = 'static void dyn_update(double now, double gpu_ms) {\n'
DECLARE_NEW = '''// MK8 (toolchain/dynres_median.py): the window's frame times, for their median
static double g_dyn_dts[30];
static double mk8_dyn_median(const double *dts, int n) {
    double s[30];
    if (n > 30) n = 30;
    for (int i = 0; i < n; ++i) {  // (insertion sort of at most 30 values)
        int j = i;
        for (; j > 0 && s[j - 1] > dts[i]; --j) s[j] = s[j - 1];
        s[j] = dts[i];
    }
    return n ? (n & 1 ? s[n / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : 16.7;
}
''' + DECLARE
RECORD = '    g_dyn_dt_sum += dt;\n'
RECORD_NEW = RECORD + '    if (g_dyn_n < 30) g_dyn_dts[g_dyn_n] = dt;  // MK8 (toolchain/dynres_median.py)\n'
DECIDE = '    double avg_dt = g_dyn_dt_sum / g_dyn_n, avg_gpu'
DECIDE_NEW = '    double avg_dt = mk8_dyn_median(g_dyn_dts, g_dyn_n), avg_gpu'

NEXT = '''static double mk8_dyn_next(double height, double shape, int step) {
    OutScale prev, next;
    mk8_target_scale(height * g_dyn, shape, 0, RES_DYNAMIC, &prev);
    int i = (int)round(g_dyn * 20) + step;
    for (; i >= 10 && i <= 20; i += step < 0 ? -1 : 1) {
        double factor = i / 20.0;
        mk8_target_scale(height * factor, shape, 0, RES_DYNAMIC, &next);
        if (next.sx != prev.sx || next.sy != prev.sy) return factor;
    }
    return g_dyn;
}
'''


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Dynamic resolution boundary changed: {old[:80]}')
    return text.replace(old, new)


def prepare(runtime):
    path = runtime/'nvn/output_scale.c'
    text = path.read_text(encoding='utf-8')
    # Use the renderer's exact rounding and texture cap for both axes, including wide windows.
    start = text.index('    h = fmax(h, 0.1);')
    end = text.index('    o->sx = sx; o->sy = sy; o->shape = shape;\n', start)
    end = text.index('\n', end) + 1
    targets = text[start:end]
    helper = 'static void mk8_target_scale(double h, double shape, double forced, int mode, OutScale *o) {\n' + targets + '}\n'
    for old, new in (
        (targets, '    mk8_target_scale(h, shape, forced, mode, o);\n'),
        (DECLARE, helper + NEXT + DECLARE_NEW.replace('double gpu_ms)', 'double gpu_ms, double height, double shape)')),
        ('dyn_update(now, gpu_ms);', 'dyn_update(now, gpu_ms, h, shape);'),
        ('fmax(0.5, g_dyn - (avg_dt > 22 ? 0.1 : 0.05))', 'mk8_dyn_next(height, shape, avg_dt > 22 && g_dyn >= 0.6 ? -2 : -1)'),
        ('g_dyn = fmin(1.0, g_dyn + 0.05);', 'g_dyn = mk8_dyn_next(height, shape, 1); if (g_dyn == prev) return;'),
        (RECORD, RECORD_NEW), (DECIDE, DECIDE_NEW),
    ):
        text = replace(text, old, new)
    path.write_text(text, encoding='utf-8')
