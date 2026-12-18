// Exercise the actual build-copy helpers with deterministic SDL endpoints.
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>

typedef int SDL_AudioDeviceID;
typedef struct { int channels; } SDL_AudioSpec, SDL_AudioStream;
typedef struct { float *buf, volume; unsigned bufs; } Mix;
typedef struct {
    uint8_t sink_input[6], sink_inputs, sink_used;
    int output_channels, trace_sink;
    uint32_t sample_rate, trace_samples;
    float peak[6];
} Renderer;

static int mode, device, fail, closed, written;
static SDL_AudioStream stream;
#define SDL_INIT_AUDIO 1
#define LOG(...) printf(__VA_ARGS__)
static int SDL_WasInit(int mask) { return mask; }
static bool SDL_InitSubSystem(int mask) { return mask != 0; }
static bool SDL_GetAudioDeviceFormat(int id, SDL_AudioSpec *spec, int *n) {
    spec->channels = device;
    return device > 0;
}
static int SDL_GetAudioStreamDevice(SDL_AudioStream *s) { return 1; }
static void SDL_DestroyAudioStream(SDL_AudioStream *s) { closed++; }
static void SDL_PutAudioStreamData(SDL_AudioStream *s, const void *data, int bytes) {
    const int16_t *p = data;
    assert(p[0] == 707 && p[1] == 707);
    written += bytes;
}
static float clampf(float x, float min, float max) { return x < min ? min : x > max ? max : x; }
int mk8_audio_mode(void) { return mode; }
SDL_AudioDeviceID mk8_playback_device(void) { return 1; }
SDL_AudioStream *mk8_open_output(const SDL_AudioSpec *spec) {
    if (fail && spec->channels == 6) return NULL;
    stream.channels = spec->channels;
    return &stream;
}
void game_audio_mix(float *out, int n, int rate) {
    for (int i = 0; i < n; i++) out[2*i] += 0.25f;
}
#include "../runtime/mk8/services/audio_output.inc"

int main(void) {
    int channels;
    SDL_AudioSpec spec = {6};
    mode = 1; device = 8;
    assert(mk8_report_channels() == 2);
    assert(mk8_open_pcm(spec, &channels) && channels == 2 && stream.channels == 2);
    mode = 0;
    for (device = 0; device <= 8; device++)
        assert(mk8_requested_channels() == (device >= 6 ? 6 : 2));
    device = 6;
    assert(mk8_open_pcm(spec, &channels) && channels == 6);
    mode = 2; device = 2;
    assert(mk8_open_pcm(spec, &channels) && channels == 2 && closed == 1);
    device = 6; fail = 1;
    assert(mk8_open_pcm(spec, &channels) && channels == 2 && stream.channels == 2);
    atomic_store(&mk8_active_channels, channels);
    assert(mk8_report_channels() == 2 && mode == 2);

    float samples[36] = {0}, out[36];
    Renderer r = {.sink_input={0,1,4,5,2,3}, .sink_inputs=6, .sink_used=1, .output_channels=6,
                  .trace_sink=1, .sample_rate=12};
    Mix mix = {samples, 1, 6};
    for (int i = 0; i < 6; i++) samples[6*r.sink_input[i]+i] = 16384;
    mk8_sink_frame(&r, &mix, out, 6);
    for (int i = 0; i < 6; i++) assert(r.peak[i] == 16384);
    mk8_mix_game(out, 6, 48000, 6);
    for (int i = 0; i < 36; i++)
        assert(out[i] == (i%7 == 0 ? 0.5f : 0) + (i%6 == 0 ? 0.25f : 0));
    r.output_channels = 2;
    mk8_sink_frame(&r, &mix, out, 6);
    float expected[] = {1,0, 0,1, .707f,.707f, .251f,.251f, .707f,0, 0,.707f};
    for (int i = 0; i < 12; i++) assert(out[i] == expected[i]*0.5f);
    for (int i = 0; i < 36; i++) samples[i] = 32767;
    mk8_sink_frame(&r, &mix, out, 6);
    assert(out[0] == 1 && out[1] == 1);
    int16_t pcm[513*6] = {0};
    for (int i = 0; i < 513; i++) pcm[6*i+2] = 1000;
    mk8_put_pcm(&stream, pcm, sizeof pcm, 6, 2);
    assert(written == 513*4);
}
