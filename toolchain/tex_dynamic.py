"""Skip the redundant sample after an unchanged full texture hash.

A sample cannot prove a texture is unchanged. Keep the original stagger, page
watch and periodic full checks, including when the OS cannot track writes.
"""

SAMPLE_OLD = """    b->sample_hash = fnv_sample(mem, total);
    if (b->uploaded && h == b->data_hash && !restyle) return;"""

SAMPLE_NEW = """    if (b->uploaded && h == b->data_hash && !restyle) {
        prof_up_skip++;  // MK8 (toolchain/tex_dynamic.py): full hash confirmed the previous sample
        return;
    }
    b->sample_hash = fnv_sample(mem, total);"""

CAUSE_DECL = "uint64_t prof_tex_checks, prof_tex_samples, prof_tex_full, prof_tex_full_bytes, prof_tex_dyn, prof_tex_watch_skips;"

CAUSE_DECL_NEW = """uint64_t prof_tex_checks, prof_tex_samples, prof_tex_full, prof_tex_full_bytes, prof_tex_dyn, prof_tex_watch_skips;
uint64_t prof_up_new, prof_up_per, prof_up_re;  // MK8 (toolchain/tex_dynamic.py): full-hash cause (new / periodic / restyle)
uint64_t prof_up_skip;  // MK8 (toolchain/tex_dynamic.py): unchanged full hashes
uint64_t prof_up_b_plain, prof_up_b_astc, prof_up_b_soft;  // MK8 (toolchain/tex_dynamic.py): uploaded bytes by path"""

CAUSE_COUNT = (
    "    prof_tex_full++; prof_tex_full_bytes += total; if (b->dynamic) prof_tex_dyn++;"
)

CAUSE_COUNT_NEW = """    prof_tex_full++; prof_tex_full_bytes += total; if (b->dynamic) prof_tex_dyn++;
    if (!b->uploaded) prof_up_new++; else if (restyle) prof_up_re++; else if (periodic && !b->dynamic) prof_up_per++;  // MK8 (toolchain/tex_dynamic.py)"""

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

def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Texture periodic boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    base = Path(runtime)
    path = base / "nvn/vulkan/textures.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/tex_dynamic.py" not in text:
        norm = text.replace("\r\n", "\n")
        norm = replace(norm, SAMPLE_OLD, SAMPLE_NEW, "reuse sample")
        norm = replace(norm, CAUSE_DECL, CAUSE_DECL_NEW, "cause decl")
        norm = replace(norm, CAUSE_COUNT, CAUSE_COUNT_NEW, "cause count")
        norm = replace(norm, SPAN_BC, SPAN_BC_NEW, "span bc")
        norm = replace(norm, SPAN_ASTC, SPAN_ASTC_NEW, "span astc")
        norm = replace(norm, SPAN_PLAIN, SPAN_PLAIN_NEW, "span plain")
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
