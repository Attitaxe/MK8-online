"""Split the draw prologue (pre) into cw / program / fshash / rest (diagnostic only).

PROF baseline: pre ~104ms/window with no single obvious owner after pipe_memo
(-29% key) and pending_box (no move). This patch adds zero-cost-when-off
timestamps (only when LARECOMP_VK_PROF=1) at three points of draw_ and reports
the split inside the existing stats line. No behavior change: counters only.
Must run after compute_flush (anchors on its mk8_cw_before_draw call site).
"""

DECL_OLD = "static uint64_t prof_exec, prof_draw, prof_sets, prof_vtx, prof_submit, prof_pre, prof_key, prof_dyn, prof_tex, prof_up, prof_gpu;"

DECL_NEW = "static uint64_t prof_exec, prof_draw, prof_sets, prof_vtx, prof_submit, prof_pre, prof_key, prof_dyn, prof_tex, prof_up, prof_gpu;\nstatic uint64_t prof_pre_cw, prof_pre_prog, prof_pre_fsh;  // MK8 (toolchain/predraw_profile.py)\nstatic uint64_t prof_pre_misc, prof_pre_snap;  // MK8 (toolchain/predraw_profile.py): rest split"

CW_OLD = "    mk8_cw_before_draw(r, indexed);"

CW_NEW = """    mk8_cw_before_draw(r, indexed);
    uint64_t prof_tcw_ = prof ? SDL_GetTicksNS() : 0;  // MK8 (toolchain/predraw_profile.py)
    if (prof) prof_pre_cw += prof_tcw_ - prof_tp_;"""

PROG_OLD = "    {   // fragment-shader hash: interior backdrop detection (widescreen), skip lists, item twinkle (renderer.m)"

PROG_NEW = """    uint64_t prof_tpg_ = prof ? SDL_GetTicksNS() : 0;  // MK8 (toolchain/predraw_profile.py)
    if (prof) prof_pre_prog += prof_tpg_ - prof_tcw_;
    {   // fragment-shader hash: interior backdrop detection (widescreen), skip lists, item twinkle (renderer.m)"""

FSH_OLD = "    if (g_debug_frame) debug_draw(pr, r, indexed);"

FSH_NEW = """    uint64_t prof_tfs_ = prof ? SDL_GetTicksNS() : 0;  // MK8 (toolchain/predraw_profile.py)
    if (prof) prof_pre_fsh += prof_tfs_ - prof_tpg_;
    if (g_debug_frame) debug_draw(pr, r, indexed);"""

PRINT_OLD = '" | gpu %.0f cpu exec %.0f draw %.0f (pre %.0f key %.0f dyn %.0f sets %.0f tex %.0f (upload %.0f) vtx %.0f) submit %.0f ms",\n                 prof_gpu / 1e6, prof_exec / 1e6, prof_draw / 1e6, prof_pre / 1e6,'

PRINT_NEW = '" | gpu %.0f cpu exec %.0f draw %.0f (pre %.0f [cw %.0f prog %.0f fsh %.0f misc %.0f snap %.0f] key %.0f dyn %.0f sets %.0f tex %.0f (upload %.0f) vtx %.0f) submit %.0f ms",\n                 prof_gpu / 1e6, prof_exec / 1e6, prof_draw / 1e6, prof_pre / 1e6, prof_pre_cw / 1e6, prof_pre_prog / 1e6, prof_pre_fsh / 1e6, prof_pre_misc / 1e6, prof_pre_snap / 1e6,'

RESET_OLD = "        prof_exec = prof_draw = prof_sets = prof_vtx = prof_submit = prof_pre = prof_key = prof_dyn = prof_tex = prof_up = prof_gpu = 0;"

RESET_NEW = "        prof_exec = prof_draw = prof_sets = prof_vtx = prof_submit = prof_pre = prof_pre_cw = prof_pre_prog = prof_pre_fsh = prof_pre_misc = prof_pre_snap = prof_key = prof_dyn = prof_tex = prof_up = prof_gpu = 0;"

MISC_OLD = "    resolve_feedback(pr);"

MISC_NEW = """    resolve_feedback(pr);
    uint64_t prof_tmi_ = prof ? SDL_GetTicksNS() : 0;  // MK8 (toolchain/predraw_profile.py)
    if (prof) prof_pre_misc += prof_tmi_ - prof_tfs_;"""

SNAP_OLD = "    lavapipe_mrt_split(pr);"

SNAP_NEW = """    uint64_t prof_tsn_ = prof ? SDL_GetTicksNS() : 0;  // MK8 (toolchain/predraw_profile.py)
    if (prof) prof_pre_snap += prof_tsn_ - prof_tmi_;
    lavapipe_mrt_split(pr);"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Predraw profile boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    path = Path(runtime) / "nvn/vulkan/exec.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/predraw_profile.py" in text:
        return
    norm = text.replace("\r\n", "\n")
    norm = replace(norm, DECL_OLD, DECL_NEW, "decl")
    norm = replace(norm, CW_OLD, CW_NEW, "cw split")
    norm = replace(norm, PROG_OLD, PROG_NEW, "prog split")
    norm = replace(norm, FSH_OLD, FSH_NEW, "fsh split")
    norm = replace(norm, PRINT_OLD, PRINT_NEW, "print")
    norm = replace(norm, RESET_OLD, RESET_NEW, "reset")
    norm = replace(norm, MISC_OLD, MISC_NEW, "misc split")
    norm = replace(norm, SNAP_OLD, SNAP_NEW, "snap split")
    path.write_text(norm, encoding="utf-8")
