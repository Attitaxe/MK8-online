"""Reuse the pending RGBA buffer when it already fits (movie path).

renderer_upload_rgba() (movie/video decoded frames) did malloc+memcpy+free per
frame. Video frames are almost always the same size: when the renderer has not taken
the pending frame yet, reuse its buffer if it fits (size derived from the stored
pending_stride/pending_h, no struct change) instead of free + malloc; otherwise malloc.
The copy runs outside pending_lock, which upload_pending takes on the render thread.
The drop path (the consumer takes ownership) is unchanged. Fail-closed: anchor must match exactly once.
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
    // MK8 (toolchain/rgba_upload.py): reuse the pending slot when it fits (a frame the renderer has not taken yet;
    // video frames repeat the same size). The slot is taken under pending_lock and filled outside it, so the
    // renderer's upload_pending never waits for a whole frame copy; meanwhile it sees no pending frame, as before
    // the first one.
    pthread_mutex_lock(&pending_lock);
    size_t have = b->pending_rgba ? (size_t)b->pending_stride * b->pending_h : 0;
    void *copy = NULL;
    if (b->pending_rgba && have >= need) { copy = b->pending_rgba; b->pending_rgba = NULL; }
    pthread_mutex_unlock(&pending_lock);
    if (!copy && !(copy = malloc(need ? need : 1))) return;
    memcpy(copy, rgba, need);
    pthread_mutex_lock(&pending_lock);
    free(b->pending_rgba);  // (a frame that did not fit, or one stored meanwhile: this one replaces it)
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
