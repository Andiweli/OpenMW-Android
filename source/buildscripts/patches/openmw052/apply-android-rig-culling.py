#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: actor parts outside the view are neither skinned nor drawn.

An actor is tested against the view with one sphere. If the sphere touches the
view, all of its 10 to 20 skinned parts were skinned and drawn, because their
geometry is not tested on its own. Each part now uses the bounding box that the
engine already computes from the bones in every frame, like any other drawable.

The box is built from spheres that the model file states for its bones. A model
whose spheres do not contain its vertices, or that lacks a bone, is drawn whole
as before.

OPENMW_ANDROID_RIG_CULLING=0 switches this off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-rig-culling.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_RIG_CULLING"
EDITS = {
    "components/sceneutil/riggeometry.hpp": [
        ("""#include <memory>
""", """#include <memory>
#include <optional>
"""),
        ("""            std::string mRootBone;
        };
""", """            std::string mRootBone;
            std::optional<bool> mBoundsContainVertices; // OPENMW_ANDROID_052_RIG_CULLING
        };
"""),
        ("""        bool mBoundsFirstFrame{ true };
""", """        bool mBoundsFirstFrame{ true };
        bool mCullByBounds{ false };
        unsigned int mBoundsFrameNumber{ 0 };
"""),
        ("""        bool initFromParentSkeleton(osg::NodeVisitor* nv);
""", """        bool initFromParentSkeleton(osg::NodeVisitor* nv);

        bool boundsContainVertices() const;
"""),
    ],
    "components/sceneutil/riggeometry.cpp": [
        ("""#include <osg/MatrixTransform>
""", """#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <string_view>

#include <osg/MatrixTransform>
"""),
        ("""                Log(Debug::Error) << "Error: RigGeometry did not find bone " << info.mName;
        }

        return true;
    }
""", """                Log(Debug::Error) << "Error: RigGeometry did not find bone " << info.mName;
        }

        // OPENMW_ANDROID_052_RIG_CULLING
        static const char* const value = std::getenv("OPENMW_ANDROID_RIG_CULLING");
        static const bool enabled = value == nullptr || std::string_view(value) != "0";
        if (enabled && !mData->mBoundsContainVertices)
        {
            mData->mBoundsContainVertices = boundsContainVertices();
            if (!*mData->mBoundsContainVertices)
                Log(Debug::Verbose) << "Bone bounds do not contain the vertices of " << getName();
        }
        const bool hasAllBones = std::find(mNodes.begin(), mNodes.end(), nullptr) == mNodes.end();
        mCullByBounds = enabled && hasAllBones && *mData->mBoundsContainVertices;

        return true;
    }

    // A skinned vertex is a weighted mean of its positions in the spaces of its bones. It lies in the box around
    // the bone spheres if each of these positions lies in the sphere of its bone.
    bool RigGeometry::boundsContainVertices() const
    {
        const osg::Vec3Array& vertices = *static_cast<const osg::Vec3Array*>(mSourceGeometry->getVertexArray());
        std::size_t numCovered = 0;
        for (const auto& [influences, indices] : mData->mInfluences)
        {
            float sum = 0.f;
            for (const auto& [index, weight] : influences)
            {
                const BoneInfo& bone = mData->mBones[index];
                if (weight < 0.f || !bone.mBoundSphere.valid())
                    return false;
                sum += weight;
                const float radius = bone.mBoundSphere.radius() * 1.01f + 0.1f;
                for (const unsigned short vertex : indices)
                    if (!((bone.mInvBindMatrix.preMult(vertices[vertex]) - bone.mBoundSphere.center()).length2()
                            <= radius * radius))
                        return false;
            }
            if (!(std::abs(sum - 1.f) <= 0.01f))
                return false;
            numCovered += indices.size();
        }
        return numCovered == vertices.size();
    }
"""),
        ("""        if (mLastFrameNumber == traversalNumber || (mLastFrameNumber != 0 && !mSkeleton->getActive()))
""", """        // A part that was outside the view when its skeleton stopped still has an older pose.
        if (mLastFrameNumber == traversalNumber
            || (mLastFrameNumber != 0 && !mSkeleton->getActive() && mLastFrameNumber >= mBoundsFrameNumber))
"""),
        ("""        mBoundsFirstFrame = false;
""", """        mBoundsFirstFrame = false;
        mBoundsFrameNumber = nv->getTraversalNumber();
"""),
        ("""            if (stateset)
                cv->pushStateSet(stateset);

            cull(&nv);
""", """            // The box is only valid in the frame it was updated in.
            if (mCullByBounds && mBoundsFrameNumber == nv.getTraversalNumber())
            {
                // Vertices may lie a little outside the spheres of the bones.
                const osg::Vec3f margin(2.f, 2.f, 2.f);
                if (cv->isCulled(osg::BoundingBox(_boundingBox._min - margin, _boundingBox._max + margin)))
                {
                    nv.popFromNodePath();
                    return;
                }
            }
            if (stateset)
                cv->pushStateSet(stateset);

            cull(&nv);
"""),
    ],
}

root = Path(sys.argv[1])
results = {}
applied = 0
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f"{name}: marker missing after the edit")
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied and results:
    raise SystemExit("Culling of actor parts: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Culling of actor parts: " + ("applied" if results else "already applied"))
