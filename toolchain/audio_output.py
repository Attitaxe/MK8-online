"""Keep the original stereo renderer and generate a separate six-channel variant."""
from pathlib import Path


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError('Audio output boundary changed: ' + old[:80])
    return text.replace(old, new)


def prepare_audio(text):
    def function(signature):
        start = text.index(signature)
        return text[start:text.index('\n}', start) + 2]

    # Both the original renderer and direct AudioOut use the pre-5.1 device selector.
    text = replace(text, '#include "../settings.h"',
                   '#include "../settings.h"\nextern SDL_AudioStream *mk8_open_output(const SDL_AudioSpec *);')
    text = replace(text, 'SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &spec, NULL, NULL);',
                   'mk8_open_output(&spec);', 2)
    text = replace(text, '    uint8_t sink_used,', '''    bool surround, trace_sink;
    uint32_t trace_samples;
    float peak[6];
    uint8_t sink_used,''')

    # Derive the surround mixer from the same prepared voice/effects code.
    helpers = (Path(__file__).resolve().parents[1] / 'runtime/mk8/services/audio_output.inc').read_text(encoding='utf-8')
    frame = function('static void render_frame(')
    frame = replace(frame[:frame.index('    // final mix -> device sink')], 'render_frame(', 'render_surround(')
    frame = replace(frame, 'float *stereo', 'float *pcm') + '''    Mix *f = find_mix(r, 0);
    if (f) apply_effects(r, 0, f);
    mk8_sink_frame(r, f, pcm, N);
}'''
    header = function('static void wav_header(')
    header = '''static void surround_header(Renderer *r, uint32_t bytes) {
    FILE *f = r->wav;
    uint32_t h[11] = {0x46464952, 36 + bytes, 0x45564157, 0x20746d66, 16, 0x00060003,
                      r->sample_rate, r->sample_rate * 24, 0x00200018, 0x61746164, bytes};
''' + header[header.index('    fseek(f, 0, SEEK_SET);'):]
    original = function('static void *renderer_tick(')
    tick = replace(original, 'renderer_tick(', 'surround_tick(')
    tick = replace(tick, 'render_frame(r, out)', 'render_surround(r, out)')
    tick = replace(tick, 'float out[2 * 4096]', 'float out[6 * 4096]')
    tick = replace(tick, 'N * 2 * sizeof(float)', 'N * 6 * sizeof(float)')
    tick = replace(tick, '(int)N) * 2 * (int)sizeof(float)', '(int)N) * 6 * (int)sizeof(float)')
    tick = replace(tick, 'target / (2 * (int)sizeof(float))', 'target / (6 * (int)sizeof(float))')
    tick = replace(tick, 'wav_header(r->wav,', 'surround_header(r,')
    tick = replace(tick, 'game_audio_mix(out,', 'mk8_mix_game(out,')
    text = replace(text, original, '\n\n'.join((original, helpers, frame, header, tick)))

    opening = function('static void renderer_open_output(')
    setup = opening[opening.index('    if (getenv("LARECOMP_AUDIO_GAIN"))'):]
    text = replace(text, opening, opening + '''

static void open_renderer(Renderer *r) {
    r->surround = mk8_try_surround(r);
    atomic_store(&mk8_active_channels, r->surround ? 6 : 2);
    if (!r->surround) {
        renderer_open_output(r);
        return;
    }
    away_init();
    if (getenv("LARECOMP_AUDIO_WAV")) {
        r->wav = fopen(getenv("LARECOMP_AUDIO_WAV"), "wb");
        if (r->wav) surround_header(r, 0);
    }
''' + setup)
    text = replace(text, '        renderer_open_output(r);\n        r->event',
                   '        open_renderer(r);\n        r->event')
    text = replace(text, 'NULL, renderer_tick, r);', 'NULL, r->surround ? surround_tick : renderer_tick, r);')
    text = replace(text, 'r->sample_count = p[1];', 'r->sample_count = p[1] > 4096 ? 4096 : p[1];')
    text = replace(text, 'RT_ON_RESET(audio_reset) {', 'RT_ON_RESET(audio_reset) {\n    atomic_store(&mk8_active_channels, 0);')
    text = replace(text, 'wav_header(r->wav, r->wav_bytes); fclose(r->wav);',
                   'if (r->surround) surround_header(r, r->wav_bytes); else wav_header(r->wav, r->wav_bytes); fclose(r->wav);')
    return replace(text, '= 2; resp_size(resp, 4); break;  // GetActiveChannelCount',
                   '= mk8_report_channels(); resp_size(resp, 4); break;  // GetActiveChannelCount')
