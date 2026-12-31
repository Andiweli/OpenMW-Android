#ifndef OPENMW_COMPONENTS_SCENEUTIL_TRIANGLEORDER_H
#define OPENMW_COMPONENTS_SCENEUTIL_TRIANGLEORDER_H

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <limits>
#include <span>
#include <string_view>
#include <vector>

namespace SceneUtil
{
    // OPENMW_ANDROID_052_TRIANGLE_ORDER
    /// Orders the triangles of a list so that the GPU reuses more of the vertices it has just shaded.
    class TriangleOrder
    {
    public:
        static bool isEnabled()
        {
            static const char* const value = std::getenv("OPENMW_ANDROID_TRIANGLE_ORDER");
            static const bool enabled = value == nullptr || std::string_view(value) != "0";
            return enabled;
        }

        /// The positions are x, y, z by vertex number. Returns false if the list stays as it is.
        bool apply(std::span<std::uint16_t> indices, std::span<const float> positions)
        {
            if (indices.size() < 6 || indices.size() > sMaxTriangles * 3 || indices.size() % 3 != 0)
                return false;

            const auto [min, max] = std::minmax_element(indices.begin(), indices.end());
            if (*max * std::size_t{ 3 } + 2 >= positions.size())
                return false;
            mFirstVertex = *min;
            mNumVertices = *max - *min + 1u;
            sort(indices);
            mResult.clear();
            for (const std::uint32_t triangle : mOrder)
                mResult.insert(mResult.end(), &indices[triangle * 3], &indices[triangle * 3] + 3);

            if (countRuns(mResult) * 10 > countRuns(indices) * 9 || swapsOverlapping(indices, positions))
                return false;
            std::copy(mResult.begin(), mResult.end(), indices.begin());
            return true;
        }

    private:
        static constexpr std::uint32_t sCacheSize = 16;
        /// Keeps the time for one shape below about 60 ms on a slow phone.
        static constexpr std::size_t sMaxTriangles = 4096;
        static constexpr std::uint32_t sNone = std::numeric_limits<std::uint32_t>::max();
        /// Triangles this close may get the same depth far away, and then the later one is seen.
        static constexpr float sMaxDistance = 2.f;
        /// Back to back only one of them is seen, but a ray hits both.
        static constexpr float sMaxBackDistance = 0.01f;
        static constexpr float sMinCosine = 0.999f;
        /// On average per triangle.
        static constexpr std::uint32_t sMaxComparisons = 256;
        static constexpr float sMaxCoordinate = 1e6f;

        struct Vec3
        {
            float x, y, z;

            Vec3 operator-(const Vec3& other) const { return { x - other.x, y - other.y, z - other.z }; }
            float operator*(const Vec3& other) const { return x * other.x + y * other.y + z * other.z; }
            Vec3 operator^(const Vec3& other) const
            {
                return { y * other.z - z * other.y, z * other.x - x * other.z, x * other.y - y * other.x };
            }
        };

        struct Box
        {
            float mMin[3];
            float mMax[3];
            Vec3 mNormal;
            std::uint32_t mTriangle;
            std::uint32_t mRank;
        };

        std::uint32_t mFirstVertex = 0;
        std::uint32_t mNumVertices = 0;
        std::vector<std::uint32_t> mBegin;
        std::vector<std::uint32_t> mTriangles;
        std::vector<std::uint32_t> mLeft;
        std::vector<std::uint32_t> mTime;
        std::vector<std::uint32_t> mRecent;
        std::vector<std::uint8_t> mDone;
        std::vector<std::uint32_t> mOrder;
        std::vector<std::uint16_t> mResult;
        std::vector<Box> mBoxes;

        std::uint32_t countRuns(std::span<const std::uint16_t> indices)
        {
            mTime.assign(mNumVertices, 0);
            std::uint32_t runs = 0;
            for (const std::uint16_t index : indices)
            {
                std::uint32_t& last = mTime[index - mFirstVertex];
                if (last == 0 || runs - last >= sCacheSize)
                    last = ++runs;
            }
            return runs;
        }

        /// Tipsify: Sander, Nehab, Barczak, Fast Triangle Reordering for Vertex Locality and Reduced Overdraw, 2007
        void sort(std::span<const std::uint16_t> indices)
        {
            const std::uint32_t numIndices = static_cast<std::uint32_t>(indices.size());
            mLeft.assign(mNumVertices, 0);
            for (const std::uint16_t index : indices)
                ++mLeft[index - mFirstVertex];
            mBegin.resize(mNumVertices + 1);
            std::uint32_t sum = 0;
            for (std::uint32_t i = 0; i < mNumVertices; ++i)
            {
                sum += mLeft[i];
                mBegin[i] = sum;
            }
            mBegin[mNumVertices] = sum;
            mTriangles.resize(numIndices);
            for (std::uint32_t i = numIndices; i-- > 0;)
                mTriangles[--mBegin[indices[i] - mFirstVertex]] = i / 3;

            mTime.assign(mNumVertices, 0);
            mDone.assign(numIndices / 3, 0);
            mRecent.clear();
            mOrder.clear();
            std::uint32_t time = sCacheSize + 1;
            std::uint32_t cursor = 0;
            std::uint32_t fan = indices[0] - mFirstVertex;
            while (fan != sNone)
            {
                const std::size_t firstCandidate = mRecent.size();
                for (std::uint32_t i = mBegin[fan]; i < mBegin[fan + 1]; ++i)
                {
                    const std::uint32_t triangle = mTriangles[i];
                    if (mDone[triangle])
                        continue;
                    mDone[triangle] = 1;
                    mOrder.push_back(triangle);
                    for (std::uint32_t k = 0; k < 3; ++k)
                    {
                        const std::uint32_t vertex = indices[triangle * 3 + k] - mFirstVertex;
                        mRecent.push_back(vertex);
                        --mLeft[vertex];
                        if (time - mTime[vertex] > sCacheSize)
                            mTime[vertex] = time++;
                    }
                }

                fan = sNone;
                std::uint32_t best = 0;
                for (std::size_t i = firstCandidate; i < mRecent.size(); ++i)
                {
                    const std::uint32_t vertex = mRecent[i];
                    if (mLeft[vertex] == 0)
                        continue;
                    const std::uint32_t age = time - mTime[vertex];
                    const std::uint32_t priority = age + 2 * mLeft[vertex] <= sCacheSize ? age + 1 : 1;
                    if (priority > best)
                    {
                        best = priority;
                        fan = vertex;
                    }
                }
                while (fan == sNone && !mRecent.empty())
                {
                    if (mLeft[mRecent.back()] > 0)
                        fan = mRecent.back();
                    mRecent.pop_back();
                }
                for (; fan == sNone && cursor < mNumVertices; ++cursor)
                    if (mLeft[cursor] > 0)
                        fan = cursor;
            }
        }

        static Vec3 getPosition(std::span<const float> positions, std::uint16_t index)
        {
            return { positions[index * 3u], positions[index * 3u + 1], positions[index * 3u + 2] };
        }

        static float getMin(const float (&values)[3]) { return std::min(std::min(values[0], values[1]), values[2]); }

        static float getMax(const float (&values)[3]) { return std::max(std::max(values[0], values[1]), values[2]); }

        /// True if two triangles that may be seen or hit at the same depth change places, or if the search takes too
        /// long.
        bool swapsOverlapping(std::span<const std::uint16_t> indices, std::span<const float> positions)
        {
            const std::uint32_t numTriangles = static_cast<std::uint32_t>(mOrder.size());
            mBoxes.resize(numTriangles);
            for (std::uint32_t i = 0; i < numTriangles; ++i)
                mBoxes[mOrder[i]].mRank = i;
            float extents[3] = {};
            float min[3] = { sMaxCoordinate, sMaxCoordinate, sMaxCoordinate };
            float max[3] = { -sMaxCoordinate, -sMaxCoordinate, -sMaxCoordinate };
            for (std::uint32_t triangle = 0; triangle < numTriangles; ++triangle)
            {
                Box& box = mBoxes[triangle];
                box.mTriangle = triangle;
                for (std::uint32_t axis = 0; axis < 3; ++axis)
                {
                    const float a = positions[indices[triangle * 3] * 3u + axis];
                    const float b = positions[indices[triangle * 3 + 1] * 3u + axis];
                    const float c = positions[indices[triangle * 3 + 2] * 3u + axis];
                    if (!(std::abs(a) < sMaxCoordinate && std::abs(b) < sMaxCoordinate && std::abs(c) < sMaxCoordinate))
                        return true;
                    box.mMin[axis] = std::min({ a, b, c });
                    box.mMax[axis] = std::max({ a, b, c });
                    extents[axis] += box.mMax[axis] - box.mMin[axis];
                    min[axis] = std::min(min[axis], box.mMin[axis]);
                    max[axis] = std::max(max[axis], box.mMax[axis]);
                }
                const Vec3 corner = getPosition(positions, indices[triangle * 3]);
                const Vec3 normal = (getPosition(positions, indices[triangle * 3 + 1]) - corner)
                    ^ (getPosition(positions, indices[triangle * 3 + 2]) - corner);
                const float length = std::sqrt(normal * normal);
                const float scale = length > 1e-4f ? 1.f / length : 0.f;
                box.mNormal = { normal.x * scale, normal.y * scale, normal.z * scale };
            }

            // Sweep along the axis where a triangle meets the fewest others.
            std::uint32_t axis = 0;
            for (std::uint32_t i = 1; i < 3; ++i)
                if ((max[i] - min[i]) * extents[axis] > (max[axis] - min[axis]) * extents[i])
                    axis = i;
            const std::uint32_t axis1 = (axis + 1) % 3;
            const std::uint32_t axis2 = (axis + 2) % 3;
            std::sort(mBoxes.begin(), mBoxes.end(),
                [axis](const Box& l, const Box& r) { return l.mMin[axis] < r.mMin[axis]; });

            std::uint64_t comparisons = std::uint64_t{ sMaxComparisons } * numTriangles;
            for (auto box = mBoxes.begin(); box != mBoxes.end(); ++box)
            {
                const float end = box->mMax[axis] + sMaxDistance;
                for (auto other = box + 1;
                     other != mBoxes.end() && other->mMin[axis] <= end; ++other)
                {
                    if (comparisons-- == 0)
                        return true;
                    if (other->mMin[axis1] > box->mMax[axis1] + sMaxDistance
                        || box->mMin[axis1] > other->mMax[axis1] + sMaxDistance
                        || other->mMin[axis2] > box->mMax[axis2] + sMaxDistance
                        || box->mMin[axis2] > other->mMax[axis2] + sMaxDistance
                        || (box->mTriangle < other->mTriangle) == (box->mRank < other->mRank))
                        continue;
                    const float cosine = box->mNormal * other->mNormal;
                    if (std::abs(cosine) > sMinCosine
                        && overlap(indices, positions, *box, *other, cosine > 0.f ? sMaxDistance : sMaxBackDistance))
                        return true;
                }
            }
            return false;
        }

        /// For triangles in almost parallel planes. A common edge or corner does not count.
        static bool overlap(std::span<const std::uint16_t> indices, std::span<const float> positions, const Box& box,
            const Box& other, float maxDistance)
        {
            Vec3 a[3];
            Vec3 b[3];
            for (std::uint32_t k = 0; k < 3; ++k)
            {
                a[k] = getPosition(positions, indices[box.mTriangle * 3 + k]);
                b[k] = getPosition(positions, indices[other.mTriangle * 3 + k]);
            }

            const float distances[3]
                = { (b[0] - a[0]) * box.mNormal, (b[1] - a[0]) * box.mNormal, (b[2] - a[0]) * box.mNormal };
            if (getMin(distances) > maxDistance || getMax(distances) < -maxDistance)
                return false;

            const auto isSeparated = [&](const Vec3& edge) {
                const Vec3 axis = edge ^ box.mNormal;
                const float placesA[3] = { a[0] * axis, a[1] * axis, a[2] * axis };
                const float placesB[3] = { b[0] * axis, b[1] * axis, b[2] * axis };
                const float minA = getMin(placesA);
                const float maxA = getMax(placesA);
                const float minB = getMin(placesB);
                const float maxB = getMax(placesB);
                const float margin = 0.01f * std::min(maxA - minA, maxB - minB);
                return maxA <= minB + margin || maxB <= minA + margin;
            };
            return !(isSeparated(a[1] - a[0]) || isSeparated(a[2] - a[1]) || isSeparated(a[0] - a[2])
                || isSeparated(b[1] - b[0]) || isSeparated(b[2] - b[1]) || isSeparated(b[0] - b[2]));
        }
    };
}

#endif
