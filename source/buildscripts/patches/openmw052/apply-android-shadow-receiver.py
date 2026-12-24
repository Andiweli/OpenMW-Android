#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the released GLES2 shadow receiver.

The runtime baseline brings the first Android shadow receiver. The released
0.51.0 versions replaced it with the grazing-angle and cubic PCF version, which
existed only as an edited file inside the app assets. shadows_vertex.glsl and
shadows_fragment.glsl did not change between OpenMW 0.51.0 and 0.52.0, so the
released pair is installed here as a whole and the source tree, the build tree
and the app assets stay identical.

The launcher rewrites OPENMW_ANDROID_SHADOW_PCF_LEVEL and
OPENMW_ANDROID_SHADOW_MAP_RESOLUTION before every start.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit('usage: apply-android-shadow-receiver.py <openmw-source-dir>')

source = Path(__file__).resolve().parent / 'shaders'
target = Path(sys.argv[1]) / 'files' / 'shaders' / 'compatibility'
REQUIRED = {
    'shadows_vertex.glsl': 'OPENMW_ANDROID_052_GRAZING_SHADOW_FIX_V3',
    'shadows_fragment.glsl': 'OPENMW_ANDROID_052_GRAZING_SHADOW_FIX_V6',
}

for name, marker in REQUIRED.items():
    final = (source / name).read_text(encoding='utf-8').replace('\r\n', '\n')
    if marker not in final:
        raise SystemExit(f'{source / name}: not the released shadow receiver')
    path = target / name
    if not path.is_file():
        raise SystemExit(f'missing expected OpenMW 0.52 shader: {path}')
    current = path.read_text(encoding='utf-8').replace('\r\n', '\n')
    if current == final:
        print(f'{name}: already the released shadow receiver')
        continue
    # Only the runtime baseline may have changed the file before.
    if 'shadow_texture_unit_index' not in current or 'GRAZING_SHADOW_FIX_V3' in current:
        raise SystemExit(f'{name}: unexpected contents, restore the OpenMW 0.52 source first')
    path.write_text(final, encoding='utf-8', newline='\n')
    print(f'{name}: installed the released shadow receiver')

print('OpenMW 0.52 Android shadow receiver: READY')
