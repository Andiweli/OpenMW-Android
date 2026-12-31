#ifndef GAME_MWWORLD_NAVIGATORCOOLDOWN_H
#define GAME_MWWORLD_NAVIGATORCOOLDOWN_H

#include <algorithm>

namespace MWWorld
{
    /// Decides when the navigator hears about the movement of an object. Changes pass at once until the object has been
    /// moving for a while. From then on they pass at a long interval and when the object stops. Both waits get longer until
    /// the object has been still for a while: a mesh of something that swings or circles is out of date at once anyway.
    class NavigatorCooldown
    {
    public:
        /// To be called for each change
        /// @return true if the navigator has to be updated now
        bool change()
        {
            mChanged = true;
            mPending = mLimited;
            if (!mLimited)
                mSinceUpdate = 0;
            return !mLimited;
        }

        /// To be called once per frame, after the changes
        /// @return true if the navigator has to be updated now
        bool advance(float duration)
        {
            mSinceUpdate += duration;
            if (mChanged)
            {
                mAllowance = std::max(0.f, mAllowance - duration);
                mStill = 0;
            }
            else
            {
                mAllowance = std::min(sAllowance, mAllowance + duration * 0.5f);
                mStill += duration;
            }
            mChanged = false;
            const bool stopped = mStill >= mStopDelay;
            const bool update = mPending && (stopped || mSinceUpdate >= mInterval);
            if (update)
            {
                mPending = false;
                mSinceUpdate = 0;
                if (stopped)
                    mStopDelay = std::min(mStopDelay * 2, sMaxStopDelay);
                else
                    mInterval = std::min(mInterval * 2, sMaxInterval);
            }
            if (mAllowance == 0)
                mLimited = true;
            else if (mAllowance == sAllowance)
            {
                mLimited = false;
                mInterval = sInterval;
                mStopDelay = sStopDelay;
            }
            return update;
        }

        /// True if a new instance would behave the same
        bool isDefault() const { return !mPending && !mLimited && mAllowance == sAllowance; }

    private:
        static constexpr float sAllowance = 3; // seconds of movement
        static constexpr float sInterval = 5;
        static constexpr float sMaxInterval = 10;
        static constexpr float sStopDelay = 0.25f;
        static constexpr float sMaxStopDelay = 1; // less than the time still that ends the limit

        float mAllowance = sAllowance;
        float mStill = 0;
        float mSinceUpdate = 0;
        float mInterval = sInterval;
        float mStopDelay = sStopDelay;
        bool mChanged = false;
        bool mPending = false;
        bool mLimited = false;
    };
}

#endif
