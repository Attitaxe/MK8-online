"""Precompute per-program descriptor binding lists (MT-0902a/0903a).

stage_set() ran two full linear scans over p->nbinds per draw (plus per-draw
set!=set skips and a type chain): with ~2k draws/frame the scan + alloc +
update path costs ~1.3 ms/frame of game-thread CPU (PROF baseline 08/12/2026:
sets ~140ms per ~110-frame window). The partition is static per program (it
depends only on binds[].set/binding/type), so build it once per Prog:

- scan_idx[set]: loop-1 bindings (image>=32, UBO<17, STORAGE) — the draw loop.
- scan2_idx[set]: loop-2 bindings (UBO 18/19/GMAP) — rscale/tint/gmap; empty
  for most programs, and the second loop is skipped entirely then.
- Other binding types were skipped by both loops before and stay skipped.

Lists are built lazily on the first stage_set (draws are game-thread-only, same
assumption as the existing texture memo). Index [3] stays zeroed so an
out-of-range set behaves exactly like the old no-match scan.
"""

PROG_ANCHOR = """    VkBindingInfo binds[MAX_BIND];
    int nbinds;"""

PROG_NEW = """    VkBindingInfo binds[MAX_BIND];
    int nbinds;
    // MK8 (toolchain/descriptor_scan.py): static binding partition per set.
    // scan_idx: loop-1 kinds; scan2_idx: UBO 18/19/GMAP; [3] zeroed (no-match).
    int8_t scan_idx[4][MAX_BIND];
    int8_t scan_n[4];
    int8_t scan2_idx[4][MAX_BIND];
    int8_t scan_n2[4];
    bool scan_built;"""

BUILDER = """
// MK8 (toolchain/descriptor_scan.py): partition binds[] once; draws iterate lists.
static void mk8_scan_build(Prog *p) {
    for (int s = 0; s < 3; s++) {
        int8_t n1 = 0, n2 = 0;
        for (int i = 0; i < p->nbinds && i < MAX_BIND; i++) {
            VkBindingInfo *b = &p->binds[i];
            if (b->set != s) continue;
            if ((b->type == VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER && b->binding >= 32) ||
                (b->type == VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER && b->binding < 17) ||
                b->type == VK_DESCRIPTOR_TYPE_STORAGE_BUFFER) {
                p->scan_idx[s][n1++] = (int8_t)i;
            } else if (b->type == VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER &&
                       (b->binding == 18 || b->binding == 19 || b->binding == GMAP_BUFFER_INDEX)) {
                p->scan2_idx[s][n2++] = (int8_t)i;
            }
        }
        p->scan_n[s] = n1;
        p->scan_n2[s] = n2;
    }
    p->scan_built = true;
}
"""

STAGE_ANCHOR = """static VkDescriptorSet stage_set(Prog *p, VkDescriptorSetLayout layout, uint32_t set, int stage, ShaderInfo *si, const float *rscale_row0,
                                 const float tint[8], uint32_t gx, uint32_t gy, uint32_t gz, const VkDescriptorImageInfo *pre_ii) {
    VkDescriptorSet ds = vk_alloc_set(layout);"""

STAGE_NEW = """static VkDescriptorSet stage_set(Prog *p, VkDescriptorSetLayout layout, uint32_t set, int stage, ShaderInfo *si, const float *rscale_row0,
                                 const float tint[8], uint32_t gx, uint32_t gy, uint32_t gz, const VkDescriptorImageInfo *pre_ii) {
    if (!p->scan_built) mk8_scan_build(p);  // MK8 (toolchain/descriptor_scan.py)
    uint32_t sset = set < 4 ? set : 3;  // ([3] zeroed: old no-match behavior)
    VkDescriptorSet ds = vk_alloc_set(layout);"""

LOOP1_OLD = """    for (int i = 0; i < p->nbinds; i++) {
        VkBindingInfo *b = &p->binds[i];
        if (b->set != set) continue;
        w[n] = (VkWriteDescriptorSet){.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = ds, .dstBinding = b->binding,
                                      .descriptorCount = 1, .descriptorType = b->type};"""

LOOP1_NEW = """    for (int j = 0; j < p->scan_n[sset]; j++) {
        VkBindingInfo *b = &p->binds[p->scan_idx[sset][j]];
        w[n] = (VkWriteDescriptorSet){.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = ds, .dstBinding = b->binding,
                                      .descriptorCount = 1, .descriptorType = b->type};"""

LOOP2_OLD = """    for (int i = 0; i < p->nbinds; i++) {
        VkBindingInfo *b = &p->binds[i];
        if (b->set != set || b->type != VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER ||
            (b->binding != 18 && b->binding != 19 && b->binding != GMAP_BUFFER_INDEX)) continue;"""

LOOP2_NEW = """    for (int j = 0; j < p->scan_n2[sset]; j++) {
        VkBindingInfo *b = &p->binds[p->scan2_idx[sset][j]];"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Descriptor scan boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    path = Path(runtime) / "nvn/vulkan/exec.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/descriptor_scan.py" in text:
        return
    norm = text.replace("\r\n", "\n")
    norm = replace(norm, PROG_ANCHOR, PROG_NEW, "Prog fields")
    norm = replace(norm, STAGE_ANCHOR, BUILDER + "\n" + STAGE_NEW, "stage_set head")
    norm = replace(norm, LOOP1_OLD, LOOP1_NEW, "loop 1")
    norm = replace(norm, LOOP2_OLD, LOOP2_NEW, "loop 2")
    path.write_text(norm, encoding="utf-8")
