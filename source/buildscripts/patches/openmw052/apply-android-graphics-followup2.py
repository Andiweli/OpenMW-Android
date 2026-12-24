#!/usr/bin/env python3
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit('usage: apply-android-graphics-followup2.py <openmw-source-dir>')

root = Path(sys.argv[1])
display = root / 'components' / 'misc' / 'display.cpp'

ASPECT_MARKER = 'OPENMW_ANDROID_052_COMMON_ASPECT_RATIO'

for path in (display,):
    if not path.is_file():
        raise SystemExit(f'missing expected OpenMW 0.52 source file: {path}')

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f'{label}: expected exactly one anchor, found {count}')
    return text.replace(old, new, 1)

# ---------------------------------------------------------------------------
# Resolution aspect label:
# OpenMW reports the exact reduced fraction. 854x480 => 427:240 even though it
# is the conventional integer approximation of 16:9 used for 480p. OpenMW
# already has several hand-written "usually referred as" corrections. Extend
# that idea on Android by snapping only close matches (<= 1%) to common ratios.
# ---------------------------------------------------------------------------
text = display.read_text(encoding='utf-8').replace('\r\n', '\n')

if ASPECT_MARKER not in text:
    text = replace_once(
        text,
        '''        else
        {
            // everything between 21:9 and 22:9
            // is usually referred as 21:9
            float ratio = static_cast<float>(xaspect) / yaspect;
            if (ratio >= 21 / 9.f && ratio < 22 / 9.f)
            {
                xaspect = 21;
                yaspect = 9;
            }
        }
''',
        '''        else
        {
            float ratio = static_cast<float>(xaspect) / yaspect;

#ifdef ANDROID
            // OPENMW_ANDROID_052_COMMON_ASPECT_RATIO
            // Logical Android render sizes may use integer approximations of
            // standard video modes, e.g. 854x480 is 427:240 mathematically but
            // conventionally represents 16:9. Snap only very close matches so
            // genuinely unusual aspect ratios keep their exact reduced value.
            struct CommonAspect
            {
                int x;
                int y;
            };
            static constexpr CommonAspect commonAspects[] = {
                { 5, 4 },
                { 4, 3 },
                { 3, 2 },
                { 16, 10 },
                { 16, 9 },
                { 18, 9 },
                { 19, 9 },
                { 20, 9 },
                { 21, 9 },
                { 32, 9 },
            };

            const CommonAspect* bestAspect = nullptr;
            float bestRelativeError = 0.01f;
            for (const CommonAspect& candidate : commonAspects)
            {
                const float candidateRatio = static_cast<float>(candidate.x) / candidate.y;
                const float relativeError = ratio > candidateRatio
                    ? (ratio - candidateRatio) / candidateRatio
                    : (candidateRatio - ratio) / candidateRatio;
                if (relativeError < bestRelativeError)
                {
                    bestRelativeError = relativeError;
                    bestAspect = &candidate;
                }
            }

            if (bestAspect)
            {
                xaspect = bestAspect->x;
                yaspect = bestAspect->y;
            }
            else
#endif
            {
                // everything between 21:9 and 22:9
                // is usually referred as 21:9
                if (ratio >= 21 / 9.f && ratio < 22 / 9.f)
                {
                    xaspect = 21;
                    yaspect = 9;
                }
            }
        }
''',
        'display.cpp/common Android aspect-ratio approximation',
    )
    print('Added conventional aspect-ratio approximation for Android logical render sizes.')
else:
    print('Android common aspect-ratio approximation is already applied.')

display.write_text(text, encoding='utf-8', newline='\n')

for path, marker in ((display, ASPECT_MARKER),):
    if marker not in path.read_text(encoding='utf-8'):
        raise SystemExit(f'{path}: expected marker {marker} is missing')

print('OpenMW 0.52 Android graphics follow-up 2: READY')
