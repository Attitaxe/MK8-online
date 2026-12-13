"""Narrow present-path Vulkan barriers and skip the present-flush lock on the fast path.

image_barrier() uses ALL_COMMANDS on both sides for every transition. The two transitions
on the present hot path need far less: a just-acquired swapchain image has no prior work
in this queue, but its layout transition must still follow the acquire semaphore's wait,
which vk_submit_extra places at COLOR_ATTACHMENT_OUTPUT: the barrier's source stage is that
stage (with no access), which chains the transition after the wait. The present transition
only needs color-attachment completion. Readback/screenshot paths keep the generic barrier.
vk_present_flush() takes dp_lock every frame to wait on a condition that is almost
always already false; check dp.pending first (same thread sets it, present thread
clears it, so the lock-free check is exact). The check is an acquire load: seeing it
cleared orders this thread after the present thread's work, as taking the lock did.
"""

BARRIER = "static void image_barrier(VkCommandBuffer cb, VkImage img, VkImageLayout from, VkImageLayout to) {"

HELPERS = """// MK8 (toolchain/present_barrier.py): present-path-only barriers with narrowed stages.
// A just-acquired image has no prior work here, but the transition must wait for the
// acquire semaphore: its wait stage (COLOR_ATTACHMENT_OUTPUT) is the barrier's source
// stage, so the layout change is chained after it (srcStage NONE would not be);
// the present transition only needs color-attachment completion. Readback/screenshot
// paths keep the generic image_barrier() below.
static void image_barrier_acquired(VkCommandBuffer cb, VkImage img) {
    VkImageMemoryBarrier2 b = {.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER_2,
                               .srcStageMask = VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT, .srcAccessMask = VK_ACCESS_2_NONE,
                               .dstStageMask = VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
                               .dstAccessMask = VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT,
                               .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED, .newLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, .image = img,
                               .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1},
                               .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED};
    VkDependencyInfo di = {.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO, .imageMemoryBarrierCount = 1, .pImageMemoryBarriers = &b};
    vkCmdPipelineBarrier2(cb, &di);
}
static void image_barrier(VkCommandBuffer cb, VkImage img, VkImageLayout from, VkImageLayout to);  // (defined below; generic fallback)
static void image_barrier_present_image(VkCommandBuffer cb, VkImage img, VkImageLayout to) {
    if (to != VK_IMAGE_LAYOUT_PRESENT_SRC_KHR) { image_barrier(cb, img, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, to); return; }
    VkImageMemoryBarrier2 b = {.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER_2,
                               .srcStageMask = VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
                               .srcAccessMask = VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT,
                               .dstStageMask = VK_PIPELINE_STAGE_2_BOTTOM_OF_PIPE_BIT, .dstAccessMask = VK_ACCESS_2_NONE,
                               .oldLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, .newLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, .image = img,
                               .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1},
                               .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED};
    VkDependencyInfo di = {.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO, .imageMemoryBarrierCount = 1, .pImageMemoryBarriers = &b};
    vkCmdPipelineBarrier2(cb, &di);
}
"""

ACQUIRE_SITE = "image_barrier(vk_cmd(), g_vk.sc_images[cur_frame.image], VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);"
ACQUIRE_NEW = "image_barrier_acquired(vk_cmd(), g_vk.sc_images[cur_frame.image]);"
PRESENT_SITE = """    image_barrier(cb, g_vk.sc_images[cur_frame.image], VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
                  mk8_fsr_fg_active() ? VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL : VK_IMAGE_LAYOUT_PRESENT_SRC_KHR);"""
PRESENT_NEW = """    image_barrier_present_image(cb, g_vk.sc_images[cur_frame.image],
                  mk8_fsr_fg_active() ? VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL : VK_IMAGE_LAYOUT_PRESENT_SRC_KHR);"""
# submit_profile.py runs before this patch and instruments the flush call site; the
# guard below preserves its timestamps (t_a0/t_a1 still measure the skipped call as ~0).
FLUSH_BEGIN = """    uint64_t t_a0 = SDL_GetTicksNS();  // MK8 (toolchain/submit_profile.py)
    vk_present_flush();  // (the swapchain is the present thread's until its present is issued)
    uint64_t t_a1 = SDL_GetTicksNS();"""
FLUSH_BEGIN_NEW = """    uint64_t t_a0 = SDL_GetTicksNS();  // MK8 (toolchain/submit_profile.py)
    if (__atomic_load_n(&dp.pending, __ATOMIC_ACQUIRE)) vk_present_flush();  // (the swapchain is the present thread's until its present is issued)
    uint64_t t_a1 = SDL_GetTicksNS();"""
FLUSH_END = (
    "if (!present_at) vk_present_flush();  // (the real frame before it is shown first)"
)
FLUSH_END_NEW = "if (!present_at && __atomic_load_n(&dp.pending, __ATOMIC_ACQUIRE)) vk_present_flush();  // (the real frame before it is shown first)"


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Present barrier boundary changed: {old.strip()[:80]}")
    return text.replace(old, new)


def prepare(runtime):
    device = runtime / "nvn/vulkan/device.c"
    text = device.read_text(encoding="utf-8")
    if "image_barrier_present_image" in text:
        return
    text = replace(text, BARRIER, HELPERS + BARRIER)
    text = replace(text, ACQUIRE_SITE, ACQUIRE_NEW)
    text = replace(text, PRESENT_SITE, PRESENT_NEW)
    text = replace(text, FLUSH_BEGIN, FLUSH_BEGIN_NEW)
    text = replace(text, FLUSH_END, FLUSH_END_NEW)
    device.write_text(text, encoding="utf-8")
