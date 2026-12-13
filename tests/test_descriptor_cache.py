"""Shared layout cache: identical signatures share one entry; last release destroys it."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import DEPS, prepare_host_sources
from native import DEFAULT_COMPILER, TARGET_FLAGS, cc, compiler_env
import descriptor_cache

THREADS_HARNESS = r"""
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <vulkan/vulkan.h>

VkPipelineLayout mk8_layout_acquire(VkDevice dev, const uint32_t *b, int n, int nsets,
                                    VkShaderStageFlags s0, VkShaderStageFlags s1,
                                    VkDescriptorSetLayout *sets_out);
void mk8_layout_release(VkDevice dev, VkPipelineLayout layout, const VkDescriptorSetLayout *sets);

static uint64_t created_sets, created_pipes, destroyed_sets, destroyed_pipes;
VkResult vkCreateDescriptorSetLayout(VkDevice d, const VkDescriptorSetLayoutCreateInfo *c, const VkAllocationCallbacks *a, VkDescriptorSetLayout *p) {
    (void)d; (void)c; (void)a; *p = (VkDescriptorSetLayout)(uintptr_t)++created_sets; return VK_SUCCESS;
}
VkResult vkCreatePipelineLayout(VkDevice d, const VkPipelineLayoutCreateInfo *c, const VkAllocationCallbacks *a, VkPipelineLayout *p) {
    (void)d; (void)c; (void)a; *p = (VkPipelineLayout)(uintptr_t)++created_pipes; return VK_SUCCESS;
}
void vkDestroyDescriptorSetLayout(VkDevice d, VkDescriptorSetLayout s, const VkAllocationCallbacks *a) {
    (void)d; (void)a; if (s) destroyed_sets++;
}
void vkDestroyPipelineLayout(VkDevice d, VkPipelineLayout l, const VkAllocationCallbacks *a) {
    (void)d; (void)a; if (l) destroyed_pipes++;
}

static uint32_t A[] = {0,0,1, 0,1,1, 1,0,4};  // set0: (0,UBO),(1,UBO); set1: (0,sampler)
static uint32_t B[] = {0,0,1, 0,1,1, 1,0,4};  // identical to A
static uint32_t C[] = {0,0,1, 0,2,1, 1,0,4};  // differs in one binding

int main(void) {
    VkDevice dev = (VkDevice)1;
    VkDescriptorSetLayout s1[3] = {0}, s2[3] = {0}, s3[3] = {0};
    VkPipelineLayout l1 = mk8_layout_acquire(dev, A, 3, 2, 1u, 16u, s1);
    VkPipelineLayout l2 = mk8_layout_acquire(dev, B, 3, 2, 1u, 16u, s2);
    if (!l1 || l1 != l2) { printf("no dedup\n"); return 1; }
    if (memcmp(s1, s2, sizeof s1)) { printf("sets differ\n"); return 2; }
    if (created_pipes != 1 || created_sets != 2) { printf("created %llu/%llu\n", (unsigned long long)created_pipes, (unsigned long long)created_sets); return 3; }
    VkDescriptorSetLayout s4[3] = {0};
    VkPipelineLayout l3 = mk8_layout_acquire(dev, C, 3, 2, 1u, 16u, s4);
    if (!l3 || l3 == l1) { printf("no split\n"); return 4; }
    mk8_layout_release(dev, l1, s1);
    if (destroyed_pipes || destroyed_sets) { printf("early destroy\n"); return 5; }
    mk8_layout_release(dev, l2, s2);
    if (destroyed_pipes != 1 || destroyed_sets != 2) { printf("leak %llu/%llu\n", (unsigned long long)destroyed_pipes, (unsigned long long)destroyed_sets); return 6; }
    mk8_layout_release(dev, l3, s4);
    mk8_layout_release(0, 0, (VkDescriptorSetLayout[3]){0});  // (all-NULL release is a no-op)
    if (destroyed_pipes != 2 || destroyed_sets != 4) { printf("second leak\n"); return 7; }
    printf("single-threaded OK\n");
    return 0;
}
"""


class DescriptorCacheTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            target = runtime / "nvn/vulkan/exec.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            (runtime / "nvn/vulkan/shaders.h").write_text(
                "typedef struct { int a; } VkBindingInfo;\n", encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                descriptor_cache.prepare(runtime)

    def test_full_chain_applies_and_composes(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertIn("mk8_layout_acquire(g_vk.dev", text)
            self.assertIn(
                "mk8_layout_release(g_vk.dev, p->layout, p->set_layout);", text
            )
            self.assertNotIn(
                "p->set_layout[0] = vk_set_layout(p->binds, p->nbinds, 0, s0);", text
            )
            # preparing twice is a no-op
            descriptor_cache.prepare(runtime)
            again = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertEqual(text, again)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), "Native compiler required")
    def test_shared_layouts_dedup_and_release(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            source = out / "threads.c"
            source.write_text(THREADS_HARNESS, encoding="utf-8")
            exe = out / "threads.exe"
            subprocess_args = [
                *cc(),
                *TARGET_FLAGS,
                "-O1",
                "-UNDEBUG",
                "-pthread",
                "-I" + str(DEPS / "include"),  # (the pinned Vulkan headers, as the runtime build uses)
                str(source),
                str(ROOT / "runtime/mk8/graphics/descriptor_cache.c"),
                "-o",
                str(exe),
            ]
            import subprocess

            subprocess.run(
                subprocess_args, env=compiler_env(), check=True, capture_output=True
            )
            result = subprocess.run(
                [str(exe)], capture_output=True, text=True, timeout=120
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
