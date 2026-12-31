#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the shadow filter does less arithmetic for the same result.

Shader only, for the shadow qualities Low to Very High. The comparisons stay the same:
1. The sun map is orthographic, so w is 1 and the division by it is left out.
2. The receiver slope is solved from the derivatives as they are. Scaling both
   first changes neither the slope nor the conditioning.
3. For each texel max(min(geometric, stable), stable - 0.0030) replaces a chain
   of clamps that gives the same depth.

Edits the code of apply-android-shadow-filter-steps.py, so it must come after it.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-shadow-filter-math.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SHADOW_FILTER_MATH"


def lit_texels(size):
    head = f"""vec{size} openmwAndroidLitTexels(vec{size} stableDepths, vec{size} geometricDepths, vec{size} texelDepths)
{{
"""
    return head + """    stableDepths = clamp(stableDepths, 0.0, 1.0);
    geometricDepths = clamp(geometricDepths, 0.0, 1.0);
    return step(max(stableDepths - clamp(stableDepths - geometricDepths, 0.0, 0.0030), 0.0), texelDepths);
""", head + f"""    // Depths below 0 need no clamp, every texel is lit there.
    stableDepths = min(stableDepths, vec{size}(1.0));
    return step(max(min(geometricDepths, stableDepths), stableDepths - vec{size}(0.0030)), texelDepths);
"""


EDITS = (
    ("""    // Normalize each derivative by
    // its largest UV component before solving: an absolute determinant cutoff
    // wrongly rejects valid small triangles and distant receivers.
    float scaleX = max(abs(dx.x), abs(dx.y));
    float scaleY = max(abs(dy.x), abs(dy.y));
    dx /= max(scaleX, 1e-20);
    dy /= max(scaleY, 1e-20);
    float determinant = dx.x * dy.y - dy.x * dx.y;
    float conditioning = abs(determinant) / max(length(dx.xy) * length(dy.xy), 1e-10);
    if (scaleX < 1e-20 || scaleY < 1e-20 || conditioning <= 0.0001)
        return stableSlope;
""", f"""    // {MARKER}
    // The conditioning is relative to both lengths: an absolute determinant
    // cutoff wrongly rejects valid small triangles and distant receivers.
    float determinant = dx.x * dy.y - dy.x * dx.y;
    float conditioning = abs(determinant) * inversesqrt(max(dot(dx.xy, dx.xy) * dot(dy.xy, dy.xy), 1e-36));
    if (!(conditioning > 0.0001))
        return stableSlope;
"""),
    lit_texels(3),
    lit_texels(4),
    ("""        float receiverW@shadow_texture_unit_index = shadowSpaceCoords@shadow_texture_unit_index.w;
        vec3 receiverXYZ@shadow_texture_unit_index = shadowSpaceCoords@shadow_texture_unit_index.xyz /
            (abs(receiverW@shadow_texture_unit_index) > 1e-6 ? receiverW@shadow_texture_unit_index : 1e-6);
""", """#if @perspectiveShadowMaps
        float receiverW@shadow_texture_unit_index = shadowSpaceCoords@shadow_texture_unit_index.w;
        vec3 receiverXYZ@shadow_texture_unit_index = shadowSpaceCoords@shadow_texture_unit_index.xyz /
            (abs(receiverW@shadow_texture_unit_index) > 1e-6 ? receiverW@shadow_texture_unit_index : 1e-6);
#else
        vec3 receiverXYZ@shadow_texture_unit_index = shadowSpaceCoords@shadow_texture_unit_index.xyz;
#endif
"""),
)

path = Path(sys.argv[1]) / "files/shaders/compatibility/shadows_fragment.glsl"
if not path.is_file():
    raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("Shadow filter arithmetic: already applied")
    raise SystemExit(0)
for old, new in EDITS:
    if text.count(old) != 1:
        raise SystemExit(f"{path.name}: expected exactly one anchor, found {text.count(old)}: {old.strip()[:70]}")
    text = text.replace(old, new, 1)
path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Shadow filter arithmetic: applied")
