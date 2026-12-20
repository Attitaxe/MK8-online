// The original menu archive has a 32 MiB budget. Keep the 4 KiB Yaz0 window.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <SDL3/SDL_surface.h>

#if defined(_WIN32)
#define YAZ_EXPORT __declspec(dllexport)
#else
#define YAZ_EXPORT __attribute__((visibility("default")))
#endif
// Use the runtime's PNG decoder, including palette and transparency support.
YAZ_EXPORT int portrait(const uint8_t *src, unsigned size, uint8_t *dst, unsigned w, unsigned h) {
    if (!size || !w || !h || w > 200 || h > 128)
        return 0;
    SDL_IOStream *io = SDL_IOFromConstMem(src, size);
    if (!io)
        return 0;
    SDL_Surface *surface = SDL_LoadPNG_IO(io, true);
    if (!surface)
        return 0;
    int ok = surface->w == (int)w && surface->h == (int)h;
    int shrink = w == h && surface->w == surface->h && surface->w > (int)w && surface->w <= 256;
    SDL_Surface *rgba = ok || shrink ? SDL_ConvertSurface(surface, SDL_PIXELFORMAT_RGBA32) : NULL;
    SDL_DestroySurface(surface);
    if (rgba && shrink) {
        SDL_Surface *scaled = SDL_ScaleSurface(rgba, (int)w, (int)h, SDL_SCALEMODE_LINEAR);
        SDL_DestroySurface(rgba);
        rgba = scaled;
    }
    if (!rgba)
        return 0;
    for (unsigned y = 0; y < h; y++)
        memcpy(dst + y * w * 4, (uint8_t *)rgba->pixels + y * rgba->pitch, w * 4);
    SDL_DestroySurface(rgba);
    return 1;
}

YAZ_EXPORT unsigned encode(const uint8_t *src, unsigned size, uint8_t *dst, unsigned capacity) {
    if (!size || size > (64u << 20) || capacity < size + (size + 7) / 8)
        return 0;
    uint32_t (*recent)[4] = calloc(65536, sizeof *recent);
    if (!recent)
        return 0;
    unsigned off = 0, used = 0;
    while (off < size) {
        unsigned flags = used++;
        dst[flags] = 0;
        for (unsigned bit = 128; bit && off < size; bit >>= 1) {
            unsigned best = 2, dist = 0;
            if (off + 2 < size) {
                uint32_t *entries = recent[((src[off] * 257u + src[off + 1]) * 257u + src[off + 2]) & 65535];
                unsigned max = size - off > 273 ? 273 : size - off;
                for (unsigned j = 0; j < 4 && entries[j]; j++) {
                    unsigned prev = entries[j] - 1;
                    if (off - prev > 4096)
                        break;
                    if (src[prev + best] != src[off + best])
                        continue;
                    unsigned n = 0;
                    while (n < max && src[prev + n] == src[off + n])
                        n++;
                    if (n > best) {
                        best = n;
                        dist = off - prev - 1;
                        if (best == max)
                            break;
                    }
                }
                memmove(entries + 1, entries, 3 * sizeof *entries);
                entries[0] = off + 1;
            }
            if (best == 2) {
                dst[flags] |= bit;
                dst[used++] = src[off++];
            } else {
                dst[used++] = (dist >> 8) | (best < 18 ? (best - 2) << 4 : 0);
                dst[used++] = dist;
                if (best >= 18)
                    dst[used++] = best - 18;
                off += best;
            }
        }
    }
    free(recent);
    return used;
}

YAZ_EXPORT int decode(const uint8_t *src, unsigned size, uint8_t *out, unsigned n) {
    unsigned i = 16, j = 0;
    while (j < n) {
        if (i >= size)
            return 0;
        unsigned flags = src[i++];
        for (unsigned bit = 128; bit && j < n; bit >>= 1) {
            if (i >= size)
                return 0;
            unsigned a = src[i++];
            if (flags & bit) {
                out[j++] = a;
                continue;
            }
            if (i >= size)
                return 0;
            unsigned dist = 1 + ((a & 15) << 8) + src[i++], len = 2 + (a >> 4);
            if (len == 2) {
                if (i >= size)
                    return 0;
                len = 18 + src[i++];
            }
            if (dist > j || len > n - j)
                return 0;
            for (unsigned k = 0; k < len; k++, j++)
                out[j] = out[j - dist];
        }
    }
    return 1;
}
