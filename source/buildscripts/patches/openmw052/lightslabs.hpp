#ifndef OPENMW_COMPONENTS_SCENEUTIL_LIGHTSLABS_H
#define OPENMW_COMPONENTS_SCENEUTIL_LIGHTSLABS_H

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <vector>

#include <osg/BoundingSphere>

namespace SceneUtil
{
    /// Finds the lights that may touch a sphere. The view space extent of the lights is cut into slabs along x and
    /// along z, each slab has one bit per light.
    class LightSlabs
    {
    public:
        /// @param getBound returns the bounding sphere of the light with the given index
        template <class GetBound>
        void build(std::size_t count, GetBound&& getBound)
        {
            mWords = (count + 63) / 64;
            mMasks.assign(2 * sSlabs * mWords, 0);

            for (std::size_t axis = 0; axis < 2; ++axis)
            {
                float min = std::numeric_limits<float>::max();
                float max = std::numeric_limits<float>::lowest();
                for (std::size_t i = 0; i < count; ++i)
                {
                    const Range range = getRange(getBound(i), axis);
                    min = std::min(min, range.mMin);
                    max = std::max(max, range.mMax);
                }

                const float scale = sSlabs / (max - min);
                mMin[axis] = min;
                // Everything falls into the first slab if there is no usable extent.
                mScale[axis] = std::isfinite(scale) && scale > 0.f ? scale : 0.f;

                for (std::size_t i = 0; i < count; ++i)
                {
                    const osg::BoundingSphere& bound = getBound(i);
                    if (!bound.valid())
                        continue;
                    const Range range = getRange(bound, axis);
                    const std::size_t last = getSlab(range.mMax, axis);
                    for (std::size_t slab = getSlab(range.mMin, axis); slab <= last; ++slab)
                        mMasks[(axis * sSlabs + slab) * mWords + i / 64] |= std::uint64_t(1) << (i % 64);
                }
            }
        }

        /// Calls the visitor in ascending order with the index of every light whose bounding sphere intersects the
        /// given one, and of some others.
        template <class Visitor>
        void visit(const osg::BoundingSphere& bound, Visitor&& visitor) const
        {
            if (!bound.valid())
                return;

            std::size_t first[2];
            std::size_t last[2];
            for (std::size_t axis = 0; axis < 2; ++axis)
            {
                const Range range = getRange(bound, axis);
                first[axis] = getSlab(range.mMin, axis);
                last[axis] = getSlab(range.mMax, axis);
            }

            for (std::size_t word = 0; word < mWords; ++word)
            {
                std::uint64_t bits = ~std::uint64_t(0);
                for (std::size_t axis = 0; axis < 2; ++axis)
                {
                    std::uint64_t touched = 0;
                    for (std::size_t slab = first[axis]; slab <= last[axis]; ++slab)
                        touched |= mMasks[(axis * sSlabs + slab) * mWords + word];
                    bits &= touched;
                }
                for (; bits != 0; bits &= bits - 1)
                    visitor(word * 64 + std::countr_zero(bits));
            }
        }

    private:
        static constexpr std::size_t sSlabs = 16;

        struct Range
        {
            float mMin;
            float mMax;
        };

        static Range getRange(const osg::BoundingSphere& bound, std::size_t axis)
        {
            const float center = axis == 0 ? bound.center().x() : bound.center().z();
            const float radius = bound.radius();
            // More than the rounding error of BoundingSphere::intersects.
            const float extent = radius + (std::abs(center) + radius) * 1e-6f;
            return { center - extent, center + extent };
        }

        std::size_t getSlab(float value, std::size_t axis) const
        {
            const float slab = (value - mMin[axis]) * mScale[axis];
            if (!(slab > 0.f))
                return 0;
            return slab < sSlabs - 1 ? static_cast<std::size_t>(slab) : sSlabs - 1;
        }

        float mMin[2] = {};
        float mScale[2] = {};
        std::size_t mWords = 0;
        std::vector<std::uint64_t> mMasks;
    };
}

#endif
