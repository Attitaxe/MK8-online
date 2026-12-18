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
typedef struct { int format, channels, freq; } SDL_AudioSpec, SDL_AudioStream;
typedef struct { float *buf, volume; unsigned bufs; } Mix;
typedef struct {
    uint8_t sink_input[6], sink_inputs, sink_used;
    SDL_AudioStream *stream;
    bool surround, trace_sink;
    FILE *wav;
    uint32_t sample_rate, trace_samples;
    float peak[6];
} Renderer;

static int mode, device, fail, closed, initialized, opens;
static SDL_AudioStream stream;
#define SDL_INIT_AUDIO 1
#define SDL_AUDIO_F32 1
#define LOG(...) printf(__VA_ARGS__)
static int SDL_WasInit(int mask) { return mask; }
static bool SDL_InitSubSystem(int mask) { initialized++; return mask != 0; }
static bool SDL_GetAudioDeviceFormat(int id, SDL_AudioSpec *spec, int *n) {
    spec->channels = device;
    return device > 0;
}
static int SDL_GetAudioStreamDevice(SDL_AudioStream *s) { return 1; }
static void SDL_DestroyAudioStream(SDL_AudioStream *s) { closed++; }
static void SDL_QuitSubSystem(int mask) { initialized--; }
static float clampf(float x, float min, float max) { return x < min ? min : x > max ? max : x; }
int mk8_audio_mode(void) { return mode; }
SDL_AudioDeviceID mk8_playback_device(void) { return 1; }
SDL_AudioStream *mk8_open_output(const SDL_AudioSpec *spec) {
    opens++;
    if (fail && spec->channels == 6) return NULL;
    stream.channels = spec->channels;
    return &stream;
}
void game_audio_mix(float *out, int n, int rate) {
    for (int i = 0; i < n; i++) out[2*i] += 0.25f;
}
#include "../runtime/mk8/services/audio_output.inc"

static void away_init(void) {}
static void wav_header(FILE *f, uint32_t n) { abort(); }
static void surround_header(Renderer *r, uint32_t n) { abort(); }
static void SDL_ResumeAudioStreamDevice(SDL_AudioStream *s) { assert(s); }
static void SDL_SetAudioStreamGain(SDL_AudioStream *s, float g) {}
static const char *SDL_GetError(void) { return "mock"; }
#define getenv(name) ((const char *)0)
#include "prepared_open.h"

static void check_open(int setting, int available, int expected, int attempts) {
    Renderer probe = {.sample_rate=48000};
    device = available;
    mode = setting;
    opens = initialized = 0;
    open_renderer(&probe);
    assert(opens == attempts && initialized == 1);
    assert(probe.stream == &stream && stream.channels == expected);
    assert(probe.surround == (expected == 6));
    assert(mk8_report_channels() == expected);
}

int main(void) {
    check_open(1, 8, 2, 1);
    check_open(0, 2, 2, 1);
    check_open(0, 6, 6, 1);
    check_open(2, 2, 2, 2);
    assert(closed == 1);
    fail = 1;
    check_open(2, 6, 2, 2);
    fail = 0;
    check_open(2, 6, 6, 1);

    float samples[36] = {0}, out[36];
    Renderer r = {.sink_input={0,1,4,5,2,3}, .sink_inputs=6, .sink_used=1,
                  .trace_sink=1, .sample_rate=12};
    Mix mix = {samples, 1, 6};
    for (int i = 0; i < 6; i++) samples[6*r.sink_input[i]+i] = 16384;
    mk8_sink_frame(&r, &mix, out, 6);
    for (int i = 0; i < 6; i++) assert(r.peak[i] == 16384);
    mk8_sink_frame(&r, &mix, out, 6);
    mk8_mix_game(out, 6, 48000);
    for (int i = 0; i < 36; i++)
        assert(out[i] == (i%7 == 0 ? 0.5f : 0) + (i%6 == 0 ? 0.25f : 0));
}
