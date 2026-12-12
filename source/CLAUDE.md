# OpenMW-Android – notes for Claude

Android port of OpenMW 0.51.0 (Morrowind engine, upstream commit
`f4bec41444214a7903bebd178389ca22ca13f646`) with its own launcher. This folder
is the `source/` directory of https://github.com/Andiweli/OpenMW-Android; the
owner keeps it locally as `E:\Development\Android\OpenMW\OpenMW-Android`.

## Working with the owner

- The owner is not a programmer. Answer in **German**, plainly; explain what to
  do step by step (PowerShell commands, Android Studio).
- Commit messages, changelogs and anything posted on GitHub are in **English**.
  No model names in commits.
- After every change, give a short **English changelog** entry for the next
  release (GitHub release notes format, `## OpenMW-Android 0.51.0-NN` + bullets).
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
`5121` / `0.51.0-21`. Bump the version when a released version gets new
changes.

## Build gate (`verifyOpenMwPayload` in app/build.gradle)

A long list of string checks runs before every build. Typical failures:
- "permanent renderer patches and final release-log cleanup": the local
  `buildscripts/patches/openmw051-final/apply-android-runtime-baseline.py` is
  missing or differs from the repository version.
- Native library SHA-256 mismatch: since 0.51.0-22 the gate checks
  `buildscripts/openmw-051-0522-libopenmw.sha256`; run
  `tools\apply-openmw-051-patch50-performance.ps1` (WSL, ~20-30 min) to rebuild
  the engine and rewrite it.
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
Languages outside these (Korean, Japanese, Chinese, Greek, ...) cannot be shown
in-game yet; see issue #22 below.

## Native engine patches

Engine changes are idempotent Python patchers in
`buildscripts/patches/openmw051-final/` (exact anchor, a unique marker comment
`OPENMW_ANDROID_051_...`, `#ifdef ANDROID`). Each new patcher is added to the
`OPENMW_PATCH` chain in `buildscripts/CMakeLists.txt` **and** to
`tools/prepare-openmw-051-runtime.ps1` (variable, required list, chain,
verification list). A matching tool `tools/apply-openmw-051-patchNN-*.ps1`
rebuilds only the changed source file in WSL, strips the library, checks
markers and updates the SHA files (copy the newest one as a template).

Current Android patches beyond the baseline:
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

Settings the launcher passes to the engine: environment variables set in
`GameActivity` (`Os.setenv`), `settings.cfg` via `MainActivity`
(`configureDefaultsBin`, `updateSettingsSection`), and Lua settings storage via
`ui/activity/LuaSettingsController.kt` (e.g. Toggle sneak, which OpenMW 0.51
keeps in Lua, not in settings.cfg). Before adding a launcher setting, check
that OpenMW 0.51 still reads that key.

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

## Touch controls

`ui/controls/`: `Osc.kt` (on-screen buttons), `Osk.kt` (on-screen keyboard;
real key presses outside text fields, text inside), `CustomKeys.kt` (player-made
buttons bound to any key, optional "show in menus"), `LeftMove.kt` (left stick:
stick / free / fixed), `RightLook.kt` (right stick or swipe area). Layout editor:
`ui/activity/ConfigureControls.kt`. Handheld mode hides the touch overlay on
purpose – the owner wants it that way.

## Performance notes (measured 0.51.0-22, Retroid Pocket Flip 2 / Adreno 650)

- The game is GPU-bound even at 854×480 (shadows + water reflections), so CPU
  savings rarely change fps. Measure on device before optimising.
- Test without touching the owner's install: debug build with
  `-PopenmwTestIdSuffix=.perftest` installs side by side (release key is the
  owner's; uninstalling `com.ast.openmw` would delete saves).
- Shadow map 8192 cost ~25 % fps; "Very High" is capped at 4096 (cubic PCF kept).
- The bundled gl4es fork has no GLES3 backend (`LIBGL_ES` only 1/2).
- The Bullet sun ray is ~25× cheaper but ignores foliage → kept opt-in only.

## Open topics

- **Issue #22 – Korean in-game:** waiting for a PR from munument1 (Korean fork).
  Requested: opt-in UTF-8 decoding per content file (legacy encodings
  unchanged, regression tests), Korean dialogue topic matching, subtitles/books,
  a Hangul font with an open licence, Korean l10n for OpenMW's own menus
  (OMWEngine, Interface, Calendar, OMWCamera, OMWCombat, OMWControls, OMWMusic,
  OMWShaders). The translation addon itself stays outside the app. Our part: a
  launcher setting to mark plugins as UTF-8, review, native rebuild.
- **32-bit (armeabi-v7a):** possible (build scripts still know `--arch arm`),
  about 2–5 days of work; postponed by the owner.
- **OUYA:** not pursued (OpenMW 0.51 needs NDK ≥ r26 / API 21, Tegra 3 too weak).
