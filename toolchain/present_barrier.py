"""Narrow present-path Vulkan barriers.

image_barrier() uses ALL_COMMANDS on both sides for every transition. The two transitions
on the present hot path need far less: a just-acquired swapchain image has no prior work
(the acquire semaphore covers visibility), and the present transition only needs
color-attachment completion. Readback/screenshot paths keep the generic barrier.
Keep vk_present_flush(): only its mutex protects the pending flag.
"""

BARRIER = "static void image_barrier(VkCommandBuffer cb, VkImage img, VkImageLayout from, VkImageLayout to) {"

HELPERS = """// MK8 (toolchain/present_barrier.py): present-path-only barriers with narrowed stages.
// A just-acquired image has no prior work (the acquire semaphore covers visibility);
// the present transition only needs color-attachment completion. Readback/screenshot
// paths keep the generic image_barrier() below.
static void image_barrier_acquired(VkCommandBuffer cb, VkImage img) {
    VkImageMemoryBarrier2 b = {.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER_2,
                               // Chain the layout transition to the acquire semaphore wait in vk_submit_extra.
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
    device.write_text(text, encoding="utf-8")
