# Stutter benchmark (test builds only)

Lua scripts that fly the player along a fixed route and log frame-time spikes,
used to measure the 0.51.0-23 gl4es shader fix. Never add them to a normal
install: they turn on god mode, turn off AI and collision, and quit the game.

1. Install a side-by-side debug build: `gradlew assembleMainlineDebug -PopenmwTestIdSuffix=.perftest`
   and give it a copy of a save and the game data like the normal app.
2. Copy this folder to `/storage/emulated/0/Android/data/com.ast.openmw.perftest/files/bench`
   and write a user `openmw.cfg` in `.../files/OpenMW/config/` with
   `data="/storage/emulated/0/Android/data/com.ast.openmw.perftest/files/bench"` and
   `content=bench.omwscripts`.
3. Start the game with the save. The script waits 6 s, teleports to Seyda Neen,
   flies to Vivec (noclip), cycles rain/ash/snow/clear, spawns every magic-effect
   VFX, does everything a second time and quits.
4. Pull `.../files/OpenMW/config/openmw.log` as `openmw_<label>.log` and run
   `BENCH_LOG_DIR=<folder> python analyze_stutter.py <label> ...`.

The first pass shows first-use costs (shader conversion, compile), the second
pass the same content once it is cached. `simpleperf record --app
com.ast.openmw.perftest` works on the debuggable build; the `BENCH PHASE ...
realtime=` values use the same clock as simpleperf sample times.

## Fixed-view benchmark (`viewbench/`)

Shows the same eight views in every version (Seyda Neen water, Balmora day and
night, sunset, Vivec, underwater, rain, the Balmora interior with the most
lights), 5 s to settle and 5 s to measure each, then quits; about two minutes.
Copy `viewbench/` to `.../files/viewbench` and use `content=viewbench.omwscripts`.
`VBENCH SUMMARY <view> fps=...` has the frame rate; take a screenshot
(`adb exec-out screencap -p`) while the last line is `VBENCH SHOT <view>` to
compare two versions side by side.

## Cell-crossing benchmark (`cellbench/`)

Runs close to the ground at a normal running speed (about 350 units/s) from the
West Gash (cell -7,14) south to (-7,7) and east into Ald'ruhn (-2,7): 12 cell
borders. Copy `cellbench/` to `.../files/cellbench`, use
`data=".../files/cellbench"` and `content=cellbench.omwscripts` in the user
`openmw.cfg`. Each frame over 50 ms is logged as `CBENCH SPIKE ... realtime=...
cell=x,y`; the engine logs `Loading cell ...` at every grid change.

For a per-frame breakdown add these to the launcher's environment line:
`OPENMW_OSG_STATS_FILE=/storage/emulated/0/Android/data/com.ast.openmw.perftest/files/osgstats.txt OPENMW_OSG_STATS_LIST=times;resource`.
Each frame then has `world_time_taken`, `lua_time_taken`, camera `Cull/Draw
traversal time taken` and the resource cache counters. Without
`OPENMW_OSG_STATS_LIST` the file contains no timings.

Measured with this route (0.51.0-23, Retroid Pocket Flip 2, 960x540): half of
the cell borders froze for 335-380 ms, all inside `world_time_taken`. simpleperf
showed 73 % of that time in the patch-50 sun-occlusion ray: its intersection
visitor had its eye point at the world origin, so after each grid change
QuadTreeWorld rebuilt an origin-centred set of object-paging, terrain and
groundcover chunks on the main thread. Fixed by
`buildscripts/patches/openmw051-final/apply-android-sun-ray-view-0523.py`.
