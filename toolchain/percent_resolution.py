"""Keep the 25%, 50% and 75% internal resolutions close to what they say (runtime only; nvn/output_scale.c).

The runtime rounds every render scale down to a multiple of 0.2. For the percentages that lost a large part of the
image: on a 1080p screen 75% drew at 60% and 50% at 40%, and at 1366x768 50% drew at 28% (384x216). They now go to the
nearest multiple of 0.1, a tie to the lower one. MK8's 1920x1080 image and its 1440x810 scene still scale to whole
pixels. Match display, Dynamic and the multiples keep the 0.2 step.
"""

OLD = '''        sx = fmax(0.2, floor(sx * 5.0 + 1e-6) / 5.0);
        sy = fmax(0.2, floor(sy * 5.0 + 1e-6) / 5.0);
'''
NEW = '''        if (mode == RES_Q75 || mode == RES_Q50 || mode == RES_Q25) {  // MK8 (toolchain/percent_resolution.py)
            sx = fmax(0.2, ceil(sx * 10.0 - 0.5 - 1e-6) / 10.0);
            sy = fmax(0.2, ceil(sy * 10.0 - 0.5 - 1e-6) / 10.0);
        } else {
            sx = fmax(0.2, floor(sx * 5.0 + 1e-6) / 5.0);
            sy = fmax(0.2, floor(sy * 5.0 + 1e-6) / 5.0);
        }
'''


def prepare(runtime):
    path = runtime/'nvn/output_scale.c'
    text = path.read_text(encoding='utf-8')
    if text.count(OLD) != 1:
        raise ValueError('Render scale rounding boundary changed')
    path.write_text(text.replace(OLD, NEW), encoding='utf-8')
