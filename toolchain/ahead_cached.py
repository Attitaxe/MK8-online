"""Route compile-ahead translations through the on-disk pack (MT-1004).

ahead.c item() translated with raw maxwell_translate, bypassing the xlate.pack
cache the draw path reads (mk8_translate_cached): ahead work never reached the
first use, which translated the same shader again. mk8_translate_cached has the
identical signature and stores misses into the pack, so routing item() through
it deduplicates ahead vs first-use. No-op while ahead stays opt-in/off; makes a
future opt-in actually share work with the frame path.
"""

DECL = (
    "// MK8 (toolchain/ahead_cached.py): ahead shares the draw path's pack\n"
    "ShaderInfo *mk8_translate_cached(const uint8_t *blob, size_t max_size, int stage, const ShaderKey *key);\n"
)

CALLS = [
    "vi = maxwell_translate(s->code[0], s->cmax[0], STAGE_VERTEX, &vk);",
    "gi = maxwell_translate(s->code[2], s->cmax[2], STAGE_GEOMETRY, &gk);",
    "fi = maxwell_translate(s->code[1], s->cmax[1], STAGE_FRAGMENT, &fk);",
]


def prepare(runtime):
    from pathlib import Path

    path = Path(runtime) / "nvn/vulkan/ahead.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/ahead_cached.py" in text:
        return
    norm = text.replace("\r\n", "\n")
    for old in CALLS:
        if norm.count(old) != 1:
            raise ValueError("ahead cached boundary changed: " + old[:60])
        norm = norm.replace(
            old, old.replace("maxwell_translate", "mk8_translate_cached"), 1
        )
    anchor = '#include "vk.h"\n'
    if norm.count(anchor) != 1:
        raise ValueError("ahead cached boundary changed: include anchor")
    norm = norm.replace(anchor, anchor + DECL, 1)
    path.write_text(norm, encoding="utf-8")
