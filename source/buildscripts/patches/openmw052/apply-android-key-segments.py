#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: animations keep the pair of keyframes they are between.

Each bone looked up its two keyframes again in every frame and computed the
angle between two rotations again (an arc cosine and a sine), although an
animation stays between the same two keys for several frames. The interpolators
of positions and rotations now keep the pair and these values until the time
leaves it. The formulas and the results are the same.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-key-segments.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_KEY_SEGMENTS"
EDITS = {
    "components/nifosg/controller.hpp": [
        ("""#include <set>
#include <type_traits>
""", """#include <cmath>
#include <set>
#include <type_traits>
"""),
        ("""    // interpolation of keyframes
    template <typename MapT>
""", """    // OPENMW_ANDROID_052_KEY_SEGMENTS
    // The pair of keys used last, with what linear interpolation needs of it. No time is inside an empty segment.
    template <class ValueT>
    struct KeySegment
    {
        static constexpr bool sEnabled = false;
    };

    template <>
    struct KeySegment<osg::Vec3f>
    {
        static constexpr bool sEnabled = true;

        float mLowTime = 0.f;
        float mHighTime = 0.f;
        osg::Vec3f mLow;
        osg::Vec3f mDelta;

        static bool isSupported(unsigned int type)
        {
            return type != Nif::InterpolationType_Constant && type != Nif::InterpolationType_Quadratic
                && type != Nif::InterpolationType_TCB;
        }

        void set(const osg::Vec3f& low, const osg::Vec3f& high)
        {
            mLow = low;
            mDelta = high - low;
        }

        osg::Vec3f interpolate(float fraction) const { return mLow + (mDelta * fraction); }
    };

    // Same operations as osg::Quat::slerp
    template <>
    struct KeySegment<osg::Quat>
    {
        static constexpr bool sEnabled = true;

        float mLowTime = 0.f;
        float mHighTime = 0.f;
        bool mSpherical = false;
        double mOmega = 0.0;
        double mSinOmega = 0.0;
        osg::Quat mLow;
        osg::Quat mHigh;

        static bool isSupported(unsigned int type) { return type != Nif::InterpolationType_Constant; }

        void set(const osg::Quat& low, const osg::Quat& high)
        {
            mLow = low;
            mHigh = high;
            double cosOmega = low.asVec4() * high.asVec4();
            if (cosOmega < 0.0)
            {
                cosOmega = -cosOmega;
                mHigh = -high;
            }
            mSpherical = (1.0 - cosOmega) > 0.00001;
            if (mSpherical)
            {
                mOmega = std::acos(cosOmega);
                mSinOmega = std::sin(mOmega);
            }
        }

        osg::Quat interpolate(float fraction) const
        {
            const double t = fraction;
            double scaleLow = 1.0 - t;
            double scaleHigh = t;
            if (mSpherical)
            {
                scaleLow = std::sin((1.0 - t) * mOmega) / mSinOmega;
                scaleHigh = std::sin(t * mOmega) / mSinOmega;
            }
            return (mLow * scaleLow) + (mHigh * scaleHigh);
        }
    };

    // interpolation of keyframes
    template <typename MapT>
"""),
        ("""        ValueT interpKey(float time) const
        {
            if (empty())
""", """        ValueT interpKey(float time) const
        {
            if constexpr (KeySegment<ValueT>::sEnabled)
            {
                if (time > mSegment.mLowTime && time <= mSegment.mHighTime)
                    return mSegment.interpolate(
                        (time - mSegment.mLowTime) / (mSegment.mHighTime - mSegment.mLowTime));
            }

            if (empty())
"""),
        ("""            typename MapT::MapType::const_iterator it = retrieveKey(time);
""", """            // retrieveKey may move to another pair of keys, also where nothing is interpolated below
            if constexpr (KeySegment<ValueT>::sEnabled)
                mSegment.mHighTime = mSegment.mLowTime;

            typename MapT::MapType::const_iterator it = retrieveKey(time);
"""),
        ("""                const float a = (time - lowTime) / (highTime - lowTime);

""", """                if constexpr (KeySegment<ValueT>::sEnabled)
                {
                    if (KeySegment<ValueT>::isSupported(mKeys->mInterpolationType))
                    {
                        mSegment.mLowTime = lowTime;
                        mSegment.mHighTime = highTime;
                        mSegment.set(mLastLowKey->second.mValue, mLastHighKey->second.mValue);
                    }
                }

                const float a = (time - lowTime) / (highTime - lowTime);

"""),
        ("""        mutable typename MapT::MapType::const_iterator mLastHighKey;

""", """        mutable typename MapT::MapType::const_iterator mLastHighKey;
        [[no_unique_address]] mutable KeySegment<ValueT> mSegment;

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
    raise SystemExit("Kept keyframe segments: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Kept keyframe segments: " + ("applied" if results else "already applied"))
