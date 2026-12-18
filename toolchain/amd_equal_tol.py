"""Enable Vulkan depth EQUAL tolerance by default on AMD GPUs.

On AMD Vulkan drivers (RADV / radeonsi), far-plane meshes drawn with VK_COMPARE_OP_EQUAL
(notably the blue sky dome over the salmon background layer on Sky-High Sundae) can land
a few ULPs short in rasterization and fail the depth test in shifting triangular blocks.

exec.c already carries the LARECOMP_VK_EQUAL_TOL workaround (converting EQUAL to
LESS_OR_EQUAL with a small negative depth bias), but leaves it off unless set in the
environment and treats any non-NULL value (including "0") as enabled. Default it on for
AMD (PCI vendor 0x1002) while letting LARECOMP_VK_EQUAL_TOL=0/1 override explicitly.
"""

HELPER = '''// AMD rasterizers can land a few ULPs short on far-plane EQUAL depth tests (e.g. Sky-High Sundae sky dome).
// Default EQUAL tolerance on for AMD (0x1002); explicit LARECOMP_VK_EQUAL_TOL=0/1 overrides on any GPU.
static inline int mk8_use_equal_tol(const char *env, uint32_t vendor_id) {
    if (env) return env[0] != '0' || env[1] != '\\0';
    return vendor_id == 0x1002;
}
'''

DRAW_ANCHOR = 'static void draw_(CmdRec *r, bool indexed) {\n'

OLD_TOL = '''    static int tol = -1;
    if (tol < 0) tol = getenv("LARECOMP_VK_EQUAL_TOL") != NULL;
    bool equal_tol = dop == VK_COMPARE_OP_EQUAL && tol;'''

NEW_TOL = '''    static int tol = -1;
    int tol_v = __atomic_load_n(&tol, __ATOMIC_RELAXED);
    if (tol_v < 0) {
        tol_v = mk8_use_equal_tol(getenv("LARECOMP_VK_EQUAL_TOL"), g_vk.props.vendorID);
        if (__atomic_exchange_n(&tol, tol_v, __ATOMIC_RELAXED) < 0 && tol_v)
            LOG("[mk8] depth EQUAL tolerance on (vendor %04x)\\n", g_vk.props.vendorID);
    }
    bool equal_tol = dop == VK_COMPARE_OP_EQUAL && tol_v;'''


def prepare(runtime):
    path = runtime/'nvn/vulkan/exec.c'
    text = path.read_text(encoding='utf-8')
    if 'mk8_use_equal_tol' in text or text.count(DRAW_ANCHOR) != 1 or text.count(OLD_TOL) != 1:
        raise ValueError('Vulkan EQUAL tolerance boundary changed: nvn/vulkan/exec.c')
    text = text.replace(DRAW_ANCHOR, HELPER + '\n' + DRAW_ANCHOR, 1)
    text = text.replace(OLD_TOL, NEW_TOL, 1)
    path.write_text(text, encoding='utf-8')
