"""Periodic safety net: sample first, full only on mismatch or backstop.

upload_texture() full-hashes EVERY texture at least every 120 frames
(`periodic`), plus every dynamic/new one: PROF shows hundreds of fulls
(tens of MB hashed) per window in steady-state race. The full hash exists as
a safety net for changes the cheap sample misses (SM35's font atlas: text
drawn later stayed blank) — but paying it for hundreds of unchanged textures
costs ~0.5-1 ms/frame of pure hashing.

Sample-first: when only the periodic net would force a full (not dynamic,
new, restyle or watch-hit), compare the cheap sample first. On a match, skip
the full and defer the next periodic by 120 frames; an absolute backstop
forces a full when the last one is 600 frames old, so sample-blind drift can't
persist past ~10-12 s (vs ~2 s before). (A sample match must not move the
backstop: an earlier version reset it on every skip, and a texture whose
sampled bytes stayed put was never fully hashed again.) A mismatch, restyle,
dynamic flag, new texture or failed watch all still take the exact old full
path. New TexBackend field full_sample_frame tracks the backstop: every full
hash sets it, the first upload included.
"""

VK_ANCHOR = "    uint64_t data_hash, sample_hash, checked_frame, full_frame;"

VK_NEW = """    uint64_t data_hash, sample_hash, checked_frame, full_frame;
    uint64_t full_sample_frame;  // MK8 (toolchain/tex_dynamic.py): frame of the last full hash (600-frame absolute backstop)
    uint32_t stable_checks;  // MK8 (toolchain/tex_dynamic.py): consecutive clean checks (check backoff when high)"""

PERIODIC_OLD = """    bool periodic = frame - b->full_frame >= 120 && (full_hash_budget >= total || full_hash_budget == 4 << 20);
    if (!full && periodic) { full = true; full_hash_budget -= total < full_hash_budget ? total : full_hash_budget; }
    if (!b->tp) b->tp = texpatch_identify(t) + 1;  // (button prompts / Hero Mode icon: re-uploaded when their look changes)
    bool restyle = b->tp > 0 && b->uploaded && b->tp_gen != texpatch_generation();"""
PERIODIC_NEW = """    bool periodic = frame - b->full_frame >= 120 && (full_hash_budget >= total || full_hash_budget == 4 << 20);
    if (!b->tp) b->tp = texpatch_identify(t) + 1;  // (button prompts / Hero Mode icon: re-uploaded when their look changes)
    bool restyle = b->tp > 0 && b->uploaded && b->tp_gen != texpatch_generation();
    if (!full && periodic && !restyle) {
        // MK8 (toolchain/tex_dynamic.py): sample first; the full hash runs only on a
        // sample mismatch or the absolute backstop (sample-blind drift can't persist).
        uint64_t sh = fnv_sample(mem, total);
        if (sh != b->sample_hash || frame - b->full_sample_frame >= 600) {
            full = true;
            full_hash_budget -= total < full_hash_budget ? total : full_hash_budget;
        } else {
            b->full_frame = frame;  // (the next periodic pass in 120 frames; full_sample_frame keeps the last full)
            b->stable_checks++;
            prof_up_skip++;
        }
    } else if (!full && periodic) { full = true; full_hash_budget -= total < full_hash_budget ? total : full_hash_budget; }"""

CAUSE_DECL = "uint64_t prof_tex_checks, prof_tex_samples, prof_tex_full, prof_tex_full_bytes, prof_tex_dyn, prof_tex_watch_skips;"

CAUSE_DECL_NEW = """uint64_t prof_tex_checks, prof_tex_samples, prof_tex_full, prof_tex_full_bytes, prof_tex_dyn, prof_tex_watch_skips;
uint64_t prof_up_new, prof_up_per, prof_up_re;  // MK8 (toolchain/tex_dynamic.py): full-hash cause (new / periodic / restyle)
uint64_t prof_up_skip;  // MK8 (toolchain/tex_dynamic.py): periodic sample-skips
uint64_t prof_up_b_plain, prof_up_b_astc, prof_up_b_soft;  // MK8 (toolchain/tex_dynamic.py): uploaded bytes by path"""

CAUSE_COUNT = (
    "    prof_tex_full++; prof_tex_full_bytes += total; if (b->dynamic) prof_tex_dyn++;"
)

CAUSE_COUNT_NEW = """    prof_tex_full++; prof_tex_full_bytes += total; if (b->dynamic) prof_tex_dyn++;
    b->full_sample_frame = frame;  // MK8 (toolchain/tex_dynamic.py): any full resets the absolute backstop
    if (!b->uploaded) prof_up_new++; else if (restyle) prof_up_re++; else if (!b->dynamic) prof_up_per++;  // MK8 (toolchain/tex_dynamic.py)"""

EXEC_DECL = "static uint64_t prof_exec, prof_draw, prof_sets, prof_vtx, prof_submit, prof_pre, prof_key, prof_dyn, prof_tex, prof_up, prof_gpu;"

EXEC_DECL_NEW = """static uint64_t prof_exec, prof_draw, prof_sets, prof_vtx, prof_submit, prof_pre, prof_key, prof_dyn, prof_tex, prof_up, prof_gpu;
extern uint64_t prof_up_new, prof_up_per, prof_up_re, prof_up_skip;  // MK8 (toolchain/tex_dynamic.py): upload-hash cause
extern uint64_t prof_up_b_plain, prof_up_b_astc, prof_up_b_soft;  // MK8 (toolchain/tex_dynamic.py): uploaded bytes by path"""

EXEC_PRINT_FMT = "tex %.0f (upload %.0f) vtx %.0f) submit"

EXEC_PRINT_FMT_NEW = "tex %.0f (upload %.0f new %llu per %llu re %llu skip %llu upB %.0f/%.0f/%.0f) vtx %.0f) submit"

EXEC_PRINT_ARGS = "prof_tex / 1e6, prof_up / 1e6, prof_vtx"

EXEC_PRINT_ARGS_NEW = "prof_tex / 1e6, prof_up / 1e6, (unsigned long long)prof_up_new, (unsigned long long)prof_up_per, (unsigned long long)prof_up_re, (unsigned long long)prof_up_skip, prof_up_b_plain / 1048576.0, prof_up_b_astc / 1048576.0, prof_up_b_soft / 1048576.0, prof_vtx"

EXEC_RESET = "prof_tex = prof_up = prof_gpu = 0;"

EXEC_RESET_NEW = "prof_tex = prof_up = prof_gpu = 0; prof_up_new = prof_up_per = prof_up_re = prof_up_skip = prof_up_b_plain = prof_up_b_astc = prof_up_b_soft = 0;  // MK8 (toolchain/tex_dynamic.py)"

SPAN_BC = "VkSpan s = vk_transient((uint64_t)l.w * l.h * l.d * ts, 16);"

SPAN_BC_NEW = """VkSpan s = vk_transient((uint64_t)l.w * l.h * l.d * ts, 16);
            prof_up_b_soft += (uint64_t)l.w * l.h * l.d * ts;  // MK8 (toolchain/tex_dynamic.py)"""

SPAN_ASTC = "VkSpan s = vk_transient((uint64_t)l.w * l.h * 4, 16);"

SPAN_ASTC_NEW = """VkSpan s = vk_transient((uint64_t)l.w * l.h * 4, 16);
            prof_up_b_astc += (uint64_t)l.w * l.h * 4;  // MK8 (toolchain/tex_dynamic.py)"""

SPAN_PLAIN = "VkSpan s = vk_transient((uint64_t)out_row * l.hb * l.d, 16);"

SPAN_PLAIN_NEW = """VkSpan s = vk_transient((uint64_t)out_row * l.hb * l.d, 16);
            prof_up_b_plain += (uint64_t)out_row * l.hb * l.d;  // MK8 (toolchain/tex_dynamic.py)"""

STAGGER_OLD = (
    "    if (b->uploaded && !b->dynamic && ((frame + ((uintptr_t)b >> 6)) & 7)) return;"
)

STAGGER_NEW = """    if (b->uploaded && !b->dynamic) {
        uint64_t cadence = b->stable_checks > 8 ? 63 : 7;  // MK8 (toolchain/tex_dynamic.py): stable textures checked every 64th frame
        if ((frame + ((uintptr_t)b >> 6)) & cadence) return;
    }"""

WATCH_SKIP_OLD = "                if (!periodic) { prof_tex_watch_skips++; return; }"

WATCH_SKIP_NEW = "                if (!periodic) { prof_tex_watch_skips++; b->stable_checks++; return; }  // MK8 (toolchain/tex_dynamic.py)"

PLAIN_MATCH_OLD = "        if (sh == b->sample_hash) return;"

PLAIN_MATCH_NEW = "        if (sh == b->sample_hash) { b->stable_checks++; return; }  // MK8 (toolchain/tex_dynamic.py)"

FULL_RESET_OLD = """    b->data_hash = h;
    b->uploaded = true;
    if (b->format != mf.vf && !b->astc_bw && !b->bc_soft) return;  // unsupported format: nothing sensible to copy"""

FULL_RESET_NEW = """    b->data_hash = h;
    b->uploaded = true;
    b->stable_checks = 0;  // MK8 (toolchain/tex_dynamic.py): re-prove stability after any full
    if (b->format != mf.vf && !b->astc_bw && !b->bc_soft) return;  // unsupported format: nothing sensible to copy"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Texture periodic boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    base = Path(runtime)
    header = base / "nvn/vulkan/vk.h"
    text = header.read_text(encoding="utf-8")
    if "toolchain/tex_dynamic.py" not in text:
        header.write_text(
            replace(text, VK_ANCHOR, VK_NEW, "vk.h field"), encoding="utf-8"
        )
    path = base / "nvn/vulkan/textures.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/tex_dynamic.py" not in text:
        norm = text.replace("\r\n", "\n")
        norm = replace(norm, PERIODIC_OLD, PERIODIC_NEW, "periodic sample-first")
        norm = replace(norm, CAUSE_DECL, CAUSE_DECL_NEW, "cause decl")
        norm = replace(norm, CAUSE_COUNT, CAUSE_COUNT_NEW, "cause count")
        norm = replace(norm, SPAN_BC, SPAN_BC_NEW, "span bc")
        norm = replace(norm, SPAN_ASTC, SPAN_ASTC_NEW, "span astc")
        norm = replace(norm, SPAN_PLAIN, SPAN_PLAIN_NEW, "span plain")
        norm = replace(norm, STAGGER_OLD, STAGGER_NEW, "stagger backoff")
        norm = replace(norm, WATCH_SKIP_OLD, WATCH_SKIP_NEW, "watch skip count")
        norm = replace(norm, PLAIN_MATCH_OLD, PLAIN_MATCH_NEW, "plain match count")
        norm = replace(norm, FULL_RESET_OLD, FULL_RESET_NEW, "full reset")
        path.write_text(norm, encoding="utf-8")
    exec_path = base / "nvn/vulkan/exec.c"
    text = exec_path.read_text(encoding="utf-8")
    if "prof_up_new" not in text:
        norm = text.replace("\r\n", "\n")
        norm = replace(norm, EXEC_DECL, EXEC_DECL_NEW, "cause extern")
        norm = replace(norm, EXEC_PRINT_FMT, EXEC_PRINT_FMT_NEW, "cause print fmt")
        norm = replace(norm, EXEC_PRINT_ARGS, EXEC_PRINT_ARGS_NEW, "cause print args")
        norm = replace(norm, EXEC_RESET, EXEC_RESET_NEW, "cause reset")
        exec_path.write_text(norm, encoding="utf-8")
