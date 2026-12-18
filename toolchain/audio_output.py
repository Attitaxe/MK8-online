"""Adapt the pinned SDL renderer and AudioOut on the private runtime build copy."""
from pathlib import Path


def prepare_audio(text):
    def change(old, new, count=1):
        nonlocal text
        if text.count(old) != count:
            raise ValueError('Audio output boundary changed: ' + old[:80])
        text = text.replace(old, new)

    def section(start, end, new):
        a = text.index(start)
        change(text[a:text.index(end, a)], new)

    helpers = (Path(__file__).resolve().parents[1] / 'runtime/mk8/services/audio_output.inc').read_text(encoding='utf-8')
    change('    uint8_t sink_used,', '''    int output_channels;
    bool trace_sink;
    uint32_t trace_samples;
    float peak[6];
    uint8_t sink_used,''')
    change('static void render_frame(Renderer *r, float *stereo) {',
           helpers + '\nstatic void render_frame(Renderer *r, float *out_pcm) {')
    section('    // final mix -> device sink', '\n}', '''    Mix *f = find_mix(r, 0);
    if (f) apply_effects(r, 0, f);
    mk8_sink_frame(r, f, out_pcm, N);''')
    change('RT_ON_RESET(audio_reset) {', 'RT_ON_RESET(audio_reset) {\n    atomic_store(&mk8_active_channels, 0);')
    change('    uint32_t N = r->sample_count;\n    for (uint32_t m = 0; m < r->nmix; m++)',
           '    uint32_t N = r->sample_count;\n    if (N > 4096) return;\n    for (uint32_t m = 0; m < r->nmix; m++)')
    change('float out[2 * 4096];', 'float out[6 * 4096] = {0};')
    change('N * 2 * sizeof(float)', 'N * r->output_channels * sizeof(float)')
    change('(int)N) * 2 * (int)sizeof(float)', '(int)N) * r->output_channels * (int)sizeof(float)')
    change('target / (2 * (int)sizeof(float))', 'target / (r->output_channels * (int)sizeof(float))')
    section('        extern void game_audio_mix(', '        float away = away_gain("audren")',
            '        mk8_mix_game(out, (int)N, (int)r->sample_rate, r->output_channels);\n')
    section('static void wav_header(FILE *f, uint32_t bytes) {', '    fseek(f, 0, SEEK_SET);',
            '''static void wav_header(Renderer *r, uint32_t bytes) {
    FILE *f = r->wav;
    uint32_t channels = r->output_channels, stride = channels * sizeof(float);
    uint32_t h[11] = {0x46464952, 36 + bytes, 0x45564157, 0x20746d66, 16, (channels << 16) | 3,
                      r->sample_rate, r->sample_rate * stride, 0x00200000 | stride, 0x61746164, bytes};
''')
    change('wav_header(r->wav,', 'wav_header(r,', 3)
    section('    if (getenv("LARECOMP_AUDIO_WAV"))', '    if (getenv("LARECOMP_AUDIO_GAIN"))', r'''    r->trace_sink = getenv("LARECOMP_AUDIO_LOG") != NULL;
    r->output_channels = 2;
    const char *off = getenv("LARECOMP_NO_AUDIO");
    if (!off || !strcmp(off, "0")) {
        SDL_AudioSpec spec = {SDL_AUDIO_F32, 6, (int)r->sample_rate};
        if (SDL_InitSubSystem(SDL_INIT_AUDIO)) r->stream = mk8_open_pcm(spec, &r->output_channels);
        if (!r->stream) LOG("[audren] SDL audio open failed: %s\n", SDL_GetError());
    }
    atomic_store(&mk8_active_channels, r->output_channels);
    if (getenv("LARECOMP_AUDIO_WAV")) {
        r->wav = fopen(getenv("LARECOMP_AUDIO_WAV"), "wb");
        if (r->wav) wav_header(r, 0);
    }
    if (!r->stream) return;
''')
    change('= 2; resp_size(resp, 4); break;  // GetActiveChannelCount',
           '= mk8_report_channels(); resp_size(resp, 4); break;  // GetActiveChannelCount')
    change('    uint32_t rate, channels, state;', '    int output_channels;\n    uint32_t rate, channels, state;')
    change('a->stream = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &spec, NULL, NULL);',
           'a->stream = mk8_open_pcm(spec, &a->output_channels);')
    change('target = 2 * dev_frames * 2 * (int)ch;', 'target = 2 * dev_frames * 2 * a->output_channels;')
    change('SDL_PutAudioStreamData(a->stream, (const void *)(uintptr_t)data, (int)size);',
           'mk8_put_pcm(a->stream, (const void *)(uintptr_t)data, size, ch, a->output_channels);')
    return text
