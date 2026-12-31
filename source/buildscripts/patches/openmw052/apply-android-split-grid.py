#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: walking into the next cell loads and unloads one cell per frame.

When the player crosses a cell border, three to five cells were unloaded and as
many loaded within one frame. The new cells begin 7168 units away from the
player, so the work is now spread over the next frames: first the new cells, the
nearest one first, then the switch of the paging grid, then the old cells. Short
steps share a frame.

Until the last step, local scripts (MWScript) and actors of the new cells wait
and the navigator does not look for changed tiles, so none of them works with
half a grid. Lua scripts do not wait. Teleports, interiors, loading a game, ESM4
worldspaces, moves by more than one cell and cells that are not preloaded still
change the grid at once. So does a second border that is crossed before the last
step. The steps go on while a menu is open and never show the loading screen.

For a few frames 12 to 14 cells are loaded instead of 9.
OPENMW_ANDROID_SPLIT_GRID=0 switches this off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-split-grid.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SPLIT_GRID"
EDITS = {
    "apps/openmw/mwworld/scene.hpp": [
        ("""#include <memory>
#include <optional>
""", """#include <chrono>
#include <memory>
#include <optional>
"""),
        ("""        std::optional<ChangeCellGridRequest> mChangeCellGridRequest;
""", """        std::optional<ChangeCellGridRequest> mChangeCellGridRequest;

        // OPENMW_ANDROID_052_SPLIT_GRID
        // A grid change spread over several frames: new cells first, then the switch of the paging grid, then old cells
        struct GridChange
        {
            ChangeCellGridRequest mRequest;
            std::vector<ESM::ExteriorCellLocation> mToLoad; // nearest last
            std::vector<CellStore*> mLoaded;
            bool mSwitched = false;
        };
        std::optional<GridChange> mGridChange;

        /// @return false if the grid has to change in one step
        bool startGridChange(const ChangeCellGridRequest& request);
        void continueGridChange(std::chrono::steady_clock::time_point start);
        /// @return true after the last step
        bool stepGridChange();
        void switchPagingGrid();
        void finishGridChange();
"""),
        ("""        void resetCellLoaded() { mCellLoaded = false; }
""", """        void resetCellLoaded() { mCellLoaded = false; }

        bool isChangingGrid() const { return mGridChange.has_value(); }

        /// True for a new cell whose scripts and actors wait for the rest of the grid
        bool isWaitingForGrid(const CellStore* cell) const;
"""),
    ],
    "apps/openmw/mwworld/scene.cpp": [
        ("""#include <atomic>
#include <chrono>
#include <limits>
""", """#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <iterator>
#include <limits>
#include <string_view>
"""),
        ("""#include "../mwbase/world.hpp"

#include "../mwrender/camera.hpp"
""", """#include "../mwbase/world.hpp"

#include "../mwmechanics/creaturestats.hpp"

#include "../mwrender/camera.hpp"
"""),
        ("""    void sortCellsToLoad(int centerX, int centerY, std::vector<std::pair<int, int>>& cells)
""", """    // OPENMW_ANDROID_052_SPLIT_GRID
    bool hasDeadActorFrom(MWWorld::CellStore& cell, const MWWorld::CellStore& origin)
    {
        const auto isOther = [&](const MWWorld::Ptr& ptr) {
            return cell.getOriginCell(ptr) != &origin || !ptr.getRefData().hasCustomData()
                || !ptr.getClass().getCreatureStats(ptr).isDead();
        };
        return !cell.forEachType<ESM::NPC>(isOther) || !cell.forEachType<ESM::Creature>(isOther);
    }

    void sortCellsToLoad(int centerX, int centerY, std::vector<std::pair<int, int>>& cells)
"""),
        ("""        if (mChangeCellGridRequest.has_value())
        {
            changeCellGrid(mChangeCellGridRequest->mPosition, mChangeCellGridRequest->mCellIndex,
                mChangeCellGridRequest->mChangeEvent);
            mChangeCellGridRequest.reset();
        }
""", """        const auto start = std::chrono::steady_clock::now();
        if (mChangeCellGridRequest.has_value())
        {
            if (!startGridChange(*mChangeCellGridRequest))
                changeCellGrid(mChangeCellGridRequest->mPosition, mChangeCellGridRequest->mCellIndex,
                    mChangeCellGridRequest->mChangeEvent);
            mChangeCellGridRequest.reset();
        }
        if (mGridChange.has_value())
            continueGridChange(start);
"""),
        ("""    void Scene::unloadCell(CellStore* cell, const DetourNavigator::UpdateGuard* navigatorUpdateGuard)
    {
""", """    // OPENMW_ANDROID_052_SPLIT_GRID
    bool Scene::isWaitingForGrid(const CellStore* cell) const
    {
        return mGridChange.has_value()
            && std::find(mGridChange->mLoaded.begin(), mGridChange->mLoaded.end(), cell) != mGridChange->mLoaded.end();
    }

    bool Scene::startGridChange(const ChangeCellGridRequest& request)
    {
        static const char* const value = std::getenv("OPENMW_ANDROID_SPLIT_GRID");
        static const bool enabled = value == nullptr || std::string_view(value) != "0";
        const ESM::ExteriorCellLocation& center = request.mCellIndex;
        if (!enabled || !mPreloadEnabled || !mPreloadExteriorGrid || mGridChange.has_value()
            || mCurrentCell == nullptr || !mCurrentCell->isExterior() || isEsm4Ext(center.mWorldspace)
            || mCurrentCell->getCell()->getWorldSpace() != center.mWorldspace
            || std::abs(center.mX - mCurrentGridCenter.x()) > 1 || std::abs(center.mY - mCurrentGridCenter.y()) > 1)
            return false;

        GridChange change{ .mRequest = request };
        std::vector<std::pair<int, int>> positions;
        iterateOverCellsAround(center.mX, center.mY, mHalfGridSize, [&](int x, int y) {
            if (!isCellInCollection(ESM::ExteriorCellLocation(x, y, center.mWorldspace), mActiveCells))
                positions.emplace_back(x, y);
        });
        sortCellsToLoad(center.mX, center.mY, positions);
        for (auto it = positions.rbegin(); it != positions.rend(); ++it)
            change.mToLoad.emplace_back(it->first, it->second, center.mWorldspace);

        {
            const auto guard = mNavigator.makeUpdateGuard();
            mNavigator.updateBounds(center.mWorldspace,
                DetourNavigator::CellGridBounds{
                    .mCenter = osg::Vec2i(center.mX, center.mY), .mHalfSize = mHalfGridSize },
                request.mPosition, guard.get());
        }
        mCurrentGridCenter = osg::Vec2i(center.mX, center.mY);

        // The new cells have to know which of their objects the paging of the new grid draws.
        const osg::Vec4i grid = gridCenterToBounds(mCurrentGridCenter);
        if (mRendering.pagingUnlockCache())
            mPreloader->abortTerrainPreloadExcept(nullptr);
        if (!mPreloader->isTerrainLoaded(PositionCellGrid{ request.mPosition, grid }, mRendering.getReferenceTime()))
            preloadTerrain(request.mPosition, center.mWorldspace, true);
        std::vector<ESM::RefNum> pagedRefs;
        mRendering.getPagedRefnums(grid, pagedRefs);
        // The cells of the old grid stay until the switch.
        std::vector<ESM::RefNum> allPagedRefs;
        std::set_union(mPagedRefs.begin(), mPagedRefs.end(), pagedRefs.begin(), pagedRefs.end(),
            std::back_inserter(allPagedRefs));
        mPagedRefs = std::move(allPagedRefs);

        addPostponedPhysicsObjects();

        mGridChange = std::move(change);
        return true;
    }

    void Scene::continueGridChange(std::chrono::steady_clock::time_point start)
    {
        while (std::chrono::steady_clock::now() - start < std::chrono::milliseconds(3))
        {
            if (stepGridChange())
            {
                // This lets World::update wait for near tiles with the loading screen, which would close a menu.
                if (!MWBase::Environment::get().getWindowManager()->isGuiMode())
                    mCellLoaded = true;
                finishGridChange();
                return;
            }
        }
    }

    bool Scene::stepGridChange()
    {
        const ChangeCellGridRequest& request = mGridChange->mRequest;
        const ESM::ExteriorCellLocation& center = request.mCellIndex;
        const auto guard = mNavigator.makeUpdateGuard();
        const auto isOutside = [&](const CellStore* cell) {
            return std::abs(center.mX - cell->getCell()->getGridX()) > mHalfGridSize
                || std::abs(center.mY - cell->getCell()->getGridY()) > mHalfGridSize;
        };

        if (!mGridChange->mToLoad.empty())
        {
            CellStore& cell = mWorld.getWorldModel().getExterior(mGridChange->mToLoad.back());
            // The cell respawns its dead actors when it is loaded. One in an active cell would keep its dead body.
            for (CellStore* oldCell : mActiveCells)
            {
                if (isOutside(oldCell) && hasDeadActorFrom(*oldCell, cell))
                {
                    unloadCell(oldCell, guard.get());
                    return false;
                }
            }
            mGridChange->mToLoad.pop_back();
            mGridChange->mLoaded.push_back(&cell);
            loadCell(cell, nullptr, request.mChangeEvent, request.mPosition, guard.get());
            return false;
        }

        if (!mGridChange->mSwitched)
        {
            switchPagingGrid();
            mGridChange->mSwitched = true;
            return false;
        }

        for (CellStore* cell : mActiveCells)
        {
            if (isOutside(cell))
            {
                unloadCell(cell, guard.get());
                return false;
            }
        }

        mNavigator.update(request.mPosition, guard.get());
        return true;
    }

    void Scene::switchPagingGrid()
    {
        const ChangeCellGridRequest& request = mGridChange->mRequest;
        const osg::Vec4i grid = gridCenterToBounds(mCurrentGridCenter);
        mRendering.setActiveGrid(grid);
        if (mRendering.pagingUnlockCache())
            mPreloader->abortTerrainPreloadExcept(nullptr);
        if (!mPreloader->isTerrainLoaded(PositionCellGrid{ request.mPosition, grid }, mRendering.getReferenceTime()))
        {
            // Without the loading screen, a menu may be open.
            Loading::Listener listener;
            preloadTerrain(request.mPosition, request.mCellIndex.mWorldspace);
            mPreloader->syncTerrainLoad(listener);
        }
        mPagedRefs.clear();
        mRendering.getPagedRefnums(grid, mPagedRefs);

        // The chunks may have been rebuilt without some objects since the cells were loaded.
        for (CellStore* cell : mGridChange->mLoaded)
        {
            std::vector<Ptr> missing;
            cell->forEach([&](const Ptr& ptr) {
                if (isPagedRef(ptr)
                    && !std::binary_search(mPagedRefs.begin(), mPagedRefs.end(), ptr.getCellRef().getRefNum()))
                    missing.push_back(ptr);
                return true;
            });
            for (const Ptr& ptr : missing)
            {
                ptr.getClass().insertObjectRendering(ptr, getModel(ptr), mRendering);
                setNodeRotation(ptr, mRendering, makeNodeRotation(ptr, RotationOrder::direct));
            }
        }
    }

    void Scene::finishGridChange()
    {
        if (!mGridChange.has_value())
            return;
        // Also if changeCellGrid or an interior takes over: the map marks the cell and scripts see the change.
        const ChangeCellGridRequest request = mGridChange->mRequest;
        mGridChange.reset();
        MWBase::Environment::get().getWindowManager()->changeCell(
            &mWorld.getWorldModel().getExterior(request.mCellIndex));
        if (request.mChangeEvent)
            mCellChanged = true;
    }

    void Scene::unloadCell(CellStore* cell, const DetourNavigator::UpdateGuard* navigatorUpdateGuard)
    {
"""),
        ("""    void Scene::clear()
    {
""", """    void Scene::clear()
    {
        mGridChange.reset();
"""),
        ("""    void Scene::changeCellGrid(const osg::Vec3f& pos, ESM::ExteriorCellLocation playerCellIndex, bool changeEvent)
    {
""", """    void Scene::changeCellGrid(const osg::Vec3f& pos, ESM::ExteriorCellLocation playerCellIndex, bool changeEvent)
    {
        // The code below completes whatever set of cells is active.
        finishGridChange();
"""),
        ("""        Log(Debug::Info) << "Changing to interior";
""", """        Log(Debug::Info) << "Changing to interior";
        finishGridChange();
"""),
    ],
    "apps/openmw/mwworld/worldimp.cpp": [
        ("""        mNavigator->update(getPlayerPtr().getRefData().getPosition().asVec3(), navigatorUpdateGuard.get());
""", """        // OPENMW_ANDROID_052_SPLIT_GRID
        // Tiles would be built from half a grid and again after the last cell.
        if (mWorldScene->isChangingGrid())
            return;

        mNavigator->update(getPlayerPtr().getRefData().getPosition().asVec3(), navigatorUpdateGuard.get());
"""),
    ],
    "apps/openmw/mwmechanics/actors.cpp": [
        ("""                const bool inRange = isPlayer || dist <= actorsProcessingRange || alwaysActive;
""", """                // OPENMW_ANDROID_052_SPLIT_GRID
                // What an actor stands on may belong to a cell that is not loaded yet.
                const bool isWaiting
                    = MWBase::Environment::get().getWorldScene()->isWaitingForGrid(actor.getPtr().mCell);
                const bool inRange
                    = isPlayer || (!isWaiting && (dist <= actorsProcessingRange || alwaysActive));
"""),
    ],
    "apps/openmw/engine.cpp": [
        ("""    while (localScripts.getNext(script))
    {
""", """    while (localScripts.getNext(script))
    {
        // OPENMW_ANDROID_052_SPLIT_GRID
        // Items in a container or on an actor have the cell of their owner.
        if (mWorld->getWorldScene().isWaitingForGrid(script.second.mCell))
            continue;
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
    raise SystemExit("Split grid change: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Split grid change: " + ("applied" if results else "already applied"))
