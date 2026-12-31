#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: unchanged navigation mesh tiles come from the caches.

A tile that had been reported before counted as "update" whenever anything in it
changed. Such jobs neither read navmesh.db nor store their result, because the
rule is meant for moving objects. But at each cell border the tiles along the
edge get or lose static neighbours, and they were built again every time.

Now a tile counts as "update" only while it contains an object that has moved
since it was loaded, or if it changes 8 times with less than 250 ms between the
changes (a script that switches an object on and off). All others look in memory
and in navmesh.db first.

The key of navmesh.db holds the place where an object was loaded, not where it
is now, so OpenMW stored tiles with moved objects under the key of the unmoved
ones and read them again later. Such tiles no longer read or write the file. As
an existing file may hold wrong tiles, the tiles get a version number of their
own: a tile from another version is built again once and replaced in the same
row. An older app does the same with the tiles of this one.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-navmesh-static.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_NAVMESH_STATIC"
EDITS = {
    "components/detournavigator/settings.hpp": [
        ("""    inline constexpr std::int64_t navMeshFormatVersion = 2;
""", """    // OPENMW_ANDROID_052_NAVMESH_STATIC
    // Format 2 of OpenMW. Files with this number may hold tiles with moved objects under the key of unmoved ones.
    inline constexpr std::int64_t navMeshFormatVersion = 1002;
"""),
    ],
    "components/detournavigator/recastmesh.hpp": [
        ("""        const std::vector<MeshSource>& getMeshSources() const noexcept { return mMeshSources; }
""", """        const std::vector<MeshSource>& getMeshSources() const noexcept { return mMeshSources; }

        /// OPENMW_ANDROID_052_NAVMESH_STATIC
        /// The transforms in getMeshSources() are those at the time an object was added. With moved objects they do
        /// not describe the mesh.
        bool hasMovedObjects() const noexcept { return mHasMovedObjects; }

        void setHasMovedObjects() noexcept { mHasMovedObjects = true; }
"""),
        ("""        std::vector<MeshSource> mMeshSources;

        friend""", """        std::vector<MeshSource> mMeshSources;
        bool mHasMovedObjects = false;

        friend"""),
    ],
    "components/detournavigator/tilecachedrecastmeshmanager.hpp": [
        ("""#include <map>
#include <memory>
""", """#include <chrono>
#include <map>
#include <memory>
"""),
        ("""            std::optional<Report> mLastNavMeshReport;
        };
""", """            std::optional<Report> mLastNavMeshReport;
            bool mMoved = false;
        };

        // OPENMW_ANDROID_052_NAVMESH_STATIC
        struct StaticChange
        {
            std::chrono::steady_clock::time_point mTime;
            int mCount = 0; // changes in quick succession before this one
        };
"""),
        ("""        std::vector<TilePosition> mReportedTiles;
""", """        std::map<TilePosition, StaticChange> mStaticChanges;
        std::vector<TilePosition> mReportedTiles;
"""),
        ("""        inline void addChangedTiles(const std::optional<TilesPositionsRange>& range);
""", """        inline void addChangedTiles(const std::optional<TilesPositionsRange>& range);

        inline bool isCacheableChange(const TilePosition& tilePosition, std::chrono::steady_clock::time_point now);
"""),
    ],
    "components/detournavigator/tilecachedrecastmeshmanager.cpp": [
        ("""        const TilesPositionsRange infiniteRange{
""", """        // OPENMW_ANDROID_052_NAVMESH_STATIC
        // A script may toggle an object every frame. Such changes must keep the minimum update interval.
        constexpr std::chrono::milliseconds quickChangeInterval(250);
        constexpr int maxQuickChanges = 8;

        const TilesPositionsRange infiniteRange{
"""),
        ("""        mReportedTiles.clear();
        mCache.clear();
""", """        mReportedTiles.clear();
        mStaticChanges.clear();
        mCache.clear();
"""),
        ("""            if (!it->second->mObject.update(transform, areaType))
                return false;
""", """            if (!it->second->mObject.update(transform, areaType))
                return false;
            it->second->mMoved = true;
"""),
        ("""            mReportedTilesBuffer.clear();
""", """            const std::chrono::steady_clock::time_point now = std::chrono::steady_clock::now();
            std::erase_if(mStaticChanges, [&](const auto& v) { return now - v.second.mTime > quickChangeInterval; });
            mReportedTilesBuffer.clear();
"""),
        ("""                    changeType = wasReported ? ChangeType::update : ChangeType::add;
""", """                    changeType = wasReported && !isCacheableChange(tilePosition, now) ? ChangeType::update
                                                                                      : ChangeType::add;
"""),
        ("""    TileCachedRecastMeshManagerStats TileCachedRecastMeshManager::getStats() const
""", """    bool TileCachedRecastMeshManager::isCacheableChange(
        const TilePosition& tilePosition, std::chrono::steady_clock::time_point now)
    {
        for (auto it = mObjectIndex.qbegin(makeIndexQuery(tilePosition)); it != mObjectIndex.qend(); ++it)
            if (it->second->mMoved)
                return false;
        const auto [it, inserted] = mStaticChanges.try_emplace(tilePosition, StaticChange{ .mTime = now });
        if (inserted)
            return true;
        it->second.mTime = now;
        return ++it->second.mCount < maxQuickChanges;
    }

    TileCachedRecastMeshManagerStats TileCachedRecastMeshManager::getStats() const
"""),
        ("""        Version version;
        bool hasInput = false;
        {
            const std::lock_guard lock(mMutex);
            for (auto it = mWaterIndex""", """        Version version;
        bool hasInput = false;
        bool hasMovedObjects = false;
        {
            const std::lock_guard lock(mMutex);
            for (auto it = mWaterIndex"""),
        ("""                    object.getTransform(), object.getAreaType());
                hasInput = true;
""", """                    object.getTransform(), object.getAreaType());
                hasInput = true;
                hasMovedObjects = hasMovedObjects || it->second->mMoved;
"""),
        ("""        return std::move(builder).create(version);
""", """        std::shared_ptr<RecastMesh> result = std::move(builder).create(version);
        if (hasMovedObjects)
            result->setHasMovedObjects();
        return result;
"""),
    ],
    "components/detournavigator/asyncnavmeshupdater.cpp": [
        ("""            if (job.mChangeType != ChangeType::update && mDbWorker != nullptr)
""", """            // OPENMW_ANDROID_052_NAVMESH_STATIC
            if (job.mChangeType != ChangeType::update && mDbWorker != nullptr && !recastMesh->hasMovedObjects())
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
    raise SystemExit("Navigation mesh caches: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Navigation mesh caches: " + ("applied" if results else "already applied"))
