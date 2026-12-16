"""Present-path barriers are narrowed; readback/screenshot paths keep the generic one."""

import sys
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import present_barrier


def write_runtime(folder, device_text):
    runtime = Path(folder) / "runtime"
    target = runtime / "nvn/vulkan/device.c"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(device_text, encoding="utf-8")
    return runtime


def prepare_full_tree(folder):
    """The real host.py order (submit_profile -> acquire_bound -> fsr -> fsr_fg ->
    present_barrier, among the full chain); fails closed on any drift."""
    return prepare_host_sources(
        ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
    )


class PresentBarrierTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = write_runtime(folder, "int x;\n")
            with self.assertRaises(ValueError):
                present_barrier.prepare(runtime)
            device = (
                present_barrier.BARRIER + "\n" + present_barrier.ACQUIRE_SITE + "\n"
            )
            runtime = write_runtime(folder, device)
            with self.assertRaises(ValueError):
                present_barrier.prepare(runtime)

    def test_present_paths_narrowed_and_readback_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_full_tree(folder)
            text = (runtime / "nvn/vulkan/device.c").read_text(encoding="utf-8")
            self.assertIn("image_barrier_present_image", text)
            self.assertIn("image_barrier_acquired", text)
            self.assertIn(present_barrier.ACQUIRE_NEW, text)
            # The acquired image's transition is chained after the acquire semaphore's wait: the barrier's source
            # stage is the stage vk_submit_extra waits at (a NONE source stage would order nothing before it).
            exec_text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            wait = re.search(r"VkSemaphoreSubmitInfo wt(?:\[\d+\])? = \{+[^}]*\.semaphore = wait,\s*\.stageMask = (VK_PIPELINE_STAGE_2_\w+)",
                             exec_text)  # (wt[2] once a later patch adds the interpolation wait)
            self.assertIsNotNone(wait)
            acquired = text[text.index("static void image_barrier_acquired("):text.index("static void image_barrier(VkCommandBuffer")]
            self.assertIn(".srcStageMask = " + wait.group(1) + ",", acquired)
            # (dlss_fg extends the FG condition below; assert the narrowed call + layouts, not spacing)
            self.assertIn(
                "image_barrier_present_image(cb, g_vk.sc_images[cur_frame.image],",
                text,
            )
            self.assertIn("VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL", text)
            self.assertIn("VK_IMAGE_LAYOUT_PRESENT_SRC_KHR", text)
            self.assertNotIn("dp.pending) vk_present_flush()", text)
            self.assertIn("if (!present_at) vk_present_flush();", text)
            acquire = text.split("static void image_barrier_acquired(", 1)[1].split("vkCmdPipelineBarrier2", 1)[0]
            self.assertIn(".srcStageMask = VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT", acquire)
            # screenshot readback keeps the generic full barrier (both directions)
            self.assertIn(
                "image_barrier(cb, g_vk.sc_images[cur_frame.image], "
                "VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, "
                "VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);",
                text,
            )
            self.assertIn(
                "image_barrier(cb, g_vk.sc_images[cur_frame.image], "
                "VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, "
                "VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);",
                text,
            )
            # preparing twice is a no-op, never double-patches
            present_barrier.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/device.c").read_text(
                    encoding="utf-8"
                ),
            )


if __name__ == "__main__":
    unittest.main()
