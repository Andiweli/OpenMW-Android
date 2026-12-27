#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the shadow filter without repeated work.

1. The slope of the receiver (divisions, square roots, smoothstep) was solved
   for every pixel, also for those outside the shadow map or beyond the shadow
   distance. Only the screen-space derivatives stay in front of the branches,
   where GLSL ES needs them; the slope is solved for pixels inside the map.
2. Every tap rebuilt the depth of both receiver planes. They are planes, so the
   depth at a neighbouring texel is the depth at the centre plus one step per
   column and row.

Number, position and weight of the taps, the depth bias and the limits of the
correction are unchanged. The two #defines that the launcher rewrites and all
strings that it and build.gradle look for stay in the file.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-shadow-filter-steps.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SHADOW_FILTER_STEPS"
UNIT = "@shadow_texture_unit_index"
IND = " " * 20


def tap(x, y):
    return f"texture2D(shadowTexture{UNIT}, shadowUv + shadowTexel * vec2({x:.1f}, {y:.1f})).r"


def rows(kind, offsets):
    text = ""
    for i, y in enumerate(offsets):
        text += f"{IND}{kind} depths{i} = {kind}(" + f",\n{IND}    ".join(tap(x, y) for x in offsets) + ");\n"
    for plane in ("stable", "geometric"):
        text += (f"{IND}{kind} {plane}Row = {kind}(receiverDepth + dot({plane}Step, anchorOffset))\n"
                 f"{IND}    + {plane}Step.x * {kind}({', '.join(f'{x:.1f}' for x in offsets)});\n")
    return text


def lit(row, y):
    step = f" {'-' if y < 0 else '+'} {{0}}Step.y * {abs(y):.1f}" if y else ""
    stable, geometric = (f"{plane}Row" + step.format(plane) for plane in ("stable", "geometric"))
    return f"openmwAndroidLitTexels({stable}, {geometric}, depths{row})"


def total(terms, weights):
    return f"{IND}float pcfShadow = dot(" + f"\n{IND}    + ".join(terms) + f", {weights});\n"


LOW = (f"{IND}vec4 depths = vec4(" + f",\n{IND}    ".join(tap(x, y) for y in (-0.5, 0.5) for x in (-0.5, 0.5)) + ");\n"
       + "".join(f"{IND}vec4 {p}Depths = vec4(receiverDepth + dot({p}Step, anchorOffset))\n"
                 f"{IND}    + {p}Step.x * vec4(-0.5, 0.5, -0.5, 0.5) + {p}Step.y * vec4(-0.5, -0.5, 0.5, 0.5);\n"
                 for p in ("stable", "geometric"))
       + total(["openmwAndroidLitTexels(stableDepths, geometricDepths, depths)"], "vec4(1.0)"))
MEDIUM = rows("vec3", (-1, 0, 1)) + total([lit(0, -1), lit(1, 0), lit(2, 1)], "vec3(1.0)")
HIGH = rows("vec4", (-1.5, -0.5, 0.5, 1.5)) + total(
    [lit(0, -1.5), "3.0 * " + lit(1, -0.5), "3.0 * " + lit(2, 0.5), lit(3, 1.5)], "vec4(1.0, 3.0, 3.0, 1.0)")
CUBIC = rows("vec4", (-1, 0, 1, 2)) + total(
    [f"w{i}.y * {lit(i, i - 1)}" for i in range(4)], "vec4(w0.x, w1.x, w2.x, w3.x)")

LIT_TEXELS = "".join(f"""
// openmwAndroidConservativeReceiverDepthV6 plus the depth test for several texels.
{kind} openmwAndroidLitTexels({kind} stableDepths, {kind} geometricDepths, {kind} texelDepths)
{{
    stableDepths = clamp(stableDepths, 0.0, 1.0);
    geometricDepths = clamp(geometricDepths, 0.0, 1.0);
    return step(max(stableDepths - clamp(stableDepths - geometricDepths, 0.0, 0.0030), 0.0), texelDepths);
}}
""" for kind in ("vec3", "vec4"))

EDITS = [
    ("vec2 openmwAndroidGeometricReceiverPlaneSlopeV6(vec3 shadowXYZ, vec2 stableSlope)\n{\n"
     "    // Evaluate before distance/cascade branches. Normalize each derivative by\n",
     f"// {MARKER}: dx and dy are the screen-space derivatives of shadowXYZ.\n"
     "vec2 openmwAndroidGeometricReceiverPlaneSlopeV6(vec3 dx, vec3 dy, vec2 stableSlope)\n{\n"
     "    // Normalize each derivative by\n"),
    ("    vec3 dx = dFdx(shadowXYZ);\n    vec3 dy = dFdy(shadowXYZ);\n", ""),
    ("    return max(stableDepth - oneSidedRelief, 0.0);\n}\n",
     "    return max(stableDepth - oneSidedRelief, 0.0);\n}\n" + LIT_TEXELS),
    (f"        vec2 receiverGeometry{UNIT} = openmwAndroidGeometricReceiverPlaneSlopeV6(\n"
     f"            receiverXYZ{UNIT}, shadowReceiverPlaneSlope{UNIT});\n",
     f"        vec3 receiverDx{UNIT} = dFdx(receiverXYZ{UNIT});\n"
     f"        vec3 receiverDy{UNIT} = dFdy(receiverXYZ{UNIT});\n"),
    (f"            vec2 geometricReceiverPlaneSlope = receiverGeometry{UNIT};\n", ""),
    (f"{IND}receiverDepth = max(receiverDepth - receiverSlopeBias, 0.0);\n",
     f"{IND}receiverDepth = max(receiverDepth - receiverSlopeBias, 0.0);\n"
     f"{IND}vec2 geometricReceiverPlaneSlope = openmwAndroidGeometricReceiverPlaneSlopeV6(\n"
     f"{IND}    receiverDx{UNIT}, receiverDy{UNIT}, receiverPlaneSlope);\n"
     f"{IND}vec2 stableStep = receiverPlaneSlope * shadowTexel;\n"
     f"{IND}vec2 geometricStep = geometricReceiverPlaneSlope * shadowTexel;\n"),
]
ANCHOR = f"{IND}float anchorReceiverDepth = "
SUM = f"{IND}float pcfShadow = 0.0;\n"
# (start of the quality level, start of the replaced taps, new taps, end of the replaced taps)
LEVELS = [
    ("#elif OPENMW_ANDROID_SHADOW_PCF_LEVEL == 1\n", ANCHOR, LOW, "pcfShadow * 0.25"),
    ("#elif OPENMW_ANDROID_SHADOW_PCF_LEVEL == 2\n", ANCHOR, MEDIUM, "pcfShadow * (1.0 / 9.0)"),
    ("#elif OPENMW_ANDROID_SHADOW_PCF_LEVEL == 3\n", ANCHOR, HIGH, "pcfShadow * (1.0 / 64.0)"),
    (f"#else\n{IND}// OPENMW_ANDROID_052_CONTINUOUS_TENT_PCF_V1\n", SUM, CUBIC, "pcfShadow * (1.0 / 81.0)"),
]

path = Path(sys.argv[1]) / "files/shaders/compatibility/shadows_fragment.glsl"
if not path.is_file():
    raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("The shadow filter steps are already applied.")
    raise SystemExit(0)


def once(anchor):
    if text.count(anchor) != 1:
        raise SystemExit(f"{path.name}: expected exactly one anchor, found {text.count(anchor)}: {anchor[:60]!r}")
    return text.index(anchor)


for old, new in EDITS:
    once(old)
    text = text.replace(old, new, 1)
for level, start, new, end in LEVELS:
    last = once(f"{IND}shadowing = min({end}, shadowing);\n")
    first = text.find(start, once(level), last)
    if first < 0 or "\n#e" in text[first:last]:
        raise SystemExit(f"{path.name}: unexpected taps in {level.strip()[:60]!r}")
    text = text[:first] + new + text[last:]

path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Applied the shadow filter steps.")
