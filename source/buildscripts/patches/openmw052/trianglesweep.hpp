#ifndef OPENMW_COMPONENTS_BULLETHELPERS_TRIANGLESWEEP_H
#define OPENMW_COMPONENTS_BULLETHELPERS_TRIANGLESWEEP_H

#include <BulletCollision/CollisionShapes/btBoxShape.h>
#include <BulletCollision/CollisionShapes/btTriangleCallback.h>
#include <BulletCollision/NarrowPhaseCollision/btRaycastCallback.h>

namespace BulletHelpers
{
    /// Passes on only the triangles that a box can touch during a sweep without rotation.
    class TriangleSweepFilter final : public btTriangleCallback
    {
    public:
        static bool isSupported(const btTriangleConvexcastCallback& sweep)
        {
            return sweep.m_convexShape->getShapeType() == BOX_SHAPE_PROXYTYPE
                && sweep.m_convexShapeFrom.getBasis() == sweep.m_convexShapeTo.getBasis();
        }

        explicit TriangleSweepFilter(btTriangleConvexcastCallback& sweep)
            : mSweep(sweep)
            , mTriangleToBox(sweep.m_convexShapeFrom.inverseTimes(sweep.m_triangleToWorld))
            , mMotion((sweep.m_convexShapeTo.getOrigin() - sweep.m_convexShapeFrom.getOrigin())
                  * sweep.m_convexShapeFrom.getBasis())
        {
            // btContinuousConvexCollision reports a hit at a distance of 0.001 or less.
            const btScalar margin
                = sweep.m_triangleCollisionMargin + btFabs(sweep.m_allowedPenetration) + btScalar(0.01);
            mExtent = static_cast<const btBoxShape*>(sweep.m_convexShape)->getHalfExtentsWithMargin()
                + btVector3(margin, margin, margin);
        }

        void processTriangle(btVector3* triangle, int partId, int triangleIndex) override
        {
            if (canTouch(triangle))
                mSweep.processTriangle(triangle, partId, triangleIndex);
        }

    private:
        bool isSeparated(btScalar a, btScalar b, btScalar c, btScalar motion, btScalar extent) const
        {
            return btMin(btMin(a, b), c) > btMax(motion, btScalar(0)) + extent
                || btMax(btMax(a, b), c) < btMin(motion, btScalar(0)) - extent;
        }

        bool canTouch(const btVector3* triangle) const
        {
            const btVector3 a = mTriangleToBox(triangle[0]);
            const btVector3 b = mTriangleToBox(triangle[1]);
            const btVector3 c = mTriangleToBox(triangle[2]);
            for (int i = 0; i < 3; ++i)
                if (isSeparated(a[i], b[i], c[i], mMotion[i], mExtent[i]))
                    return false;

            const btVector3 normal = (b - a).cross(c - a);
            return !isSeparated(
                normal.dot(a), normal.dot(b), normal.dot(c), normal.dot(mMotion), mExtent.dot(normal.absolute()));
        }

        btTriangleConvexcastCallback& mSweep;
        btTransform mTriangleToBox;
        btVector3 mMotion;
        btVector3 mExtent;
    };

    /// Triangle shape with TriangleSweepFilter in front of convex sweeps.
    template <class Shape>
    class SweepFilterShape final : public Shape
    {
    public:
        using Shape::Shape;

        void processAllTriangles(
            btTriangleCallback* callback, const btVector3& aabbMin, const btVector3& aabbMax) const override
        {
            auto* const sweep = dynamic_cast<btTriangleConvexcastCallback*>(callback);
            if (sweep == nullptr || !TriangleSweepFilter::isSupported(*sweep))
                return Shape::processAllTriangles(callback, aabbMin, aabbMax);
            TriangleSweepFilter filter(*sweep);
            Shape::processAllTriangles(&filter, aabbMin, aabbMax);
        }
    };
}

#endif
