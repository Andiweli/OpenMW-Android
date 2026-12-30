#ifndef OPENMW_MWRENDER_SHAREDARRAYS_H
#define OPENMW_MWRENDER_SHAREDARRAYS_H

#include <algorithm>
#include <cstring>
#include <limits>
#include <map>
#include <tuple>
#include <typeinfo>
#include <unordered_map>
#include <utility>
#include <vector>

#include <osg/Geometry>
#include <osg/Group>
#include <osg/UserDataContainer>

#include <components/sceneutil/userdata.hpp>

#include "objectpaging.hpp"

namespace MWRender
{
    /// Moves the vertices of a chunk's geometries into common arrays, so that OSG and gl4es keep the arrays bound from
    /// one draw to the next. Models are shared with other threads and are only read.
    class SharedArrays
    {
    public:
        /// The groups below have to belong to the chunk alone. The geometries may be shared, they are replaced by
        /// copies. Geometries with more vertices than the limit are left out.
        void collect(osg::Group& group, unsigned int maxVertices)
        {
            for (unsigned int i = 0; i < group.getNumChildren(); ++i)
            {
                osg::Node* const child = group.getChild(i);
                if (osg::Group* const childGroup = child->asGroup())
                    collect(*childGroup, maxVertices);
                else if (osg::Geometry* const geometry = child->asGeometry())
                    collect(group, i, *geometry, maxVertices);
            }
        }

        void build()
        {
            for (const Page& page : mPages)
                if (page.mMembers.size() > 1)
                    build(page);
        }

    private:
        static constexpr unsigned int sMaxPageVertices = std::numeric_limits<GLushort>::max();
        static constexpr unsigned int sVertices = 0;
        static constexpr unsigned int sNormals = 1;
        static constexpr unsigned int sColors = 2;
        static constexpr unsigned int sTexCoords = 3;

        /// Slot, array type, normalized
        using Layout = std::vector<std::tuple<unsigned int, osg::Array::Type, bool>>;

        struct Member
        {
            osg::ref_ptr<osg::Geometry> mGeometry;
            std::vector<std::pair<osg::Group*, unsigned int>> mParents;
            unsigned int mOffset;
        };

        struct Page
        {
            Layout mLayout;
            std::vector<std::size_t> mMembers;
            unsigned int mNumVertices = 0;
        };

        std::vector<Member> mMembers;
        std::unordered_map<const osg::Geometry*, std::size_t> mIndex;
        std::vector<Page> mPages;
        std::map<Layout, std::size_t> mOpenPages;

        static osg::Array* getArray(osg::Geometry& geometry, unsigned int slot)
        {
            switch (slot)
            {
                case sVertices:
                    return geometry.getVertexArray();
                case sNormals:
                    return geometry.getNormalArray();
                case sColors:
                    return geometry.getColorArray();
                default:
                    return geometry.getTexCoordArray(slot - sTexCoords);
            }
        }

        static void setArray(osg::Geometry& geometry, unsigned int slot, osg::Array* array)
        {
            switch (slot)
            {
                case sVertices:
                    return geometry.setVertexArray(array);
                case sNormals:
                    return geometry.setNormalArray(array, osg::Array::BIND_PER_VERTEX);
                case sColors:
                    return geometry.setColorArray(array, osg::Array::BIND_PER_VERTEX);
                default:
                    return geometry.setTexCoordArray(slot - sTexCoords, array, osg::Array::BIND_PER_VERTEX);
            }
        }

        /// Empty if the geometry has to stay as it is.
        static Layout getLayout(osg::Geometry& geometry, unsigned int maxVertices)
        {
            const osg::Array* const vertices = geometry.getVertexArray();
            if (typeid(geometry) != typeid(osg::Geometry) || vertices == nullptr || vertices->getNumElements() == 0
                || vertices->getNumElements() > std::min(maxVertices, sMaxPageVertices)
                || !geometry.getUseVertexBufferObjects() || geometry.getDataVariance() == osg::Object::DYNAMIC
                || geometry.getShape() != nullptr || geometry.getDrawCallback() != nullptr
                || geometry.getComputeBoundingBoxCallback() != nullptr || geometry.getUpdateCallback() != nullptr
                || geometry.getSecondaryColorArray() != nullptr || geometry.getFogCoordArray() != nullptr)
                return {};
            for (const osg::ref_ptr<osg::Array>& array : geometry.getVertexAttribArrayList())
                if (array != nullptr)
                    return {};

            for (const osg::ref_ptr<osg::PrimitiveSet>& primitiveSet : geometry.getPrimitiveSetList())
            {
                const osg::DrawElements* const elements = primitiveSet->getDrawElements();
                if (elements == nullptr || elements->getNumInstances() != 0)
                    return {};
                for (unsigned int i = 0; i < elements->getNumIndices(); ++i)
                    if (elements->index(i) >= vertices->getNumElements())
                        return {};
            }

            Layout result;
            for (unsigned int slot = 0; slot < sTexCoords + geometry.getNumTexCoordArrays(); ++slot)
            {
                const osg::Array* const array = getArray(geometry, slot);
                if (array == nullptr || (slot != sVertices && array->getBinding() != osg::Array::BIND_PER_VERTEX))
                    continue;
                if (array->getNumElements() != vertices->getNumElements())
                    return {};
                result.emplace_back(slot, array->getType(), array->getNormalize());
            }
            return result;
        }

        void collect(osg::Group& parent, unsigned int child, osg::Geometry& geometry, unsigned int maxVertices)
        {
            if (const auto found = mIndex.find(&geometry); found != mIndex.end())
            {
                mMembers[found->second].mParents.emplace_back(&parent, child);
                return;
            }

            Layout layout = getLayout(geometry, maxVertices);
            if (layout.empty())
                return;

            const unsigned int numVertices = geometry.getVertexArray()->getNumElements();
            const auto [open, isNew] = mOpenPages.try_emplace(layout, mPages.size());
            if (!isNew && mPages[open->second].mNumVertices + numVertices > sMaxPageVertices)
                open->second = mPages.size();
            if (open->second == mPages.size())
                mPages.push_back(Page{ .mLayout = std::move(layout) });

            Page& page = mPages[open->second];
            mIndex.emplace(&geometry, mMembers.size());
            page.mMembers.push_back(mMembers.size());
            mMembers.push_back(Member{ &geometry, { { &parent, child } }, page.mNumVertices });
            page.mNumVertices += numVertices;
        }

        void build(const Page& page)
        {
            osg::ref_ptr<osg::VertexBufferObject> vertexBuffer = new osg::VertexBufferObject;
            osg::ref_ptr<osg::ElementBufferObject> indexBuffer = new osg::ElementBufferObject;

            std::vector<osg::ref_ptr<osg::Array>> arrays;
            for (const auto& [slot, type, normalize] : page.mLayout)
            {
                const osg::Array& first = *getArray(*mMembers[page.mMembers.front()].mGeometry, slot);
                osg::ref_ptr<osg::Array> array = static_cast<osg::Array*>(first.cloneType());
                array->setBinding(osg::Array::BIND_PER_VERTEX);
                array->setNormalize(normalize);
                array->resizeArray(page.mNumVertices);
                char* const target = static_cast<char*>(const_cast<GLvoid*>(array->getDataPointer()));
                const std::size_t elementSize = array->getElementSize();
                for (const std::size_t index : page.mMembers)
                {
                    const osg::Array& source = *getArray(*mMembers[index].mGeometry, slot);
                    std::memcpy(target + mMembers[index].mOffset * elementSize, source.getDataPointer(),
                        source.getNumElements() * elementSize);
                }
                // Set before the geometries see the array, or it would join the buffer of a model.
                array->setVertexBufferObject(vertexBuffer);
                arrays.push_back(std::move(array));
            }

            for (const std::size_t index : page.mMembers)
            {
                const Member& member = mMembers[index];
                osg::ref_ptr<osg::Geometry> geometry
                    = new osg::Geometry(*member.mGeometry, osg::CopyOp(osg::CopyOp::SHALLOW_COPY));
                geometry->setDataVariance(osg::Object::STATIC);
                for (std::size_t i = 0; i < arrays.size(); ++i)
                    setArray(*geometry, std::get<0>(page.mLayout[i]), arrays[i]);

                osg::Geometry::PrimitiveSetList primitiveSets;
                for (const osg::ref_ptr<osg::PrimitiveSet>& primitiveSet : member.mGeometry->getPrimitiveSetList())
                {
                    const osg::DrawElements& source = *primitiveSet->getDrawElements();
                    osg::ref_ptr<osg::DrawElementsUShort> elements
                        = new osg::DrawElementsUShort(source.getMode(), source.getNumIndices());
                    for (unsigned int i = 0; i < source.getNumIndices(); ++i)
                        (*elements)[i] = static_cast<GLushort>(source.index(i) + member.mOffset);
                    elements->setElementBufferObject(indexBuffer);
                    primitiveSets.push_back(std::move(elements));
                }
                geometry->setPrimitiveSetList(primitiveSets);
                shiftRefnumMarkers(*geometry, member.mOffset);
                // The bound comes from the vertices the indices name, not from the whole array.
                geometry->dirtyBound();
                geometry->getBound();

                for (const auto& [parent, child] : member.mParents)
                    parent->setChild(child, geometry);
            }
        }

        /// The markers of merged references count vertices from zero, so an empty one covers what lies in front.
        static void shiftRefnumMarkers(osg::Geometry& geometry, unsigned int offset)
        {
            if (offset == 0 || SceneUtil::findUserData<RefnumMarker>(geometry) == nullptr)
                return;
            const osg::ref_ptr<osg::UserDataContainer> old = geometry.getUserDataContainer();
            geometry.setUserDataContainer(new osg::DefaultUserDataContainer);
            SceneUtil::addUserData(geometry, RefnumMarker{ .mRefnum = {}, .mNumVertices = offset });
            for (unsigned int i = 0; i < old->getNumUserObjects(); ++i)
                geometry.getUserDataContainer()->addUserObject(old->getUserObject(i));
        }
    };
}

#endif
