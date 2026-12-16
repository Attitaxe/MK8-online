// Shared refcounted descriptor-set/pipeline layouts (toolchain/descriptor_cache.py).
//
// make_layout() built a fresh set of VkDescriptorSetLayouts + one VkPipelineLayout per
// program, leaking duplicates with identical signatures. Identical signatures share one
// entry here; the last release destroys it. A full table falls back to unshared layouts
// (destroyed directly on release), so the cache never fails a build.
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <vulkan/vulkan.h>

#define MK8_LAYOUT_TAB 1024
// Binds arrive as flat uint32 triplets {set, binding, type}, layout-identical to
// VkBindingInfo; exec.c asserts it at build time (see present_barrier... toolchain/descriptor_cache.py).
#define MK8_LAYOUT_MAXB 96

typedef struct {
    bool used;
    uint64_t hash;
    uint32_t key[3 + 3 + 2 * MK8_LAYOUT_MAXB];
    uint32_t key_words;
    unsigned refcount;
    VkPipelineLayout layout;
    VkDescriptorSetLayout sets[3];
    int nsets;
} Mk8LayoutEnt;

static Mk8LayoutEnt mk8_layout_tab[MK8_LAYOUT_TAB];
static pthread_mutex_t mk8_layout_lock = PTHREAD_MUTEX_INITIALIZER;

static uint64_t mk8_layout_hash(const uint32_t *w, uint32_t n) {
    uint64_t h = 0xcbf29ce484222325ull;
    for (uint32_t i = 0; i < n; i++) { h ^= w[i]; h *= 0x100000001b3ull; }
    return h ? h : 1;
}

// Pack the cache key: nsets, stages, then per set (count, binding/type pairs in binds[] order).
static uint32_t mk8_layout_key(const uint32_t *b, int n, int nsets, VkShaderStageFlags s0,
                               VkShaderStageFlags s1, uint32_t *out) {
    uint32_t k = 0;
    out[k++] = (uint32_t)nsets;
    out[k++] = (uint32_t)s0;
    out[k++] = (uint32_t)s1;
    VkShaderStageFlags stages[3] = {s0, s1, VK_SHADER_STAGE_GEOMETRY_BIT};
    (void)stages;
    for (int s = 0; s < nsets && s < 3; s++) {
        uint32_t start = k++;
        uint32_t count = 0;
        for (int i = 0; i < n && k + 2 <= (uint32_t)(3 + 3 + 2 * MK8_LAYOUT_MAXB) && count < MK8_LAYOUT_MAXB; i++) {
            if ((int32_t)b[3 * i] != s) continue;
            out[k++] = b[3 * i + 1];
            out[k++] = b[3 * i + 2];
            count++;
        }
        out[start] = count;
    }
    return k;
}

VkPipelineLayout mk8_layout_acquire(VkDevice dev, const uint32_t *b, int n, int nsets,
                                    VkShaderStageFlags s0, VkShaderStageFlags s1,
                                    VkDescriptorSetLayout *sets_out) {
    // Binds beyond the table word budget skip the cache (uncached create below).
    bool cacheable = n >= 0 && n <= MK8_LAYOUT_MAXB && nsets >= 0 && nsets <= 3;
    uint32_t key[3 + 3 + 2 * MK8_LAYOUT_MAXB];
    uint32_t words = 0;
    uint64_t h = 0;
    if (cacheable) {
        words = mk8_layout_key(b, n, nsets, s0, s1, key);
        h = mk8_layout_hash(key, words);
    }
    pthread_mutex_lock(&mk8_layout_lock);
    Mk8LayoutEnt *free = NULL;
    for (uint32_t i = 0; i < MK8_LAYOUT_TAB; i++) {
        Mk8LayoutEnt *e = &mk8_layout_tab[(h + i) % MK8_LAYOUT_TAB];
        if (e->used) {
            if (e->hash == h && e->key_words == words && !memcmp(e->key, key, words * sizeof(uint32_t))) {
                e->refcount++;
                for (int s = 0; s < 3; s++) sets_out[s] = s < e->nsets ? e->sets[s] : VK_NULL_HANDLE;
                VkPipelineLayout layout = e->layout;
                pthread_mutex_unlock(&mk8_layout_lock);
                return layout;
            }
        } else if (!free) {
            free = e;
        }
    }
    // Miss (or full table, where free stays NULL and we build unshared below).
    VkDescriptorSetLayoutBinding lb[MK8_LAYOUT_MAXB];
    VkDescriptorSetLayout sets[3] = {VK_NULL_HANDLE, VK_NULL_HANDLE, VK_NULL_HANDLE};
    VkShaderStageFlags stages[3] = {s0, s1, VK_SHADER_STAGE_GEOMETRY_BIT};
    for (int s = 0; s < nsets && s < 3; s++) {
        uint32_t k = 0;
        for (int i = 0; i < n && k < MK8_LAYOUT_MAXB; i++) {
            if ((int32_t)b[3 * i] != s) continue;
            lb[k++] = (VkDescriptorSetLayoutBinding){b[3 * i + 1], b[3 * i + 2], 1, stages[s], NULL};
        }
        VkDescriptorSetLayoutCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
                                              .bindingCount = k, .pBindings = lb};
        if (vkCreateDescriptorSetLayout(dev, &ci, NULL, &sets[s]) != VK_SUCCESS) {
            for (int t = 0; t < s; t++) vkDestroyDescriptorSetLayout(dev, sets[t], NULL);
            pthread_mutex_unlock(&mk8_layout_lock);
            return VK_NULL_HANDLE;
        }
    }
    VkPipelineLayoutCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
                                     .setLayoutCount = (uint32_t)(nsets < 3 ? nsets : 3), .pSetLayouts = sets};
    VkPipelineLayout layout = VK_NULL_HANDLE;
    if (vkCreatePipelineLayout(dev, &ci, NULL, &layout) != VK_SUCCESS) {
        for (int s = 0; s < 3; s++)
            if (sets[s]) vkDestroyDescriptorSetLayout(dev, sets[s], NULL);
        pthread_mutex_unlock(&mk8_layout_lock);
        return VK_NULL_HANDLE;
    }
    if (free && cacheable) {
        free->used = true;
        free->hash = h;
        memcpy(free->key, key, words * sizeof(uint32_t));
        free->key_words = words;
        free->refcount = 1;
        free->layout = layout;
        free->nsets = nsets < 3 ? nsets : 3;
        for (int s = 0; s < 3; s++) free->sets[s] = sets[s];
    }
    for (int s = 0; s < 3; s++) sets_out[s] = sets[s];
    pthread_mutex_unlock(&mk8_layout_lock);
    return layout;
}

void mk8_layout_release(VkDevice dev, VkPipelineLayout layout, const VkDescriptorSetLayout *sets) {
    if (!layout && !sets[0] && !sets[1] && !sets[2]) return;
    pthread_mutex_lock(&mk8_layout_lock);
    for (uint32_t i = 0; i < MK8_LAYOUT_TAB; i++) {
        Mk8LayoutEnt *e = &mk8_layout_tab[i];
        if (e->used && e->layout == layout) {
            if (--e->refcount == 0) {
                vkDestroyPipelineLayout(dev, e->layout, NULL);
                for (int s = 0; s < e->nsets; s++) vkDestroyDescriptorSetLayout(dev, e->sets[s], NULL);
                e->used = false;
            }
            pthread_mutex_unlock(&mk8_layout_lock);
            return;
        }
    }
    pthread_mutex_unlock(&mk8_layout_lock);
    // Unshared fallback (table was full at acquire): destroy directly, as before.
    if (layout) vkDestroyPipelineLayout(dev, layout, NULL);
    for (int s = 0; s < 3; s++)
        if (sets[s]) vkDestroyDescriptorSetLayout(dev, sets[s], NULL);
}
