# OpenMW-Android – notes for Claude

Android port of OpenMW 0.52.0 (Morrowind engine, upstream commit
`6624b6b9355a58d3f6f79a629c9694d904dc1b3c`; up to 0.51.0-24 it was OpenMW 0.51.0,
`f4bec41444214a7903bebd178389ca22ca13f646`) with its own launcher. This folder
is the `source/` directory of https://github.com/Andiweli/OpenMW-Android; the
owner keeps it locally as `E:\Development\Android\OpenMW\OpenMW-Android`.

## Working with the owner

- The owner is not a programmer. Answer in **German**, plainly; explain what to
  do step by step (PowerShell commands, Android Studio).
- Commit messages, changelogs and anything posted on GitHub are in **English**.
  No model names in commits.
- After every change, give a short **English changelog** entry for the next
  release (GitHub release notes format, `## OpenMW-Android 0.52.0-N` + bullets).
- When working remotely (not in this folder), the owner gets changes as a ZIP
  whose root folder is `OpenMW-Android/` (= this folder). Deleted files are
  listed in `ZU-LOESCHEN.txt`. When working directly in this folder, just edit.
- The owner builds the APKs in Android Studio (flavors `mainline` and
  `automotive`, e.g. `bundleAutomotiveRelease`) and rebuilds the native library
  with the PowerShell tools in `tools/` (WSL). Scripts are blocked by the
  execution policy unless started as
  `powershell -ExecutionPolicy Bypass -File tools\<script>.ps1`.

## Git and releases

- `main` = what is released. Work happens on a feature branch; push to `main`
  only when the owner says the version is ready ("bitte auf main"), **before**
  the owner creates the GitHub release, so the release tag points at the right
  commit. (Tags `0.51.0-19` and `0.51.0-20` were created too early and point at
  the previous version's code.)
- The owner creates releases and tags, deletes branches and closes issues on
  GitHub. Cloud sessions cannot delete branches or move tags (HTTP 403).
- Pull requests from users: review carefully (completeness, placeholders,
  arrays, security, mergeability) and report before merging.

## Versioning

`app/build.gradle`: `openMwVersionCode` / `openMwAndroidVersionName`
(lines ~11–12) **and** the identity check (lines ~149–151) must match, e.g.
`5205` / `0.52.0-5`. Bump the version when a released version gets new
changes.

## Build gate (`verifyOpenMwPayload` in app/build.gradle)

A long list of string checks runs before every build. Typical failures:
- "permanent renderer patches and final release-log cleanup": the local
  `buildscripts/patches/openmw052/apply-android-runtime-baseline.py` is
  missing or differs from the repository version.
- Native library SHA-256 mismatch: the gate checks
  `buildscripts/openmw-052-0001-libopenmw.sha256`; run
  `tools\build-openmw-052.ps1` (see "Native engine build") to rebuild the engine
  and rewrite it.
- `openmw.base.cfg` must have exactly one `user-data=` line; OpenMW 0.52 brings
  its own, and a second one stops the game with "option 'user-data' cannot be
  specified more than once".
- gl4es SHA-256 mismatch: since 0.51.0-23 the gate also checks
  `buildscripts/gl4es-0523-libGL.sha256`; run
  `tools\apply-gl4es-0523-linear-preproc.ps1` (WSL, about a minute, rebuilds only
  libGL.so).
- `android_optics_051.omwfx`: OMWFX allows comments only inside `{ }` blocks;
  a comment at file level makes OpenMW silently skip the whole technique. The
  gate rejects that.
- Leftover files from older launcher versions are named in the error; delete
  them.
- Localization: every locale must contain every English string key, and the
  arrays in `requiredLocalizedArrays` must have the same item count.

## Languages

Launcher locales: en (`values/`), de, fr, pl, ru, sv, ko. **Every new string
goes into all seven** (`strings.xml` or `launcher_preferences.xml`). New
translated arrays are added to `requiredLocalizedArrays`; value arrays live
only in `values/strings.xml` with `translatable="false"`. Lua l10n for the
handheld radial menu and the cheat menu: `handheld-assets/.../l10n/OMWRadialMenu`
and `cheats-assets/.../l10n/OMWCheats` (`<locale>.yaml`).

Game text encodings (launcher "Zeichenkodierung"): win1250, win1251, win1252.
Since 0.51.0-24 single plugins can be read as UTF-8 ("UTF-8 plugins",
`OPENMW_UTF8_CONTENT_FILES`), and "Korean game text" (`pref_korean_ui`) adds a
Hangul font and Korean l10n for OpenMW's menus (see Patches 52-55). Other
scripts (Japanese, Chinese, Greek, ...) would need their own font folder in the
same way.

## Native engine build (0.52)

`powershell -ExecutionPolicy Bypass -File tools\build-openmw-052.ps1` does
everything: it applies the patch chain to a fresh OpenMW 0.52.0 source copy,
builds in WSL under `~/openmw052` (Linux disk, first run 30-40 min, later runs
only what changed), and installs the stripped `libopenmw.so`, the symbols
(`buildscripts/symbols`), the engine resources (`app/src/main/assets/libopenmw`)
and the SHA file. Log: `buildscripts/openmw-052-0001-openmw.log`. The third-party
libraries (`buildscripts/prefix/arm64`) and the NDK r26b are the 0.51 ones and
are copied once. The 0.51 build tree and `buildscripts/patches/openmw051-final`
stay unchanged (the 0.51 tools still work on them).

LuaJIT is the exception: it was raised from April 2023 to November 2026
(`LUAJIT_VERSION` in `buildscripts/CMakeLists.txt`, patches in
`buildscripts/patches/luajit`). After a change run
`wsl bash tools/build-luajit-052.sh` (under a minute), then
`tools\build-openmw-052.ps1`, which stops if the prefix holds another version. The
old version found no memory for compiled scripts close enough to the 100 MB
`libopenmw.so`, tried again all the time, and mostly ran scripts interpreted. The new one
always compiles them. As on a desktop, compiled loops do not count towards
`[Lua] instruction limit per call` (only used with `lua profiler = true`).

## Native engine patches

Engine changes are Python patchers in `buildscripts/patches/openmw052/` (exact
anchor, a unique marker comment `OPENMW_ANDROID_052_...`, `#ifdef ANDROID`).
**`apply-all.sh` in that folder is the only list of the patch chain**; the CMake
superbuild and the build tool both call it. It needs an unpatched tree and
leaves a finished one alone. A new patcher goes at the end of its list, and the
"already applied" check at the top must look for the marker of the last one.
The GLES2 shader problems that only show on a phone: `glEnablei`, float depth
targets and depth blits do not exist, and `openmw.log` shows them as "FBO setup
failed" or as warnings repeated thousands of times.

gl4es (libGL.so) patches are separate: `buildscripts/patches/gl4es/*.py` in the
`PATCH_COMMAND` of the gl4es ExternalProject in `buildscripts/CMakeLists.txt`
(`apply-powervr-packed-depth-stencil.py`, `apply-linear-preproc.py` and the three
below). Rebuild them with `tools/build-gl4es-0523.sh` (direct ndk-build, OpenMW
untouched).
- `apply-dxt-pass.py`: DXT1/3/5 textures go to the driver compressed, with the
  mipmaps of the file, instead of being decoded to RGBA8 (4-8 times the memory).
  Only if the game's own GL context reports ES 3 and
  `GL_EXT_texture_compression_s3tc`; other GPUs, sRGB, sizes that are not a
  multiple of 4 and texture shrinking keep the decoder. logcat `LIBGL`: "DXT
  textures are passed to the driver" or "decoded". `LIBGL_DXTPASS=0` in the
  environment line switches it off for comparison.
- `apply-shader-cache.py` (+ `shadercache.c`): converted shaders are kept in
  `gl4es.shadercache` in the app's code cache folder (`LIBGL_SHADERCACHE`, set in
  `GameActivity`), which Android empties on every app update. The key holds the
  source, all gl4es settings and GPU features; another build of libGL.so starts
  the file anew. At most 16 MB. logcat `LIBGL`: "shader cache: N shaders".
  `LIBGL_SHADERCACHE=0` in the environment line switches it off.
- `apply-late-init.py`: gl4es starts the driver in `JNI_OnLoad` instead of a library
  constructor. In the constructor it held the linker lock and now and then
  waited for ever for a driver thread: black screen at the start.

OpenSceneGraph and MyGUI (static, linked into libopenmw.so) patches are
`buildscripts/patches/osg/*.patch` and `buildscripts/patches/mygui/*.py`; the
lists in `buildscripts/CMakeLists.txt` define their order. After a change run
`wsl bash tools/build-libs-052.sh` (rebuilds only these two libraries), then
`tools\build-openmw-052.ps1`, because the engine compiles their headers. The
prefix holds a fingerprint of the patches it was built with
(`share/openmw-android/`), and the engine build stops with a message if it does
not match.

Changes from 0.51 to 0.52: Patch 51 and `0002-static-osg-link.patch` are gone
(0.52 fixes the sun ray view itself), as are the old fog and wet-world water
patches (0.52 has its own `uniform Fog fog` and refracts from a copy of the
opaque scene). `apply-android-gl4es-core-inline.py` was rewritten: gl4es cannot
link the helper shader objects, so all light/view helpers are inlined. New:
- Patch 56 `apply-android-build-052.py`: builds with SDL 2.0.22 (0.52 asks for
  2.26) and NDK r26.
- Patch 57 `apply-android-shadow-receiver.py`: installs the released shadow
  receiver pair from `openmw052/shaders/` (grazing angle fix, cubic PCF), which
  0.51 had only in the app assets.
- Patch 58 `apply-android-opaque-depth.py`: water, soft particles and distortion
  read a copy of the opaque scene. gl4es' `glBlitFramebuffer` drops depth and
  left the colour target at its clear colour (water looked like plain fog), so
  both copies are drawn with a fullscreen triangle, depth as packed RGBA8;
  skipped while nothing reads them. Also projective water screen coordinates.
- Patch 59 `apply-android-gles2-state.py`: water reflection with
  `GL_DEPTH24_STENCIL8` (0.52 asks for a float depth target, "FBO status=
  0x8cd6"), no `glEnablei` in terrain passes (it logged a warning for every
  draw call, 130,000 in 40 s).
- Patch `apply-android-terrain-single-pass.py`: near terrain chunks were drawn
  once per texture layer, each time with shadow, lighting and fog. Up to four
  layers without normal, parallax or specular map are now drawn at once, lit
  one time (define `terrainMulti` in `terrain.frag`). Needs 8 free texture
  units (`getAvailableTextureUnits`), otherwise one draw per layer as before.
  `OPENMW_ANDROID_TERRAIN_LAYERS=0` in the environment line switches it off for
  comparison. Library and `terrain.frag` must come from the same build.
- Patch `apply-android-shadow-filter-steps.py` (shader only): the receiver
  slope in `shadows_fragment.glsl` is solved only for pixels inside the shadow
  map, and the taps step the receiver depth instead of rebuilding it. Same taps,
  weights and bias. Edits the released receiver after Patch 57, so a new version
  of `openmw052/shaders/shadows_fragment.glsl` may need new anchors here.
- Patch `apply-android-shader-skip-lookups.py` (shaders only): no shadow map
  lookup where the sun adds no light (vertex lighting) or the water has no
  glint, 2-3 instead of 11 depth reads on deep water, two wave texture reads
  only while it rains. The picture stays the same.
- Patch `apply-android-controller-menus.py` (0.52.0-2, issue #31), host test
  `tools/tests/run-controller-menu-tests.py`: a held D-pad button repeats in the
  menus (0.4 s, then every 0.08 s) by sending the whole button event again
  through `gamepadToGuiControl`, so it works with and without "controller
  menus"; no extra Lua event. The left stick click (gamepad cursor on/off) is a
  separate choice (`CursorChoice`) that touch does not reset: per window with
  "controller menus", for all menus without. Every other caller of
  `setGamepadGuiCursorEnabled` (Lua, window change) drops the choice.
- Patch `apply-android-gendered-ranks.py` (0.52.0-2, issue #30), docs
  `tools/GENDERED-RANKS.md`, host test `tools/tests/run-gender-markers-tests.py`:
  `{male|female}` in faction rank names. Our own extension, other OpenMW
  versions show the marker as text.
- Patch `apply-android-single-opaque-copy.py`: the copy of Patch 58 is made once,
  right before the water. Before, objects on the far side of the water caused a
  second one. Soft particles and distortion still get theirs earlier.
- Patch `apply-android-direct-scene.py`: without post-processing the scene is
  drawn straight into the window. With shader water in view it starts in the
  scene texture, and one triangle moves colour and depth into the window right
  before the water. gl4es cannot write `gl_FragDepth`, so
  `androidbackbuffercopy.cpp` calls the GLES 3 driver and restores its state.
  Post-processing, launcher gamma, antialiasing, soft particles, size changes,
  loading screens and windows without 8 bit colour, 24 bit depth and 8 bit
  stencil use the scene texture as before. `openmw.log`: "Scene in the back
  buffer: on" or "off". Draw callbacks must ask `isOnBackBuffer()`, not
  `isEnabled()`: the previous frame is still drawn while a setting changes.
  Only tested on Adreno, so other GPUs keep the old way unless
  `OPENMW_ANDROID_DIRECT_SCENE=1` is in the environment line; `=0` switches it
  off everywhere.
- Three patches against hitches while walking; each has an off switch for the
  environment line:
  - `apply-android-actor-preload.py`: the cell preloader also loads the
    equipment of NPCs and, above 6 GB of memory, all candidates of levelled
    creature lists, each model once. `OPENMW_ANDROID_PRELOAD_ACTORS=0`.
  - `apply-android-paging-cell-objects.py`: activators, doors and containers no
    longer go into active-grid chunks. Each was taken out again while its cell
    loaded, and the chunk was built twice. `OPENMW_ANDROID_PAGING_LEAVE_OUT=0`.
  - `apply-android-chunk-worker.py`: a camera that moved keeps its chunks until
    the work queue has built the new ones (`QuadTreeWorld::BackgroundUpdate`).
    `ObjectPaging` builds a chunk again if its references changed meanwhile.
    Every change of the references and the removal of the cached chunks happen
    under `mRefTrackerMutex`; a finished chunk must always reach the cache, or
    its objects are drawn twice after a cell change.
    `OPENMW_ANDROID_CHUNK_WORKER=0`.
- Library patches (less CPU time, same picture). Draw state:
  `osg/android-uniforms-by-id`, `android-skip-unchanged-state`,
  `android-state-graph-path`, `android-apply-changed-state`
  (`OPENMW_ANDROID_CHANGED_STATE=0` turns it off). Cull: `android-cull-inherit-planes`,
  `android-affine-bounds`, `android-matrix-neon`, `android-node-path-matrix`,
  `android-state-graph-table`, `android-cull-matrix-refs`. Vertex data:
  `android-particle-arrays`, `android-shadow-positions`, `android-buffer-flush`.
  Particles: `android-particle-update`. CPU cache:
  `android-prefetch` (`OPENMW_ANDROID_PREFETCH=0` turns it off). MyGUI:
  `mygui/apply-skip-empty-layers.py`. Each patch file starts with what it does and
  needs. The engine side is in `apply-android-uniform-stacks.py`,
  `-shadow-positions.py`, `-shadow-leaves.py` and `-water-prefetch.py`. Rules for
  new engine code: never remove entries from `osg::State`'s uniform map; a draw
  callback that changes a uniform of a state set already on the stack must apply it
  with `PerContextProgram::apply()` or push the state set again; call
  `registerLeaves()` when filling `StateGraph::_leaves` directly; a culling set
  below a transform holds valid planes only where its mask is set.
- Patch `apply-android-gyro.py` (0.52.0-3, issue #38), host test
  `tools/tests/run-gyro-tests.py`: OpenMW's own gyro aiming. It turned both axes
  the wrong way round on devices whose natural orientation is landscape
  (ROTATION_0/180), and the sensor kept running in the background. Launcher:
  Controls > Gyroscope, `ui/activity/GyroSettings.kt` writes `[Input]` in
  settings.cfg. SDL 2.0.22 has no gyro of Bluetooth controllers on Android.
- Patch `apply-android-dialogue-keywords.py` (0.52.0-3, issues #39, #40, #42,
  #43), docs `tools/DIALOGUE-KEYWORDS.md`, host test
  `tools/tests/run-dialogue-keywords-tests.py` (`--before` compares with an older
  tree): case folding beyond ASCII in the topic search (`lettercase.hpp`, always
  on, same length in UTF-8 only), and three options, off by default:
  `OPENMW_DIALOGUE_WHOLE_WORDS`, `_WORD_FORMS`, `_INNER_TOPICS`
  (`ui/activity/DialogueOptions.kt`, Game settings > Advanced > Language).
  Edits the code of Patch 53, so it must come after it.
- Patches for less CPU time in the engine, same picture. Each stands alone; when
  the last one of the chain is dropped, change the marker check in `apply-all.sh`:
  - `apply-android-shared-arrays.py` with `sharedarrays.hpp`: the objects of a
    paged chunk lie in common vertex arrays, so OSG and gl4es bind less. Models
    are shared between threads and only read; the chunk gets copies. Merged
    geometry in every chunk, other objects only in active-grid chunks and with
    8 GB of memory or more. An empty `RefnumMarker` in front keeps picking right.
    `OPENMW_ANDROID_SHARED_ARRAYS=0`.
  - `apply-android-skinning.py`: skinning loop with arm64 vector instructions,
    bit for bit the result of the old loop, which other ABIs keep. A change to
    one of the two loops in `riggeometry.cpp` has to go into the other as well.
  - `apply-android-rig-culling.py`: each skinned part is tested against the view
    with its own box, unless the model states wrong bone spheres. A part outside
    the view keeps its last pose, which only rays from Lua mods can hit.
    `OPENMW_ANDROID_RIG_CULLING=0`.
  - `apply-android-key-segments.py`: keyframe interpolators keep their two keys.
  - `apply-android-light-slabs.py` with `lightslabs.hpp`: from 16 lights on an
    object tests only the lights near it.
  - `apply-android-idle-objects.py`: doors, containers and activators without an
    animation leave `CharacterController::update` at once. New work for objects
    in there must be added to the condition.
  - `apply-android-first-node-path.py`: `SceneUtil::getFirstParentalNodePath`
    instead of collecting all paths to the root.
  - `apply-android-focus-ray.py`: no object lookup while nothing is ignored.
- Two patches for the GPU cost of shader water, same picture; each has an off
  switch for the environment line:
  - `apply-android-reflection-in-view.py`: the reflection is only rendered when
    the water surface passed the culling of the same view in the same frame, and
    once after a cell change to build its shaders. The reflection node must stay
    behind the scene root in the graph, and nothing but the water shader may read
    its texture. `OPENMW_ANDROID_REFLECTION_IN_VIEW=0`.
  - `apply-android-ripples-idle.py`: the ripple simulation stops 600 passes after
    the last ripple within its texture, when only rounding noise is left. Fewer
    passes would freeze a rest of the waves. `OPENMW_ANDROID_RIPPLES_IDLE=0`.
- Three patches for less GPU work, same picture:
  - `apply-android-opaque-casters.py`: shadow casters without an alpha test have
    their own program (`shadowcasting_opaque.vert/.frag`, no `discard`). Both files
    are in the launcher's list of shaders that it restores at every start
    (`syncAndroidShaderCompatibilityResources`), because an app update with the
    same OpenMW version does not renew the user's resources folder. Without them
    the engine logs "Failed to open shader" and draws as before. The position must
    stay the same as in `shadowcasting.vert`. `OPENMW_ANDROID_OPAQUE_CASTERS=0`.
  - `apply-android-shadow-filter-math.py` (shader only): fewer operations per pixel
    in `shadows_fragment.glsl`. Edits the code of
    `apply-android-shadow-filter-steps.py`, so it must come after it.
  - `apply-android-triangle-order.py` with `triangleorder.hpp`: opaque NIF shapes and
    the terrain list their triangles so that the GPU reuses shaded vertices. Runs
    once while a model is loaded, about 0.2 us per triangle on a PC. Vertices keep
    their numbers. A shape is left alone if triangles that lie on each other would
    change places. A model that gets blending after loading must be excluded in
    `orderTriangles`, like the sky. `OPENMW_ANDROID_TRIANGLE_ORDER=0`.
- Two patches for the navigation mesh thread, one for hitches at cell borders:
  - `apply-android-navmesh-movers.py` with `navigatorcooldown.hpp`: an object
    that moves without a break (Vivec's gondolas) updates the mesh for 3 s as
    before, then when it stops or after 5 s and every 10 s. Doors are never
    limited. New code that moves objects must call `updateMovingNavigatorObject`.
  - `apply-android-navmesh-static.py`: only tiles with an object that has moved
    since it was loaded are always built again, all others look in memory and in
    `navmesh.db` first. The keys hold the place where an object was loaded, so
    tiles with moved objects must stay out of the file
    (`RecastMesh::hasMovedObjects`). OpenMW stores them, therefore
    `navMeshFormatVersion` is 1002 instead of 2: after the update each region
    builds its tiles once more on the first visit, and a `navmesh.db` made on a
    PC is built again as well. If OpenMW raises its number, use 1000 plus the new one.
  - `apply-android-split-grid.py`: `Scene::startGridChange` and `stepGridChange`
    load the new cells one per frame, switch the paging grid and then unload the
    old cells. Until then 12 to 14 cells are active, and the MWScripts and actors
    of the new ones wait (`isWaitingForGrid`), Lua scripts do not. A step may run
    while a menu is open, so it must not use the loading screen. Everything but a
    step into the next preloaded cell still goes through `changeCellGrid`, which
    completes a started change.
    `OPENMW_ANDROID_SPLIT_GRID=0`.
- Five patches for less CPU time in physics, scripts and the frame loop. Each stands
  alone; when the last one of the chain is dropped, change the marker check in
  `apply-all.sh`:
  - `apply-android-self-sweep.py`: the sweep of a moving actor leaves out the actor's
    own collision object before Bullet tests it.
  - `apply-android-triangle-sweep.py` with `trianglesweep.hpp`: terrain and mesh
    shapes pass on only the triangles an actor's box can touch. The filter sits in
    the shapes of the engine, because Bullet is prebuilt. New shapes for the
    collision world should be created as `SweepFilterShape` as well.
  - `apply-android-idle-scripts.py`: an `onUpdate` handler that returns
    `'skipUpdates', n` rests for n updates (n < 0: for good). Only the built-in
    `animationcontroller.lua` and `music/actor.lua` use it; combat music can start
    up to 5 frames later. Input actions without a binding are skipped. The three
    changed scripts (`input/smoothmovement.lua`, `mechanics/animationcontroller.lua`,
    `music/actor.lua` in `resources/vfs/scripts/omw`) are in the launcher's list that
    is restored at every start (`syncAndroidShaderCompatibilityResources`), because an
    app update with the same OpenMW version does not renew them. Only our `resources`
    folder is written, mods override these scripts from their own data folders.
    `build.gradle` checks both; a further changed script must be added in both places.
  - `apply-android-shared-scripts.py`: a script is compiled once and every sandbox
    gets a closure of it, so LuaJIT compiles its functions once for all actors.
    Nothing may be put in front of that function: a local variable there would be shared.
  - `apply-android-frame-chores.py`: enchanted items of other actors and containers
    recharge four times a second, the HUD boxes move only with the sneak icon, skills
    and attributes are compared in every 8th frame while no menu is open.

- `apply-android-surface-lifecycle.py` with `androidsurface.hpp`: Home and the return,
  also while the game loads. `SDLActivity.java` belongs to it.
  - Never release the GL context for a pause. Without a context every GL call is
    ignored, but OSG takes the data for uploaded and never sends it again (black or
    missing ground, "Error attaching FBO" in the log). The context stays bound to the
    old surface, `RebindCallback` binds it to the new one in the thread that draws.
  - `Engine::frame()` does not draw in the background. Loops outside of it must not draw
    without a surface either. While the game loads ask `AndroidSurface::isAvailable()`,
    because `WindowManager::isWindowVisible()` only follows after the loading.
  - Order in `SDLActivity.java`: `omwSurfaceDestroyed()` before
    `onNativeSurfaceDestroyed()`, `omwSurfaceRecreated()` after `onNativeSurfaceChanged()`.
- `apply-android-exp-fog-guard.py` (issue #45): on a Mali-G610 everything near the
  camera turned black with Exponential Fog, as if the `max(0.0, ...)` inside the
  `exp()` were missing. The formula in `fog.glsl` and its copy for post-processing
  shaders (`components/fx/pass.cpp`) no longer rely on it. Leaving the `max()` out on
  an Adreno gives the picture of the report.
- `apply-android-cheaper-water.py` with `rain_ripples.glsl`: on an Adreno 830 the
  length of the water shader costs time even where its code is skipped, so keep it
  short and use loops. The rain ripples hash each drop once, without `pow()`, and their layers are a
  loop: written out, two layers cost as much as five. Without rain the water uses a
  second program (`@rainRipples` = 0, `water.cpp`); the first two frames with water use
  the one with rain, so both are built before the rain starts. `rain_ripples.glsl`
  replaces the original (checked by SHA-256) and is in the launcher's list of restored
  files.
  - Measured on a Retroid Pocket Flip 2 (Adreno 650, 1080p, shadows and OMWFX effects
    on, average of two rounds each, 0.52.0-4 against 0.52.0-5): looking down at the sea
    26 -> 33 fps in rain and 37 -> 42 in clear weather, canal in Vivec 36 -> 41 and
    42 -> 46, Seyda Neen up to 6 % more, under water 6 to 10 %. Views without water are
    unchanged.
  - Versions before 0.52.0-5 do not restore `rain_ripples.glsl`. To measure an older
    version after a newer one, put its original file into the user folder first.

Shaders are read from the user folder at run time
(`Android/data/<pkg>/files/OpenMW/resources/shaders`), not from the private
copy; the launcher restores them from the APK at every start, and the built-in Lua
scripts changed for Android as well.

Clustered lighting needs GLSL 430 and stays off on Android.

Current Android patches beyond the baseline (numbers and names from 0.51, all
still applied in 0.52 except 51):
- Patch 46 `apply-android-best-attack.py`: `OPENMW_BEST_ATTACK` = average / max
  / min (launcher: Gameplay > Combat > "Best attack by").
- Patch 47 `apply-android-levelup-cancel.py`: controller B closes the level-up
  window like Escape (issue #19).
- Patch 50 `apply-android-performance-0522.py` (0.51.0-22, tool
  `tools/apply-openmw-051-patch50-performance.ps1` → `tools/build-openmw-051-0522.sh`):
  `OPENMW_ANDROID_SWAP_INTERVAL` + `OPENMW_ANDROID_REFRESH_HZ` from the launcher
  (`DisplayPacing.kt`); N > 1 vblanks are paced with
  `EGL_ANDROID_presentation_time` because Adreno rejects eglSwapInterval > 1;
  sun occlusion for `android_optics_051`; optional `OPENMW_ANDROID_PERF_LOG=1`
  (logcat `OpenMW-Perf`) and `OPENMW_ANDROID_SUN_RAY=bullet`. Native release
  flags are `-O3 -DNDEBUG` + ThinLTO (before 0.51.0-22 asserts were active).
- Patch 51 `apply-android-sun-ray-view-0523.py` (0.51.0-23, tool
  `tools/apply-openmw-051-patch51-sun-ray-view.ps1` → `tools/build-openmw-051-0523.sh`):
  the 20 Hz OSG sun-occlusion ray sets the intersection visitor's eye point to
  the camera. osgUtil leaves it at the world origin, and QuadTreeWorld picks
  chunks for intersection visitors from that point, so after every cell grid
  change the ray rebuilt an origin-centred object-paging/terrain/groundcover
  chunk set on the main thread (335-380 ms hitches at about half the borders).
  **Not in 0.52:** OpenMW does this itself now.
- Patches 52-55, Korean (0.51.0-24, issue #22, contributed by munument1 in
  PRs #24-#27, adapted; tool `tools/apply-openmw-051-patch52-korean.ps1` →
  `tools/build-openmw-051-0524.sh`; docs `tools/UTF8-CONTENT.md`,
  `KOREAN-TOPICS.md`, `VIDEO-SUBTITLES.md`, `VOICE-SUBTITLES.md`; host tests in
  `tools/tests/`, run against a fresh tree from the tarball):
  - 52 `apply-android-utf8-content.py` (+ `androidcontentencoding.hpp`):
    `OPENMW_UTF8_CONTENT_FILES` = LF-separated plugin names read as UTF-8; all
    other plugins keep the global encoding.
  - 53 `apply-android-korean-topics.py`: Korean topic matching with particles
    and endings, UTF-8-BOM .top/.mrk, .dsp captions, .jrn aliases, Hangul journal
    index. Our changes: topics of 2+ syllables accept any Hangul tail (marker
    `..._KOREAN_TOPICS_ANY_TAIL`), lazily built alias index in
    Translation::Storage (`..._KOREAN_TOPIC_ALIAS_INDEX`), bounds check in
    `MWList::onItemSelected`.
  - 54 `apply-android-video-subtitles.py`: sibling UTF-8 `.srt` for videos.
    Our changes: GUI-thread check (the menu video runs on its own thread),
    `VFS::find` instead of get/try, caption escaped with `toTagsString`.
  - 55 `apply-android-voice-subtitles.py`: `OPENMW_SYNC_VOICE_SUBTITLES=1`
    keeps a voiced subtitle until the voice ends, at least the normal time.
    Our changes: compile fix (`const auto` for the NotNullPtr), minimum time.

Settings the launcher passes to the engine: environment variables set in
`GameActivity` (`Os.setenv`), `settings.cfg` via `MainActivity`
(`configureDefaultsBin`, `updateSettingsSection`), and Lua settings storage via
`ui/activity/LuaSettingsController.kt` (e.g. Toggle sneak, which OpenMW 0.51
keeps in Lua, not in settings.cfg). Before adding a launcher setting, check
that the current OpenMW still reads that key (`files/settings-default.cfg`).
Preference and migration keys with `omw051` in the name keep that name, so the
settings of existing users survive the update.

## Launcher (Kotlin)

- `ui/launcher/`: `LauncherHomeView` (home screen), `LauncherStyle` (colours,
  64 dp control height, page frame), `PreferencePageView` (renders preference
  XML in the CubeEvil4 style: labelled rows, one column of cells with name on
  top and value below, arrow fields for choices and sliders, explanations below
  each group). Row labels are in `PreferencePageView.GROUPS` (key of the first
  setting → label string).
- Settings XML: `res/xml/settings.xml` (controls, graphics, audio),
  `game_settings.xml` + `gs_*.xml` (game settings pages), `gs_advanced.xml`.
- Saves folder: `file/UserDataLocation.kt`; when a folder is chosen, the user
  config (`settings.cfg`, user `openmw.cfg`, key bindings) lives in
  `<folder>/config` too.
- Automatic game data search: `file/GameDataSearch.kt`.
- Korean (since 0.51.0-24, `ui/activity/KoreanSupport.kt`, Game settings >
  Advanced > Language): `pref_korean_ui` copies `src/main/korean-assets/korean-ui`
  (Galmuri11.ttf, OFL; `.omwfont` definitions; `l10n/*/ko.yaml`) to
  `files/korean-ui` (again only after an app update), adds it as `data=`, forces
  TrueType (no `Fonts_Font_` fallback lines), lets `FontSizeOverride` scale the
  Korean `.omwfont` files and sets `[General] preferred locales = ko,en` (the
  previous value is restored when switched off). `pref_utf8_plugins` (string
  set, chosen from the enabled plugins) and `pref_voice_subtitles_sync` become
  the env vars of Patches 52 and 55 in `GameActivity`. Measured: ~130 MB more
  PSS, ~0.7 s longer start.
- "Skip launcher" (`pref_skip_gui`, since 0.51.0-24): `MainActivity` shows a
  start screen while the game is prepared (at least 2 s); touch or any key
  opens the launcher, the key's release is swallowed. While it is on, a dynamic
  app shortcut "Open launcher" (`ACTION_OPEN_LAUNCHER`, CLEAR_TOP + SINGLE_TOP)
  exists; with the game already running it just returns to the game.
- Launcher and game share one process and the engine can only start once in it.
  `GameActivity` is `singleTask`, and a `MainActivity` that finds `gameLaunched`
  set only brings the game back (`returnToGame()`). Android opens such a second
  launcher when the app was first started without its icon.

## Touch controls

`ui/controls/`: `Osc.kt` (on-screen buttons), `Osk.kt` (on-screen keyboard;
real key presses outside text fields, text inside), `CustomKeys.kt` (player-made
buttons bound to any key, optional "show in menus"), `LeftMove.kt` (left stick:
stick / free / fixed), `RightLook.kt` (right stick or swipe area). Layout editor:
`ui/activity/ConfigureControls.kt`. Handheld mode hides the touch overlay on
purpose – the owner wants it that way.

## Performance notes (Retroid Pocket Flip 2 / Adreno 650)

PRs #34-#37 in 0.52.0-3 (30.12.2026, average of two rounds, "without" is 0.52.0-3 with
only the five issues). Post-processing off, 1080p:

| View (fps) | without | with |
|---|---|---|
| Seyda Neen water | 48.0 | 51.4 |
| Balmora day | 56.8 | 60.0 |
| Seyda Neen sunset | 51.5 | 56.2 |
| Vivec | 45.8 | 59.6 |
| Underwater | 46.8 | 49.0 |
| Balmora night | 52.1 | 60.0 |
| Seyda Neen rain | 37.5 | 39.9 |
| Balmora temple | 60 | 60 |

- OMWFX at 1080p: +2 to +19 % outdoors. Graphics memory 30-45 MB less with
  post-processing off (direct drawing), the same with OMWFX.
- `cellbench` (960x540, OMWFX): time lost in long frames 773 -> 486 ms (three runs
  without, two with), longest hitch 131-211 -> 82-139 ms.
- The launcher's "no shaders" leaves `[Post Processing] enabled` as it is. For tests
  without post-processing set it to `false`, or PR #34 does nothing.
- Uneven frame times in the game do not mean uneven pictures. With the prefetch of PR
  #37, 7-11 % of the frames at the Seyda Neen water (1080p, OMWFX) took over 25 ms in
  the game instead of 0.4 %. `dumpsys SurfaceFlinger --latency` shows no difference on
  the display: 25-26 % of the pictures stay for two refreshes (29-34 % without the
  PRs), 0.1 % longer. `OPENMW_ANDROID_PREFETCH=0` makes the times even, but costs 10 %
  fps in rain and 5 % in Vivec at 50 % render scale (one or two runs), so it stays on.

0.52.0-2 against 0.52.0-1 (27.12.2026, same setup as below, average of two runs):

| View (fps) | -1 1080p | -2 1080p | -1 50 % | -2 50 % |
|---|---|---|---|---|
| Seyda Neen water | 35.8 | 44.8 | 46.0 | 49.2 |
| Balmora day | 43.7 | 55.4 | 53.1 | 57.9 |
| Seyda Neen sunset | 36.5 | 46.0 | 49.2 | 51.0 |
| Vivec | 41.6 | 45.1 | 44.5 | 46.1 |
| Underwater | 35.0 | 44.0 | 52.8 | 58.3 |
| Balmora night | 45.7 | 50.4 | 49.5 | 53.0 |
| Seyda Neen rain | 25.6 | 35.7 | 37.0 | 39.3 |
| Balmora temple | 60 | 60 | 60 | 60 |

- Graphics memory of the process (`/sys/class/kgsl/kgsl/proc/<pid>/kernel`,
  readable without root) 643-813 -> 544-592 MB at 1080p, 518-691 -> 415-552 MB
  at 50 % (DXT textures stay compressed).
- Starts until the save runs: 41 of 41 worked, 12.3 s as before. The shader cache
  does not shorten the start with a save measurably here.
- `cellbench` (960x540): 59.8 fps and 15 hitches over 50 ms as in -1, longest
  191 -> 114 ms (one run each).
- Slowest 5 % of the frames under water at 1080p: 36 ms instead of 30-33 ms in both
  runs, although the average is better. The GPU is no longer fully busy there
  (86 instead of 98 %), so short CPU peaks may show; not examined.
- Menu tests with real input: `sendevent` on the controller and touch panel event
  devices works from the adb shell. The first stick value after a start is
  taken as the rest position, so send a small one first.

0.52.0-1 against 0.51.0-24 (24.12.2026, same save, mods and settings, shadows
"high", OMWFX on, 60 fps cap; `tools/stutter-bench/`):

| View (fps) | 0.51 1080p | 0.52 1080p | 0.51 50 % | 0.52 50 % |
|---|---|---|---|---|
| Seyda Neen water | 23.3 | 36.4 | 27.3 | 47.1 |
| Balmora day | 34.4 | 45.4 | 42.5 | 54.2 |
| Seyda Neen sunset | 27.5 | 36.6 | 34.6 | 50.6 |
| Vivec | 30.0 | 42.9 | 34.2 | 46.2 |
| Underwater | 26.5 | 34.5 | 32.6 | 53.1 |
| Balmora night | 33.5 | 45.4 | 41.0 | 50.2 |
| Seyda Neen rain | 16.7 | 25.9 | 19.8 | 37.4 |
| Balmora temple | 60 | 60 | 60 | 60 |

- Likely reason (not profiled): 0.52 no longer renders the world a second time
  for the water refraction.
- `cellbench` (960x540): 55.7 -> 59.8 fps, the same number of hitches (15 over
  50 ms, 3 over 100 ms), longest 347 -> 191 ms.
- `bench` (960x540): route 40 -> 55 fps, weather 31 -> 48 fps, hitches over 50 ms
  on the route 29 -> 13 (both passes). Two magic effects attached to the player
  cost one frame of 90-140 ms in 0.52 (0.51: at most 54 ms); not examined.

Measured with 0.51.0-22/-23:

- The game is GPU-bound even at 854×480 (shadows + water reflections), so CPU
  savings rarely change fps. Measure on device before optimising.
- Test without touching the owner's install: debug build with
  `-PopenmwTestIdSuffix=.perftest` installs side by side (release key is the
  owner's; uninstalling `com.ast.openmw` would delete saves).
- Shadow map 8192 cost ~25 % fps; "Very High" is capped at 4096 (cubic PCF kept).
- Render scale (`pref_render_scale`, `DisplayPacing.kt`): 100/85/75/67/50/40/33 %
  (40 and 33 since 0.51.0-23). The automatic UI scaling is multiplied by the
  same factor; OpenMW clamps `[GUI] scaling factor` at 0.5.
- The bundled gl4es fork has no GLES3 backend (`LIBGL_ES` only 1/2).
- The Bullet sun ray is ~25× cheaper but ignores foliage → kept opt-in only.
- Shader stutter (measured 0.51.0-22): ~90 % of every shader freeze was gl4es'
  own GLSL preprocessor appending each token with `strcat` (quadratic, run twice
  per shader); the Adreno compile itself took 10–15 ms. Fixed in 0.51.0-23
  (`apply-linear-preproc.py`, output byte-identical). Android's EGL shader
  blob cache (`/data/user_de/0/<pkg>/code_cache/com.android.opengl.shaders_cache`)
  stops growing after ~0.74 MB and gives no measurable benefit. Hitches that
  repeat on a second visit leave the GL thread idle (cell loading), not shaders.
- Cell-border hitches (measured 0.51.0-23): with groundcover on, OpenMW uses
  QuadTreeWorld with object paging even when distant terrain is off. Any
  scene-graph ray (castRay) builds terrain chunks for its own view if none
  fits the new active grid, so per-frame rays must use the camera as eye point
  (Patch 51). After the fix every border costs one 56-100 ms frame:
  changeCellGrid (actors, physics, navmesh) ~25-45 ms, building the new
  active-grid chunks ~15-25 ms, Lua `onObjectActive` of mods 10-35 ms.
- Per-frame engine timings: add `OPENMW_OSG_STATS_FILE=<path>
  OPENMW_OSG_STATS_LIST=times;resource` to the launcher's environment line
  (without the list the file has no timings); `world_time_taken` contains
  cell loading.
- Stutter benchmark (`tools/stutter-bench/`): a Lua player/global script pair in the test app (noclip
  flight Seyda Neen → Vivec, rain/ash/snow, all magic-effect VFX, everything
  twice, per-phase `BENCH` lines in openmw.log, loaded via a user openmw.cfg
  `data=`/`content=bench.omwscripts`); `simpleperf record --app` works on the
  debuggable test build. `tools/stutter-bench/cellbench/` runs at ground level
  and running speed across 12 cell borders (West Gash → Ald'ruhn).

## Open topics

- **Issue #22 – Korean in-game:** built into 0.51.0-24 from munument1's PRs
  #23-#27 (merged by hand with our fixes, see Patches 52-55 and the Launcher
  section). The PRs themselves are not merged on GitHub; the owner closes them
  and the issue. The translation addon stays outside the app.
- **32-bit (armeabi-v7a):** possible (build scripts still know `--arch arm`),
  about 2–5 days of work; postponed by the owner.
- **OUYA:** not pursued (OpenMW 0.51 needs NDK ≥ r26 / API 21, Tegra 3 too weak).
