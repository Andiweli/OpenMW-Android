#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: triangles are ordered for vertex reuse when they are loaded.

A GPU keeps the last 10 to 30 vertices it has shaded. Many models list their
triangles in an order that returns to a vertex too late, and the terrain goes
through whole rows, so nearly every row is shaded twice. This is repeated in the
shadow, reflection and main pass.

1. Models: the triangles of each opaque NIF shape are sorted once, on the thread
   that loads the model and before other threads can see it. The vertices keep
   their numbers. A shape stays as it is if less than 10 % is gained, if it has
   more than 4096 triangles, if it blends or ignores the depth, or if two
   triangles that lie on each other would change places. Skinned and morphed
   shapes and models that are also used as collision shapes are left out.
2. Terrain: the shared index buffers are filled in bands of four columns.

OPENMW_ANDROID_TRIANGLE_ORDER=0 switches this off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-triangle-order.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_TRIANGLE_ORDER"
NEW_FILE = "components/sceneutil/triangleorder.hpp"
EDITS = {
    "components/resource/scenemanager.cpp": [
        ("""#include <osg/ColorMaski>
""", """#include <osg/ColorMaski>
#include <osg/Depth>
"""),
        ("""#include <components/sceneutil/templateref.hpp>
""", """#include <components/sceneutil/templateref.hpp>
#include <components/sceneutil/triangleorder.hpp>
"""),
        ("""#include <components/shader/shadermanager.hpp>
""", """#include <components/settings/values.hpp>
#include <components/shader/shadermanager.hpp>
"""),
        ("""    class ReplaceMaterialVisitor : public osg::NodeVisitor
    {
""", f"""    // {MARKER}
    class OrderTrianglesVisitor : public osg::NodeVisitor
    {{
    public:
        OrderTrianglesVisitor()
            : osg::NodeVisitor(TRAVERSE_ALL_CHILDREN)
        {{
        }}

        void apply(osg::Drawable& drawable) override
        {{
            // Null for skinned and morphed shapes and for particles.
            osg::Geometry* const geometry = drawable.asGeometry();
            if (geometry == nullptr)
                return;
            for (const osg::Node* node : getNodePath())
                if (isOrderVisible(node->getStateSet()))
                    return;

            const auto* const vertices = dynamic_cast<const osg::Vec3Array*>(geometry->getVertexArray());
            if (vertices == nullptr || vertices->empty())
                return;
            const std::span<const float> positions(vertices->front().ptr(), vertices->size() * 3);
            for (const osg::ref_ptr<osg::PrimitiveSet>& primitiveSet : geometry->getPrimitiveSetList())
            {{
                auto* const elements = dynamic_cast<osg::DrawElementsUShort*>(primitiveSet.get());
                if (elements != nullptr && elements->getMode() == osg::PrimitiveSet::TRIANGLES
                    && mOrder.apply(std::span(elements->asVector()), positions))
                    elements->dirty();
            }}
        }}

    private:
        SceneUtil::TriangleOrder mOrder;

        static bool isOrderVisible(const osg::StateSet* stateSet)
        {{
            if (stateSet == nullptr)
                return false;
            if ((stateSet->getMode(GL_BLEND) | stateSet->getMode(GL_STENCIL_TEST)) & osg::StateAttribute::ON)
                return true;
            if (!(stateSet->getMode(GL_DEPTH_TEST) & (osg::StateAttribute::ON | osg::StateAttribute::INHERIT)))
                return true;
            const auto* const depth
                = static_cast<const osg::Depth*>(stateSet->getAttribute(osg::StateAttribute::DEPTH));
            return depth != nullptr && (!depth->getWriteMask() || depth->getFunction() == osg::Depth::ALWAYS);
        }}
    }};

    void orderTriangles(osg::Node& node, VFS::Path::NormalizedView path)
    {{
        // BulletShapeManager builds collision shapes from the other formats.
        if (!SceneUtil::TriangleOrder::isEnabled() || Misc::getFileExtension(path.value()) != "nif")
            return;
        // MWRender::SkyManager turns on blending for these after loading.
        const auto& models = Settings::models();
        for (const auto* sky : {{ &models.mSkyatmosphere, &models.mSkyclouds, &models.mSkynight01, &models.mSkynight02 }})
            if (sky->get() == path)
                return;
        OrderTrianglesVisitor visitor;
        node.accept(visitor);
    }}

    class ReplaceMaterialVisitor : public osg::NodeVisitor
    {{
"""),
        ("""            loaded->accept(*shaderVisitor);

            if (canOptimize(path.value()))
""", """            loaded->accept(*shaderVisitor);

            // After the tangents are computed and before shapes are merged.
            orderTriangles(*loaded, path);

            if (canOptimize(path.value()))
"""),
    ],
    "components/terrain/buffercache.cpp": [
        ("""#include <cassert>

#include <osg/PrimitiveSet>
""", """#include <algorithm>
#include <cassert>

#include <osg/PrimitiveSet>

#include <components/sceneutil/triangleorder.hpp>
"""),
        ("""        for (size_t row = rowStart; row < rowEnd; row += increment)
        {
            for (size_t col = colStart; col < colEnd; col += increment)
            {
                // diamond pattern
                if ((row + col % 2) % 2 == 1)
                {
                    indices->push_back(static_cast<IndexType>(verts * (col + increment) + row));
                    indices->push_back(static_cast<IndexType>(verts * (col + increment) + row + increment));
                    indices->push_back(static_cast<IndexType>(verts * col + row + increment));

                    indices->push_back(static_cast<IndexType>(verts * col + row));
                    indices->push_back(static_cast<IndexType>(verts * (col + increment) + row));
                    indices->push_back(static_cast<IndexType>(verts * (col) + row + increment));
                }
                else
                {
                    indices->push_back(static_cast<IndexType>(verts * col + row));
                    indices->push_back(static_cast<IndexType>(verts * (col + increment) + row + increment));
                    indices->push_back(static_cast<IndexType>(verts * col + row + increment));

                    indices->push_back(static_cast<IndexType>(verts * col + row));
                    indices->push_back(static_cast<IndexType>(verts * (col + increment) + row));
                    indices->push_back(static_cast<IndexType>(verts * (col + increment) + row + increment));
                }
            }
        }
""", f"""        // {MARKER}: in a narrow band the GPU still has the vertices of the previous row.
        const size_t bandWidth = SceneUtil::TriangleOrder::isEnabled() ? 4 * increment : verts;
        for (size_t band = colStart; band < colEnd; band += bandWidth)
        {{
            const size_t bandEnd = std::min(band + bandWidth, colEnd);
            for (size_t row = rowStart; row < rowEnd; row += increment)
            {{
                for (size_t col = band; col < bandEnd; col += increment)
                {{
                    // diamond pattern
                    if ((row + col % 2) % 2 == 1)
                    {{
                        indices->push_back(static_cast<IndexType>(verts * (col + increment) + row));
                        indices->push_back(static_cast<IndexType>(verts * (col + increment) + row + increment));
                        indices->push_back(static_cast<IndexType>(verts * col + row + increment));

                        indices->push_back(static_cast<IndexType>(verts * col + row));
                        indices->push_back(static_cast<IndexType>(verts * (col + increment) + row));
                        indices->push_back(static_cast<IndexType>(verts * (col) + row + increment));
                    }}
                    else
                    {{
                        indices->push_back(static_cast<IndexType>(verts * col + row));
                        indices->push_back(static_cast<IndexType>(verts * (col + increment) + row + increment));
                        indices->push_back(static_cast<IndexType>(verts * col + row + increment));

                        indices->push_back(static_cast<IndexType>(verts * col + row));
                        indices->push_back(static_cast<IndexType>(verts * (col + increment) + row));
                        indices->push_back(static_cast<IndexType>(verts * (col + increment) + row + increment));
                    }}
                }}
            }}
        }}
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
    raise SystemExit("Triangle order: only partly applied, restore the OpenMW 0.52 source first")
if results:
    source = Path(__file__).with_name(Path(NEW_FILE).name)
    results[root / NEW_FILE] = source.read_text(encoding="utf-8")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Triangle order: " + ("applied" if results else "already applied"))
