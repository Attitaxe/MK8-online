"""Hand recorded draws to the GPU at a pass start once enough are pending, so the GPU starts before the list ends.

A race frame on MK8 reaches the GPU in two large submissions of ~440 draws each: the translation records a whole
command list before anything of it is submitted, so the GPU waits for the list's last draw before it starts on the
first. Where the GPU is the limit that wait is lost time. On an Intel UHD 620 laptop at native 1080p
(2026-12-14, Stadium frames 3000-9000, two runs each) a submission at a pass start once 100 draws were pending
gave 32.4 and 32.8 fps against 30.2 and 31.1, p10 27.4 / 28.2 against 27.1 / 26.9, with identical images. Over a
whole 1080p cup it did not hold up: Stadium 32.9 against 30.5 fps, Water Park 33.9 against 36.3, Sweet Sweet Canyon
33.2 against 34.6 (one run each, 33.3 against 33.9 weighted). At a 0.4 render scale, where that laptop is bound by
its shared power budget, it neither helped nor hurt (54.4 against 54.3 fps over three runs each). So it is opt-in,
for machines whose GPU does not share its power with the CPU.

MK8_SUBMIT_DRAWS=<n> turns it on at that threshold (100 was measured); unset or 0 leaves it off. Submitting there
is the path the multi-target split (LARECOMP_VK_MRT_SPLIT) and LARECOMP_VK_DEVLOST_TRACE=2 already take mid-list:
the open pass has ended, and the next pass begins in the new command buffer behind its usual full barrier.
"""
from pathlib import Path

COUNTERS_OLD = 'static uint64_t cum_exec, cum_wait, cum_draws, cum_submits;'
COUNTERS_NEW = ('static uint64_t cum_exec, cum_wait, cum_draws, cum_submits;\n'
                'static uint64_t mk8_es_draws;  // MK8 (toolchain/early_submit.py): cum_draws at the last submission')

SUBMITTED_OLD = '    cum_submits++;\n    ring_retire();\n'
SUBMITTED_NEW = '    cum_submits++;\n    mk8_es_draws = cum_draws;  // MK8 (toolchain/early_submit.py)\n    ring_retire();\n'

PASS_OLD = '    if (dl_on == 2) renderer_flush();  // (LARECOMP_VK_DEVLOST_TRACE=2: each pass its own submission)\n'
PASS_NEW = PASS_OLD + '''    {   // MK8 (toolchain/early_submit.py): the GPU starts on the draws recorded so far
        static int every = -1;
        if (every < 0) {
            const char *e = getenv("MK8_SUBMIT_DRAWS");
            every = e ? atoi(e) : 0;
            if (every < 0) every = 0;
            if (every) LOG("[mk8] submission every %d recorded draws\\n", every);
        }
        if (every && cum_draws - mk8_es_draws >= (uint64_t)every) renderer_submit();
    }
'''


def prepare(runtime: Path):
    ex = runtime/'nvn/vulkan/exec.c'
    text = ex.read_text(encoding='utf-8')
    if 'toolchain/early_submit.py' in text:
        return
    for old, what in ((COUNTERS_OLD, 'draw counters'), (SUBMITTED_OLD, 'submission end'), (PASS_OLD, 'pass start')):
        if text.count(old) != 1:
            raise ValueError('early submit boundary changed: ' + what)
    text = text.replace(COUNTERS_OLD, COUNTERS_NEW, 1).replace(SUBMITTED_OLD, SUBMITTED_NEW, 1).replace(PASS_OLD, PASS_NEW, 1)
    ex.write_text(text, encoding='utf-8')
