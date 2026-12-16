"""Keep GPU idle out of the per-pass rows of LARECOMP_GPUPROF_AT (diagnostic only; no effect unless it is set).

Each [gpuprof] row is the time from its mark to the next one. Marks were written at each pass, dispatch and copy
and at each submission's start, but not at its end, so the last row of a submission ran until the next submission
began on the GPU and counted the GPU waiting for the CPU as that pass's work. On an Intel UHD 620 laptop one
full-screen draw showed 5.5 ms (40% of the frame) while the GPU was busy ~9 of the 13.7 ms from first to last mark.

A mark now closes every submission, its row is labelled as idle, and the summary splits busy from idle time.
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
            "(rows: the work after each mark, until the next)\\n", gp_n, total, total - idle, idle);
'''


def prepare(runtime: Path):
    ex = runtime/'nvn/vulkan/exec.c'
    text = ex.read_text(encoding='utf-8')
    if 'toolchain/gpuprof_idle.py' in text:
        return
    for old, what in ((END_OLD, 'submission end'), (REPORT_OLD, 'report header')):
        if text.count(old) != 1:
            raise ValueError('gpuprof idle boundary changed: ' + what)
    text = text.replace(END_OLD, END_NEW, 1).replace(REPORT_OLD, REPORT_NEW, 1)
    ex.write_text(text, encoding='utf-8')
