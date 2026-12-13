"""Shared refcounted descriptor-set/pipeline layouts (runtime/mk8/graphics/descriptor_cache.c).

make_layout() built a fresh set of VkDescriptorSetLayouts + one VkPipelineLayout per
program, leaking duplicates with identical signatures (reset memsets the table;
objects leak, and replay teardown destroys per-Prog copies). Identical signatures
now share one cache entry; the last release destroys it. A full table falls back to
unshared layouts (destroyed directly on release), so the cache never fails a build.
Only the translate path changed shape; per-draw binds are untouched.
"""

BINDING_STRUCT = (
    "typedef struct { uint32_t set, binding; VkDescriptorType type; } VkBindingInfo;"
)

DECLARATION = """// MK8 (toolchain/descriptor_cache.py): shared layouts; binds arrive as flat triplets
// layout-identical to VkBindingInfo (struct text asserted above: set, binding, type).
VkPipelineLayout mk8_layout_acquire(VkDevice dev, const uint32_t *b, int n, int nsets,
                                    VkShaderStageFlags s0, VkShaderStageFlags s1,
                                    VkDescriptorSetLayout *sets_out);
void mk8_layout_release(VkDevice dev, VkPipelineLayout layout, const VkDescriptorSetLayout *sets);
"""

MAKE_LAYOUT = """static VkPipelineLayout make_layout(Prog *p, int nsets, VkShaderStageFlags s0, VkShaderStageFlags s1) {
    p->set_layout[0] = vk_set_layout(p->binds, p->nbinds, 0, s0);
    if (nsets > 1) p->set_layout[1] = vk_set_layout(p->binds, p->nbinds, 1, s1);
    if (nsets > 2) p->set_layout[2] = vk_set_layout(p->binds, p->nbinds, 2, VK_SHADER_STAGE_GEOMETRY_BIT);
    VkPipelineLayoutCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = (uint32_t)nsets,
                                     .pSetLayouts = p->set_layout};
    VkPipelineLayout l;
    VK_CHECK(vkCreatePipelineLayout(g_vk.dev, &ci, NULL, &l));
    return l;
}"""

MAKE_LAYOUT_NEW = """static VkPipelineLayout make_layout(Prog *p, int nsets, VkShaderStageFlags s0, VkShaderStageFlags s1) {
    // MK8 (toolchain/descriptor_cache.py): identical signatures share one cache entry.
    VkPipelineLayout l = mk8_layout_acquire(g_vk.dev, (const uint32_t *)p->binds, p->nbinds, nsets, s0, s1, p->set_layout);
    if (!l) FATAL("mk8_layout_acquire failed\\n");
    return l;
}"""

TEARDOWN = """    if (p->layout) vkDestroyPipelineLayout(g_vk.dev, p->layout, NULL);
    for (int i = 0; i < 3; i++)
        if (p->set_layout[i]) vkDestroyDescriptorSetLayout(g_vk.dev, p->set_layout[i], NULL);"""

TEARDOWN_NEW = """    mk8_layout_release(g_vk.dev, p->layout, p->set_layout);"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError(f"Descriptor cache boundary changed: {what}")
    return text.replace(old, new, 1)


def prepare(runtime):
    shaders = runtime / "nvn/vulkan/shaders.h"
    text = shaders.read_text(encoding="utf-8")
    if text.count(BINDING_STRUCT) != 1:
        raise ValueError("Descriptor cache boundary changed: VkBindingInfo layout")
    execute = runtime / "nvn/vulkan/exec.c"
    text = execute.read_text(encoding="utf-8")
    if "mk8_layout_acquire" in text:
        return
    text = replace(text, MAKE_LAYOUT, MAKE_LAYOUT_NEW, "make_layout")
    text = replace(text, TEARDOWN, TEARDOWN_NEW, "replay teardown")
    anchor = "static VkPipelineLayout make_layout("
    text = replace(text, anchor, DECLARATION + anchor, "make_layout declaration")
    execute.write_text(text, encoding="utf-8")
