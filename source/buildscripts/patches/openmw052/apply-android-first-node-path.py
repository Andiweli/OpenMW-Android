#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the way from a node to the scene root without a search.

The position of a head, a bone, the camera or a particle emitter in the world
comes from the nodes between it and the root. For that a visitor collected every
such path, each with its own memory, and the first one was used. Now only the
first one is followed: the first parent of each node.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-first-node-path.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_FIRST_NODE_PATH"
EDITS = {
    "components/sceneutil/util.hpp": [
        ("""#include <osg/Matrixf>
""", """#include <osg/Matrixf>
#include <osg/Node>
"""),
        ("""    void disableFFPStateForRenderer(osgViewer::Renderer* renderer);
""", """    void disableFFPStateForRenderer(osgViewer::Renderer* renderer);

    /// OPENMW_ANDROID_052_FIRST_NODE_PATH
    /// The same path as node.getParentalNodePaths(halt)[0]
    osg::NodePath getFirstParentalNodePath(const osg::Node& node, const osg::Node* halt = nullptr);
"""),
    ],
    "components/sceneutil/util.cpp": [
        ("""    void disableFFPStateForRenderer(osgViewer::Renderer* renderer)
""", """    // OPENMW_ANDROID_052_FIRST_NODE_PATH
    osg::NodePath getFirstParentalNodePath(const osg::Node& node, const osg::Node* halt)
    {
        osg::NodePath path;
        path.reserve(24);
        osg::Node* current = const_cast<osg::Node*>(&node);
        path.push_back(current);
        while (current != halt && current->getNumParents() != 0)
        {
            current = current->getParent(0);
            path.push_back(current);
        }
        std::reverse(path.begin(), path.end());
        return path;
    }

    void disableFFPStateForRenderer(osgViewer::Renderer* renderer)
"""),
    ],
    "apps/openmw/mwrender/animation.cpp": [
        ("""        // Never empty: a node without parents still yields the path to itself
        return osg::computeLocalToWorld(node->getParentalNodePaths()[0]);
""", """        // OPENMW_ANDROID_052_FIRST_NODE_PATH
        return osg::computeLocalToWorld(SceneUtil::getFirstParentalNodePath(*node));
"""),
    ],
    "apps/openmw/mwrender/camera.cpp": [
        ("""#include <components/sceneutil/positionattitudetransform.hpp>
""", """#include <components/sceneutil/positionattitudetransform.hpp>
#include <components/sceneutil/util.hpp>
"""),
        ("""        osg::NodePathList nodepaths = mTrackingNode->getParentalNodePaths();
        if (nodepaths.empty())
            return osg::Vec3d();
        osg::Matrix worldMat = osg::computeLocalToWorld(nodepaths[0]);
""", """        // OPENMW_ANDROID_052_FIRST_NODE_PATH
        osg::Matrix worldMat = osg::computeLocalToWorld(SceneUtil::getFirstParentalNodePath(*mTrackingNode));
"""),
    ],
    "apps/openmw/mwrender/rotatecontroller.cpp": [
        ("""#include <osgAnimation/Bone>
""", """#include <osgAnimation/Bone>

#include <components/sceneutil/util.hpp>
"""),
        ("""        osg::Quat worldOrient;
        osg::NodePathList nodepaths = node->getParentalNodePaths(mRelativeTo);

        if (!nodepaths.empty())
        {
            osg::Matrixf worldMat = osg::computeLocalToWorld(nodepaths[0]);
            worldOrient = worldMat.getRotate();
        }
""", """        // OPENMW_ANDROID_052_FIRST_NODE_PATH
        const osg::Matrixf worldMat = osg::computeLocalToWorld(SceneUtil::getFirstParentalNodePath(*node, mRelativeTo));
        const osg::Quat worldOrient = worldMat.getRotate();
"""),
    ],
    "components/nifosg/particle.cpp": [
        ("""#include <components/sceneutil/riggeometry.hpp>
""", """#include <components/sceneutil/riggeometry.hpp>
#include <components/sceneutil/util.hpp>
"""),
        ("""        osg::Matrix worldToPs;

        // maybe this could be optimized by halting at the lowest common ancestor of the particle and emitter nodes
        osg::NodePathList partsysNodePaths = getParticleSystem()->getParentalNodePaths();
        if (!partsysNodePaths.empty())
        {
            osg::Matrix psToWorld = osg::computeLocalToWorld(partsysNodePaths[0]);
            worldToPs = osg::Matrix::inverse(psToWorld);
        }
""", """        // OPENMW_ANDROID_052_FIRST_NODE_PATH
        // maybe this could be optimized by halting at the lowest common ancestor of the particle and emitter nodes
        const osg::Matrix worldToPs = osg::Matrix::inverse(
            osg::computeLocalToWorld(SceneUtil::getFirstParentalNodePath(*getParticleSystem())));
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
    raise SystemExit("First node path: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("First node path: " + ("applied" if results else "already applied"))
