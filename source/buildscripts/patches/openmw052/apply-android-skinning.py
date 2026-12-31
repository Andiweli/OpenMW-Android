#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: skinning of actors with four floats at a time (arm64).

The CPU moves every vertex of every actor in view. The compiler works on x, y
and z separately there, and each group of vertices has its weights and its
vertex numbers in two memory blocks of its own. On arm64 the loop now uses
vector instructions, and the lists lie once more in three contiguous arrays.

The operations and their order are the same, so the vertices are bit for bit the
same. Other architectures keep the loop of OpenMW.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-skinning.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SKINNING"
EDITS = {
    "components/sceneutil/riggeometry.hpp": [
        ("""#include <memory>
""", """#include <cstdint>
#include <memory>
"""),
        ("""            std::vector<std::pair<BoneWeights, VertexList>> mInfluences;
""", """            std::vector<std::pair<BoneWeights, VertexList>> mInfluences;
#if defined(__aarch64__)
            // OPENMW_ANDROID_052_SKINNING
            // mInfluences in contiguous memory: ends of the groups, weights and vertices
            std::vector<std::pair<std::uint32_t, std::uint32_t>> mGroupEnds;
            std::vector<std::pair<std::uint32_t, float>> mWeights;
            VertexList mVertices;
#endif
"""),
    ],
    "components/sceneutil/riggeometry.cpp": [
        ("""#include "skeleton.hpp"
#include "util.hpp"

namespace SceneUtil
{
""", """#include "skeleton.hpp"
#include "util.hpp"

#if defined(__aarch64__)
#include <arm_neon.h>
#endif

namespace SceneUtil
{
#if defined(__aarch64__)
    namespace
    {
        // Vec3Array has no padding: neither function may touch a fourth float.
        inline float32x4_t load3(const float* p)
        {
            return vld1q_lane_f32(p + 2, vcombine_f32(vld1_f32(p), vdup_n_f32(0.f)), 2);
        }

        inline void store3(float* p, float32x4_t v)
        {
            vst1_f32(p, vget_low_f32(v));
            vst1q_lane_f32(p + 2, v, 2);
        }

        // Rounds like Matrixf::transform3x3, where the compiler fuses the same multiplications and additions.
        inline float32x4_t rotate(const float32x4_t (&mat)[4], float32x4_t v)
        {
            return vfmaq_laneq_f32(vfmaq_laneq_f32(vmulq_laneq_f32(mat[1], v, 1), mat[0], v, 0), mat[2], v, 2);
        }
    }
#endif
"""),
        ("""        for (const auto& [influences, vertices] : mData->mInfluences)
        {
            osg::Matrixf resultMat(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1);
""", """#if defined(__aarch64__)
        // OPENMW_ANDROID_052_SKINNING: the same as the loop below. A missing bone adds nothing.
        for (std::size_t i = 0; i < mNodes.size(); ++i)
            if (mNodes[i] == nullptr)
                std::fill(boneMatrices[i].ptr(), boneMatrices[i].ptr() + 16, 0.f);

        const osg::Vec3f* const positionsIn = positionSrc->asVector().data();
        const osg::Vec3f* const normalsIn = normalDst ? normalSrc->asVector().data() : nullptr;
        const osg::Vec4f* const tangentsIn = tangentDst ? tangentSrc->asVector().data() : nullptr;
        osg::Vec3f* const positionsOut = positionDst->asVector().data();
        osg::Vec3f* const normalsOut = normalDst ? normalDst->asVector().data() : nullptr;
        osg::Vec4f* const tangentsOut = tangentDst ? tangentDst->asVector().data() : nullptr;
        const std::pair<std::uint32_t, float>* const weights = mData->mWeights.data();
        const unsigned short* const vertices = mData->mVertices.data();
        const osg::Matrixf* const bones = boneMatrices.data();

        osg::Matrixf resultMat;
        std::size_t weightIndex = 0;
        std::size_t vertexIndex = 0;
        for (const auto [weightsEnd, verticesEnd] : mData->mGroupEnds)
        {
            float32x4_t mat[4] = {};
            for (; weightIndex != weightsEnd; ++weightIndex)
            {
                const auto [index, weight] = weights[weightIndex];
                const float* const boneMat = bones[index].ptr();
                for (int i = 0; i < 4; ++i)
                    mat[i] = vfmaq_n_f32(mat[i], vld1q_f32(boneMat + 4 * i), weight);
            }

            for (int i = 0; i < 4; ++i)
                vst1q_f32(resultMat.ptr() + 4 * i, vsetq_lane_f32(i == 3 ? 1.f : 0.f, mat[i], 3));
            resultMat *= transform;
            for (int i = 0; i < 4; ++i)
                mat[i] = vld1q_f32(resultMat.ptr() + 4 * i);

            for (; vertexIndex != verticesEnd; ++vertexIndex)
            {
                const std::size_t vertex = vertices[vertexIndex];
                // The last column is always 0, 0, 0, 1, which makes the division in Matrixf::preMult a no-op.
                store3(positionsOut[vertex].ptr(),
                    vaddq_f32(rotate(mat, load3(positionsIn[vertex].ptr())), mat[3]));
                if (normalsOut)
                    store3(normalsOut[vertex].ptr(), rotate(mat, load3(normalsIn[vertex].ptr())));
                if (tangentsOut)
                {
                    const float32x4_t tangent = vld1q_f32(tangentsIn[vertex].ptr());
                    vst1q_f32(tangentsOut[vertex].ptr(), vcopyq_laneq_f32(rotate(mat, tangent), 3, tangent, 3));
                }
            }
        }
#else
        for (const auto& [influences, vertices] : mData->mInfluences)
        {
            osg::Matrixf resultMat(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1);
"""),
        ("""                    (*tangentDst)[vertex] = osg::Vec4f(transformedTangent, srcTangent.w());
                }
            }
        }
""", """                    (*tangentDst)[vertex] = osg::Vec4f(transformedTangent, srcTangent.w());
                }
            }
        }
#endif
"""),
        ("""        mData->mInfluences.assign(influencesToVertices.begin(), influencesToVertices.end());
""", """        mData->mInfluences.assign(influencesToVertices.begin(), influencesToVertices.end());

#if defined(__aarch64__)
        mData->mGroupEnds.clear();
        mData->mWeights.clear();
        mData->mVertices.clear();
        for (const auto& [weights, vertices] : mData->mInfluences)
        {
            for (const auto& [index, weight] : weights)
                mData->mWeights.emplace_back(static_cast<std::uint32_t>(index), weight);
            mData->mVertices.insert(mData->mVertices.end(), vertices.begin(), vertices.end());
            mData->mGroupEnds.emplace_back(static_cast<std::uint32_t>(mData->mWeights.size()),
                static_cast<std::uint32_t>(mData->mVertices.size()));
        }
#endif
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
    raise SystemExit("Faster skinning: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Faster skinning: " + ("applied" if results else "already applied"))
