#!/usr/bin/env python3
"""OpenMW-Android 0.51.0-23: sun-occlusion ray without terrain rebuilds.

The 20 Hz sun-visibility ray of the unified optics technique (patch 50) goes
through the OSG scene graph. Terrain::QuadTreeWorld picks the terrain, object
paging and groundcover chunks for an intersection visitor from the visitor's
eye point, and osgUtil leaves that at the world origin. After every exterior
cell grid change the ray therefore rebuilt a second, origin-centred chunk set
on the main thread (measured on the Retroid Pocket Flip 2: 335-367 ms frames
at about half of all cell borders, plus Ghostgate fence meshes being loaded
while walking through the West Gash).

The ray now uses the camera position as its eye point, so it reuses the view
and chunks the camera draws anyway. The previous eye point is restored after
the ray, so other castRay() users keep upstream behaviour.

Run after apply-android-performance-0522.py.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-sun-ray-view-0523.py <openmw-source-dir>")

root = Path(sys.argv[1])
rendering = root / "apps" / "openmw" / "mwrender" / "renderingmanager.cpp"

MARKER = "OPENMW_ANDROID_0523_SUN_RAY_VIEW"

if not rendering.is_file():
    raise SystemExit(f"missing expected OpenMW 0.51 source file: {rendering}")


def replace_once(text, anchor, replacement, what):
    count = text.count(anchor)
    if count != 1:
        raise SystemExit(f"{what}: expected exactly one match, found {count}")
    return text.replace(anchor, replacement, 1)


raw = rendering.read_text(encoding="utf-8")
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n")

if MARKER in text:
    print("Sun-ray eye point fix is already applied.")
    sys.exit(0)

if "OPENMW_ANDROID_0522_PERFORMANCE" not in text:
    raise SystemExit("apply-android-performance-0522.py must be applied first")

text = replace_once(
    text,
    """            else
                sunBlocked = castRay(origin, dest, true, false).mHit;
""",
    """            else
            {
                // OPENMW_ANDROID_0523_SUN_RAY_VIEW
                // QuadTreeWorld chooses terrain/object-paging/groundcover chunks for an
                // intersection visitor from its eye point, which osgUtil leaves at the
                // world origin. After each cell grid change that rebuilt a second,
                // origin-centred chunk set on the main thread (~350 ms hitches). Use the
                // camera position so the ray reuses the chunks the camera draws anyway.
                osg::ref_ptr<osgUtil::LineSegmentIntersector> eyeProbe(
                    new osgUtil::LineSegmentIntersector(osgUtil::Intersector::MODEL, origin, dest));
                osg::ref_ptr<osgUtil::IntersectionVisitor> rayVisitor
                    = getIntersectionVisitor(eyeProbe, true, false);
                const osg::Vec3 savedEyePoint = rayVisitor->getReferenceEyePoint();
                const osgUtil::Intersector::CoordinateFrame savedEyeFrame
                    = rayVisitor->getReferenceEyePointCoordinateFrame();
                rayVisitor->setReferenceEyePoint(osg::Vec3(static_cast<float>(cameraPos.x()),
                    static_cast<float>(cameraPos.y()), static_cast<float>(cameraPos.z())));
                rayVisitor->setReferenceEyePointCoordinateFrame(osgUtil::Intersector::MODEL);
                sunBlocked = castRay(origin, dest, true, false).mHit;
                rayVisitor->setReferenceEyePoint(savedEyePoint);
                rayVisitor->setReferenceEyePointCoordinateFrame(savedEyeFrame);
            }
""",
    "sun-ray eye point",
)

if crlf:
    text = text.replace("\n", "\r\n")
rendering.write_text(text, encoding="utf-8", newline="")

check = rendering.read_text(encoding="utf-8")
for needle in (MARKER, "setReferenceEyePointCoordinateFrame(osgUtil::Intersector::MODEL)",
               "rayVisitor->setReferenceEyePoint(savedEyePoint)"):
    if needle not in check:
        raise SystemExit(f"verification failed: {needle!r} missing")
print("Sun-ray eye point fix applied.")
