#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: a camera that moved gets its new chunks from the work queue.

QuadTreeWorld picks new chunks when a camera is 150 units away from the point
the last ones were picked for. Chunks that the cell preloader had not built by
then were built on the main thread, inside the frame.

The camera now keeps its chunks while a work item builds the new ones, and
takes over all of them at once when the item is done. As before, the main
thread builds them for the first view of a camera, after a change of the active
grid or of the paged objects, and when the camera is more than 1/8 of a cell
away, for example because the queue is busy.

ObjectPaging: a change of the paged objects (moved, enabled, disabled, a loaded
save) while another thread builds a chunk was lost, and the object was drawn
twice or stayed visible. Such a chunk is now built again before it is used. A
finished chunk always reaches the cache, because Scene::changeCellGrid reads
there which objects are paged and adds all others one by one. For the same
reason the cell preloader forgets its views when its terrain is reloaded: they
kept chunks that had been removed from the cache.

OPENMW_ANDROID_CHUNK_WORKER=0 builds the chunks on the main thread again.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-chunk-worker.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_CHUNK_WORKER"
MARKER_FILE = "components/terrain/quadtreeworld.cpp"
EDITS = {
    "components/terrain/viewdata.hpp": [
        ("""        ViewData* createOrReuseView();
""", """        /// Returns the view of the viewer if it is out of date by nothing but the distance, which is over the reuse
        /// distance and below maxDistance, and no other view fits. It takes over a nearer view of another viewer.
        ViewData* getDistantView(
            osg::Object* viewer, const osg::Vec3f& viewPoint, const osg::Vec4i& activeGrid, float maxDistance);

        ViewData* createOrReuseView();
"""),
    ],
    "components/terrain/viewdata.cpp": [
        ("""    ViewData* ViewDataMap::createOrReuseView()
    {
""", """    ViewData* ViewDataMap::getDistantView(
        osg::Object* viewer, const osg::Vec3f& viewPoint, const osg::Vec4i& activeGrid, float maxDistance)
    {
        const auto isWithin = [&](const ViewData& view, float distance) {
            return view.suitableToUse(activeGrid) && view.getWorldUpdateRevision() >= mWorldUpdateRevision
                && (view.getViewPoint() - viewPoint).length2() < distance * distance;
        };
        const auto found = mViewers.find(viewer);
        if (found == mViewers.end() || !isWithin(*found->second, maxDistance)
            || isWithin(*found->second, mReuseDistance))
            return nullptr;
        const ViewData* nearest = found->second;
        for (const ViewData* other : mUsedViews)
        {
            if (isWithin(*other, mReuseDistance))
                return nullptr;
            if (isWithin(*other, (nearest->getViewPoint() - viewPoint).length()))
                nearest = other;
        }
        if (nearest != found->second)
            found->second->copyFrom(*nearest);
        return found->second;
    }

    ViewData* ViewDataMap::createOrReuseView()
    {
"""),
    ],
    "components/terrain/quadtreeworld.hpp": [
        ("""namespace Terrain
{
    class RootNode;
""", """namespace SceneUtil
{
    class WorkQueue;
}

namespace Terrain
{
    class RootNode;
"""),
        ("""        void addChunkManager(ChunkManager*);
""", """        void addChunkManager(ChunkManager*);

        /// With a queue, a camera that only moved keeps its chunks until the queue has built the new ones.
        void setWorkQueue(std::shared_ptr<SceneUtil::WorkQueue> workQueue) { mWorkQueue = std::move(workQueue); }

        /// Has to be called before the chunk managers are destroyed.
        void stopBackgroundUpdate();
"""),
        ("""        void ensureQuadTreeBuilt();
""", """        class BackgroundUpdate;

        void updateInBackground(ViewData& view, const osg::Vec3f& viewPoint);

        void ensureQuadTreeBuilt();
"""),
        ("""        std::unique_ptr<DebugChunkManager> mDebugChunkManager;
""", """        std::unique_ptr<DebugChunkManager> mDebugChunkManager;
        std::shared_ptr<SceneUtil::WorkQueue> mWorkQueue;
        std::shared_ptr<BackgroundUpdate> mBackgroundUpdate;
"""),
    ],
    "apps/openmw/mwrender/objectpaging.hpp": [
        ("""        bool mRefTrackerLocked;
""", """        bool mRefTrackerLocked;

        struct Build
        {
            ChunkId mId;
            bool mOutdated = false;
        };
        // Under mRefTrackerMutex, like each change of the references together with the removal of the cached chunks.
        std::list<Build> mBuilds;
"""),
        ("""#include <mutex>
""", """#include <list>
#include <mutex>
"""),
    ],
    "apps/openmw/mwrender/objectpaging.cpp": [
        ("""        osg::ref_ptr<osg::Node> node = createChunk(size, center, activeGrid, viewPoint, compile, lod);
        mCache->addEntryToObjectCache(id, node.get());
        return node;
""", """        // The limit keeps a script that toggles an object all the time from blocking the thread.
        constexpr int maxAttempts = 8;
        for (int attempt = 1;; ++attempt)
        {
            std::list<Build>::iterator build;
            {
                const std::lock_guard<std::mutex> lock(mRefTrackerMutex);
                build = mBuilds.insert(mBuilds.end(), Build{ id });
            }
            osg::ref_ptr<osg::Node> node = createChunk(size, center, activeGrid, viewPoint, compile, lod);
            const std::lock_guard<std::mutex> lock(mRefTrackerMutex);
            const bool outdated = build->mOutdated;
            mBuilds.erase(build);
            if (outdated && attempt < maxAttempts)
                continue;
            // Another thread may have been faster. A view must not hold a chunk that the cache does not know:
            // changed references are looked up there.
            if (const osg::ref_ptr<osg::Object> obj = mCache->getRefFromObjectCache(id))
                return static_cast<osg::Node*>(obj.get());
            mCache->addEntryToObjectCache(id, node.get());
            return node;
        }
"""),
        ("""            const std::vector<ChunkId>& getCollected() const { return mCollected; }
""", """            const std::vector<ChunkId>& getCollected() const { return mCollected; }

            bool contains(const ChunkId& id) const
            {
                return (!mActiveGridOnly || std::get<2>(id)) && intersects(id);
            }
"""),
        ("""        {
            std::lock_guard<std::mutex> lock(mRefTrackerMutex);
            if (enabled && !getWritableRefTracker().mDisabled.erase(refnum))
                return false;
            if (!enabled && !getWritableRefTracker().mDisabled.insert(refnum).second)
                return false;
            if (mRefTrackerLocked)
                return false;
        }

        CollectIntersecting ccf(false, pos, cell, mWorldspace);
""", """        const std::lock_guard<std::mutex> lock(mRefTrackerMutex);
        if (enabled && !getWritableRefTracker().mDisabled.erase(refnum))
            return false;
        if (!enabled && !getWritableRefTracker().mDisabled.insert(refnum).second)
            return false;
        if (mRefTrackerLocked)
            return false;

        CollectIntersecting ccf(false, pos, cell, mWorldspace);
        for (Build& build : mBuilds)
            build.mOutdated |= ccf.contains(build.mId);
"""),
        ("""        {
            std::lock_guard<std::mutex> lock(mRefTrackerMutex);
            if (!getWritableRefTracker().mBlacklist.insert(refnum).second)
                return false;
            if (mRefTrackerLocked)
                return false;
        }

        CollectIntersecting ccf(true, pos, cell, mWorldspace);
""", """        const std::lock_guard<std::mutex> lock(mRefTrackerMutex);
        if (!getWritableRefTracker().mBlacklist.insert(refnum).second)
            return false;
        if (mRefTrackerLocked)
            return false;

        CollectIntersecting ccf(true, pos, cell, mWorldspace);
        for (Build& build : mBuilds)
            build.mOutdated |= ccf.contains(build.mId);
"""),
        ("""        {
            std::lock_guard<std::mutex> lock(mRefTrackerMutex);
            mRefTrackerLocked = false;
            if (mRefTracker == mRefTrackerNew)
                return false;
            else
                mRefTracker = mRefTrackerNew;
        }
        mCache->clear();
""", """        const std::lock_guard<std::mutex> lock(mRefTrackerMutex);
        mRefTrackerLocked = false;
        if (mRefTracker == mRefTrackerNew)
            return false;
        mRefTracker = mRefTrackerNew;
        for (Build& build : mBuilds)
            build.mOutdated = true;
        mCache->clear();
"""),
    ],
    "apps/openmw/mwrender/renderingmanager.cpp": [
        ("""        // let background loading thread finish before we delete anything else
""", """        for (auto& [worldspace, chunks] : mWorldspaceChunks)
            if (auto* const quadTreeWorld = dynamic_cast<Terrain::QuadTreeWorld*>(chunks.mTerrain.get()))
                quadTreeWorld->stopBackgroundUpdate();
        // let background loading thread finish before we delete anything else
"""),
        ("""            newChunkMgr.mTerrain = std::move(quadTreeWorld);
""", """            const char* const chunkWorker = std::getenv("OPENMW_ANDROID_CHUNK_WORKER");
            if (chunkWorker == nullptr || std::string_view(chunkWorker) != "0")
                quadTreeWorld->setWorkQueue(mWorkQueue);
            newChunkMgr.mTerrain = std::move(quadTreeWorld);
"""),
    ],
    "apps/openmw/mwworld/cellpreloader.cpp": [
        ("""            mTerrainPreloadPositions.clear();
            mLoadedTerrainPositions.clear();
""", """            mTerrainPreloadPositions.clear();
            mLoadedTerrainPositions.clear();
            // They may hold chunks that are no longer in the cache. A running item has its own references.
            mTerrainViews.clear();
"""),
    ],
    # Written last, it holds the marker.
    MARKER_FILE: [
        ("""#include <components/sceneutil/positionattitudetransform.hpp>
""", """#include <components/sceneutil/positionattitudetransform.hpp>
#include <components/sceneutil/workqueue.hpp>
"""),
        ("""    void QuadTreeWorld::accept(osg::NodeVisitor& nv)
    {
""", f"""    // {MARKER}
    // The work item owns its view until it is done.
    class QuadTreeWorld::BackgroundUpdate : public SceneUtil::WorkItem
    {{
    public:
        BackgroundUpdate(QuadTreeWorld& world, const osg::Vec3f& viewPoint, const osg::Vec4i& grid)
            : mWorld(world)
            , mViewPoint(viewPoint)
            , mGrid(grid)
            , mView(world.mViewDataMap->createIndependentView())
        {{
        }}

        void doWork() override {{ mWorld.preload(mView.get(), mViewPoint, mGrid, mAbort, mReporter); }}

        void abort() override {{ mAbort = true; }}

        const osg::Vec4i& getGrid() const {{ return mGrid; }}

        /// nullptr until the view is complete.
        const ViewData* getView() const {{ return isDone() && !mAbort ? mView.get() : nullptr; }}

    private:
        QuadTreeWorld& mWorld;
        const osg::Vec3f mViewPoint;
        const osg::Vec4i mGrid;
        const std::unique_ptr<ViewData> mView;
        std::atomic<bool> mAbort{{ false }};
        Loading::Reporter mReporter;
    }};

    void QuadTreeWorld::updateInBackground(ViewData& view, const osg::Vec3f& viewPoint)
    {{
        if (mBackgroundUpdate != nullptr)
        {{
            if (!mBackgroundUpdate->isDone())
                return;
            const std::shared_ptr<BackgroundUpdate> update = std::move(mBackgroundUpdate);
            const ViewData* const ready = update->getView();
            if (ready != nullptr
                && (ready->getViewPoint() - viewPoint).length2() < (view.getViewPoint() - viewPoint).length2())
            {{
                view.copyFrom(*ready);
                if ((view.getViewPoint() - viewPoint).length() < mViewDataMap->getReuseDistance())
                    return;
            }}
        }}

        mBackgroundUpdate = std::make_shared<BackgroundUpdate>(*this, viewPoint, mActiveGrid);
        mWorkQueue->addWorkItem(mBackgroundUpdate, true);
    }}

    void QuadTreeWorld::stopBackgroundUpdate()
    {{
        if (mBackgroundUpdate != nullptr)
        {{
            mBackgroundUpdate->abort();
            mBackgroundUpdate->waitTillDone();
        }}
        mBackgroundUpdate = nullptr;
        mWorkQueue = nullptr;
    }}

    void QuadTreeWorld::accept(osg::NodeVisitor& nv)
    {{
"""),
        ("""        ViewData* vd = mViewDataMap->getViewData(viewer, viewPoint, mActiveGrid, needsUpdate);
        if (needsUpdate)
""", """        if (mBackgroundUpdate != nullptr && mBackgroundUpdate->getGrid() != mActiveGrid)
        {
            mBackgroundUpdate->abort();
            if (mBackgroundUpdate->isDone())
                mBackgroundUpdate = nullptr;
        }
        ViewData* vd = nullptr;
        if (viewer != nullptr && mWorkQueue != nullptr)
        {
            // Farther away the old chunks would be noticed.
            const float maxDistance = ESM::getCellSize(mWorldspace) / 8.f;
            vd = mViewDataMap->getDistantView(viewer, viewPoint, mActiveGrid, maxDistance);
        }
        if (vd != nullptr)
        {
            updateInBackground(*vd, viewPoint);
            needsUpdate = false;
        }
        else
            vd = mViewDataMap->getViewData(viewer, viewPoint, mActiveGrid, needsUpdate);
        if (needsUpdate)
"""),
        ("""    void QuadTreeWorld::rebuildViews()
    {
""", """    void QuadTreeWorld::rebuildViews()
    {
        if (mBackgroundUpdate != nullptr)
            mBackgroundUpdate->abort();
"""),
        ("""        mViewDistance = viewDistance;
        mViewDataMap->rebuildViews();
""", """        mViewDistance = viewDistance;
        rebuildViews();
"""),
    ],
}

root = Path(sys.argv[1])
results = {}
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    results[path] = path.read_bytes().decode("utf-8")
if MARKER in results[root / MARKER_FILE]:
    print("The chunk worker is already applied.")
    raise SystemExit(0)
for name, edits in EDITS.items():
    raw = results[root / name]
    text = raw.replace("\r\n", "\n")
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    results[root / name] = text.replace("\n", "\r\n") if "\r\n" in raw else text

for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Applied the chunk worker.")
