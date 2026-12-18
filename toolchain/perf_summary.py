"""Frame time summary in game.log for performance reports (runtime only; runtime/mk8/graphics/perf_summary.c).

Performance reports rarely carry numbers: the periodic "[vk] t=..." lines give a 2 s average and the worst frame,
and finding which course stutters, how often and why needed LARECOMP_VK_PROF. The summary needs no variable:
- device.c hands each presented frame's time to mk8_perf_frame, which writes one "[mk8:perf] course <folder>" line
  when the next course starts (so it survives a later crash) and a "session" line at exit (quick_exit_handler ends
  the process without the other atexit handlers);
- exec.c counts every pipeline and program compile in mk8_perf_compiles, so a long frame can be put down to a
  shader compile; the first seconds of a course are counted apart (loading).
"""

from pathlib import Path

FRAME = '    if (prev_present > 0 && now - prev_present > max_gap) max_gap = now - prev_present;\n'
# (weak references: a test that compiles device.c without perf_summary.c still links)
FRAME_NEW = FRAME + ('    {  // MK8 (toolchain/perf_summary.py): the session and course frame time summary\n'
                     '        extern void mk8_perf_frame(double gap_s, const char *level) __attribute__((weak));\n'
                     '        extern const char *game_level_name(void);\n'
                     '        incident_tick(total_frames, (uint64_t)(now * 1000.0 + 0.5), prev_present > 0 ? (now - prev_present) * 1000 : 0, game_level_name());\n'
                     '        if (mk8_perf_frame) mk8_perf_frame(prev_present > 0 ? now - prev_present : 0, game_level_name());\n'
                     '    }\n')
EXIT = 'static void quick_exit_handler(void) {\n'
EXIT_NEW = EXIT + ('    { extern void mk8_perf_report(void) __attribute__((weak)); if (mk8_perf_report) mk8_perf_report(); }  '
                   '// MK8 (toolchain/perf_summary.py): before the process ends\n')
COUNTER = 'static _Atomic int stat_compiles;\n'
COUNTER_NEW = COUNTER + 'extern _Atomic uint64_t mk8_perf_compiles;  // MK8 (toolchain/perf_summary.py)\n'
COMPILE = 'atomic_fetch_add(&stat_compiles, 1);'
COMPILE_NEW = COMPILE + ' atomic_fetch_add(&mk8_perf_compiles, 1);'


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(f'Performance summary boundary changed: {old[:80]}')
    return text.replace(old, new)


def prepare(runtime):
    device = runtime/'nvn/vulkan/device.c'
    text = device.read_text(encoding='utf-8')
    header = Path(__file__).resolve().parents[1]/'runtime/mk8/graphics/incident.h'
    (device.parent/'mk8_incident.h').write_bytes(header.read_bytes())
    counter = 'static uint64_t frames, total_frames, g_frame_counter;'
    text = replace(text, counter, '#include "mk8_incident.h"\n' + counter)
    shot = '            g_window_shot_request[0] = 0;\n        }'
    text = replace(text, shot, shot + """
        if (incident_mark(total_frames + 1, !shot && !req, shot_path, sizeof shot_path,
                          g_vk.sc_extent.width, g_vk.sc_extent.height)) req = true;""")
    text = replace(text, FRAME, FRAME_NEW)
    device.write_text(replace(text, EXIT, EXIT_NEW), encoding='utf-8')
    execute = runtime/'nvn/vulkan/exec.c'
    text = execute.read_text(encoding='utf-8')
    text = replace(text, COUNTER, COUNTER_NEW)
    execute.write_text(replace(text, COMPILE, COMPILE_NEW, count=3), encoding='utf-8')
