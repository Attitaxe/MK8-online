"""Reuse the pending RGBA buffer when it already fits (movie path).

renderer_upload_rgba() (movie/video decoded frames) did malloc+memcpy+free per
frame under pending_lock. Video frames are almost always the same size, so free
+ malloc every frame is pure churn. Reuse the pending buffer when its current
allocation fits (size derived from the stored pending_stride/pending_h, no struct
change); only malloc on first use or growth. Drop path (consumer takes ownership)
is unchanged. Fail-closed: anchor must match exactly once.
"""

OLD = """void renderer_upload_rgba(NvnTexture *t, const void *rgba, uint32_t w, uint32_t h, uint32_t stride) {
    TexBackend *b = t->backend;
    if (!b) return;  // the game binds the texture before decoding into it; first frames may arrive earlier
    void *copy = malloc((size_t)stride * h);
    memcpy(copy, rgba, (size_t)stride * h);
    pthread_mutex_lock(&pending_lock);
    free(b->pending_rgba);
    b->pending_rgba = copy;
    b->pending_w = w; b->pending_h = h; b->pending_stride = stride;
    b->gpu_owned = true;
    pthread_mutex_unlock(&pending_lock);
}"""

NEW = """void renderer_upload_rgba(NvnTexture *t, const void *rgba, uint32_t w, uint32_t h, uint32_t stride) {
    TexBackend *b = t->backend;
    if (!b) return;  // the game binds the texture before decoding into it; first frames may arrive earlier
    size_t need = (size_t)stride * h;
    pthread_mutex_lock(&pending_lock);
    // MK8 (toolchain/rgba_upload.py): reuse the pending slot when it fits
    // (video frames repeat the same size; avoids malloc/free churn per frame).
    size_t have = b->pending_rgba ? (size_t)b->pending_stride * b->pending_h : 0;
    void *copy = (b->pending_rgba && have >= need) ? b->pending_rgba : NULL;
    if (!copy) {
        free(b->pending_rgba);
        copy = malloc(need ? need : 1);
        if (!copy) { pthread_mutex_unlock(&pending_lock); return; }
    }
    memcpy(copy, rgba, need);
    b->pending_rgba = copy;
    b->pending_w = w; b->pending_h = h; b->pending_stride = stride;
    b->gpu_owned = true;
    pthread_mutex_unlock(&pending_lock);
}"""


def prepare(runtime):
    from pathlib import Path

    tex = Path(runtime) / "nvn/vulkan/textures.c"
    text = tex.read_text(encoding="utf-8")
    if "toolchain/rgba_upload.py" in text:
        return
    # Normalize CRLF so the anchor matches regardless of checkout line endings.
    norm = text.replace("\r\n", "\n")
    if norm.count(OLD) != 1:
        raise ValueError("rgba upload boundary changed")
    tex.write_text(norm.replace(OLD, NEW, 1), encoding="utf-8")
