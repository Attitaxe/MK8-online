"""Keep GPU idle out of the per-pass rows of LARECOMP_GPUPROF_AT (diagnostic only; no effect unless it is set).

Each [gpuprof] row is the time from its mark to the next one. Marks were written at each pass, dispatch and copy
and at each submission's start, but not at its end, so the last row of a submission ran until the next submission
began on the GPU and counted the GPU waiting for the CPU as that pass's work. On an Intel UHD 620 laptop one
full-screen draw showed 5.5 ms (40% of the frame) while the GPU was busy ~9 of the 13.7 ms from first to last mark.

A mark closes every submission and the summary splits busy from idle time. Report any marks omitted from
a crowded frame. The pass-end histogram in LARECOMP_VK_PROF must cover the final, expanded exec.c.
"""
from pathlib import Path

END_OLD = '    if (s->ts) vkCmdWriteTimestamp2(s->main, VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT, prof_qp, (uint32_t)cur_sub * 2 + 1);\n'
END_NEW = ('    gp_mark(s->main, "(idle: submission end until the next one starts)");  // MK8 (toolchain/gpuprof_idle.py)\n'
           + END_OLD)

REPORT_OLD = '''        LOG("[gpuprof] %d marks, %.2f ms first to last (rows: the work after each mark, until the next)\\n", gp_n, total);
'''
REPORT_NEW = '''        double idle = 0;  // MK8 (toolchain/gpuprof_idle.py): rows from a submission's end to the next one's start
        for (int i = 0; i + 1 < gp_n; i++)
            if (!strncmp(gp_label[i], "(idle:", 6)) idle += (t[i + 1] - t[i]) * per;
        LOG("[gpuprof] %d marks, %.2f ms first to last: %.2f ms busy, %.2f ms idle between submissions "
            "(rows: the work after each mark, until the next)%s\\n", gp_n, total, total - idle, idle,
            gp_dropped ? " [incomplete]" : "");
        if (gp_dropped) LOG("[gpuprof] %u marks dropped at the 511-mark limit\\n", gp_dropped);
'''

PASS_COUNT = '''    if (prof) prof_end_line[(unsigned)line < MK8_PASS_LINES ? (unsigned)line : MK8_PASS_LINES]++;'''
PASS_OVERFLOW = '''        if (prof_end_line[MK8_PASS_LINES]) {
            n = strlen(stats_text);
            snprintf(stats_text + n, sizeof stats_text - n, " overflow:%u", prof_end_line[MK8_PASS_LINES]);
        }
'''
MARK_LIMIT = '''    if (!g_gpuprof_frame) return;
    if (gp_n >= 511) { ++gp_dropped; return; }'''


def prepare(runtime: Path):
    ex = runtime/'nvn/vulkan/exec.c'
    text = ex.read_text(encoding='utf-8')
    if 'toolchain/gpuprof_idle.py' in text:
        return
    reset = '        memset(prof_end_line, 0, sizeof prof_end_line);'
    for old, new in (
        (END_OLD, END_NEW), (REPORT_OLD, REPORT_NEW),
        ('static int gp_n;', 'static int gp_n;\nstatic unsigned gp_dropped;'),
        ('    if (!g_gpuprof_frame || gp_n >= 511) return;', MARK_LIMIT),
        ('if (g_gpuprof_frame && gp_n) {', 'if (g_gpuprof_frame && gp_n && !gp_dropped) {'),
        ('    gp_n = 0;', '    gp_n = 0;\n    gp_dropped = 0;'),
        ('    if (prof && line < 4096) prof_end_line[line]++;', PASS_COUNT),
        ('for (int l = 0; l < 4096; l++)', 'for (int l = 0; l < MK8_PASS_LINES; l++)'),
        (reset, PASS_OVERFLOW + reset),
    ):
        if text.count(old) != 1:
            raise ValueError('GPU profiling boundary changed: ' + old[:64])
        text = text.replace(old, new)
    table = 'static uint32_t prof_end_line[4096];'
    if text.count(table) != 1:
        raise ValueError('Pass-end histogram changed')
    # __LINE__ starts at 1. Include the declaration inserted here and reserve the last bucket for overflow.
    lines = len(text.splitlines()) + 2
    text = text.replace(table, f'enum {{ MK8_PASS_LINES = {lines} }};\nstatic uint32_t prof_end_line[MK8_PASS_LINES + 1];')
    ex.write_text(text, encoding='utf-8')
