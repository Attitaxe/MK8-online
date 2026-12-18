// Included in the verified services/audio.c build copy after Renderer and clampf.
extern int mk8_audio_mode(void);
extern SDL_AudioDeviceID mk8_playback_device(void);
extern SDL_AudioStream *mk8_open_output(const SDL_AudioSpec *);

static _Atomic int mk8_active_channels;

static int mk8_requested_channels(void) {
    int mode = mk8_audio_mode();
    if (mode == 2) return 6;
    if (mode == 0) {
        SDL_AudioSpec dev;
        if (SDL_GetAudioDeviceFormat(mk8_playback_device(), &dev, NULL) && dev.channels >= 6) return 6;
    }
    return 2;
}

static int mk8_report_channels(void) {
    int active = atomic_load(&mk8_active_channels);
    if (active) return active;
    const char *off = getenv("LARECOMP_NO_AUDIO");
    if ((off && strcmp(off, "0")) || mk8_audio_mode() == 1) return 2;
    if (!SDL_WasInit(SDL_INIT_AUDIO) && !SDL_InitSubSystem(SDL_INIT_AUDIO)) return 2;
    return mk8_requested_channels();
}

// Only a confirmed six-channel stream may bypass the original renderer.
static bool mk8_try_surround(Renderer *r) {
    const char *off = getenv("LARECOMP_NO_AUDIO");
    if (mk8_audio_mode() == 1 || (off && strcmp(off, "0"))) return false;
    if (!SDL_InitSubSystem(SDL_INIT_AUDIO)) return false;
    if (mk8_requested_channels() == 6) {
        SDL_AudioSpec spec = {SDL_AUDIO_F32, 6, (int)r->sample_rate};
        SDL_AudioStream *stream = mk8_open_output(&spec);
        if (stream) {
            SDL_AudioSpec actual;
            if (SDL_GetAudioDeviceFormat(SDL_GetAudioStreamDevice(stream), &actual, NULL) && actual.channels >= 6) {
                r->stream = stream;
                r->trace_sink = getenv("LARECOMP_AUDIO_LOG") != NULL;
                return true;
            }
            SDL_DestroyAudioStream(stream);
        }
        LOG("[audio] 5.1 unavailable, retrying stereo\n");
    }
    SDL_QuitSubSystem(SDL_INIT_AUDIO);
    return false;
}

// The sink already maps final-mix buffer indices into FL FR FC LFE BL BR slots.
static void mk8_sink_frame(Renderer *r, Mix *f, float *out, uint32_t n) {
    for (uint32_t i = 0; i < n; i++) {
        float ch[6] = {0};
        if (f && r->sink_used) {
            for (int c = 0; c < r->sink_inputs && c < 6; c++) {
                if (r->sink_input[c] >= f->bufs) continue;
                ch[c] = f->buf[r->sink_input[c] * n + i] * f->volume;
                if (r->trace_sink && fabsf(ch[c]) > r->peak[c]) r->peak[c] = fabsf(ch[c]);
            }
        }
        for (int c = 0; c < 6; c++)
            *out++ = clampf(ch[c] / 32768.f, -1, 1);
    }
    if (r->trace_sink && (r->trace_samples += n) >= r->sample_rate) {
        const uint8_t *s = r->sink_input;
        const float *p = r->peak;
        LOG("[audren] mode=%d output=%d inputs=%u sink_input=[%u,%u,%u,%u,%u,%u] peak FL/FR/FC/LFE/BL/BR=[%.3f,%.3f,%.3f,%.3f,%.3f,%.3f]\n",
            mk8_audio_mode(), 6, r->sink_inputs, s[0], s[1], s[2], s[3], s[4], s[5],
            p[0], p[1], p[2], p[3], p[4], p[5]);
        memset(r->peak, 0, sizeof r->peak);
        r->trace_samples = 0;
    }
}

// Preserve the game's stereo hook ABI and leave the other four channels untouched.
static void mk8_mix_game(float *out, int n, int rate) {
    extern void game_audio_mix(float *, int, int);
    float front[4096 * 2];
    for (int i = 0; i < n; i++) memcpy(front + 2*i, out + 6*i, 2*sizeof(float));
    game_audio_mix(front, n, rate);
    for (int i = 0; i < n; i++) memcpy(out + 6*i, front + 2*i, 2*sizeof(float));
}
