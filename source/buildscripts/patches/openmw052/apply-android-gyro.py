#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: gyro aiming on phones and handhelds (issue #38).

The engine can already turn the camera with the device's gyroscope. Two things
were wrong for Android:

- The axes are corrected for the display rotation with "matrix * vector", which
  turns the other way round in OSG. That goes unnoticed on phones (90 and 270
  degrees), but both directions were inverted on devices whose natural
  orientation is landscape (0 and 180 degrees), such as many handhelds and
  tablets.
- The sensor kept running while the app was in the background.

The launcher writes the engine's own [Input] settings; nothing changes while
"enable gyroscope" is off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-gyro.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_GYRO"
SENSOR = "apps/openmw/mwinput/sensormanager"

EDITS = {
    SENSOR + ".cpp": [
        ("                mGyroValues = mRotation * gyro;\n",
         f"""                // {MARKER}: OSG rotates row vectors, "mRotation * gyro" would turn the axes backwards.
                mGyroValues = gyro * mRotation;
"""),
        ("""    void SensorManager::displayOrientationChanged()
""", f"""    // {MARKER}: no sensor in the background, and no old movement when the game comes back.
    void SensorManager::applicationPaused(bool paused)
    {{
        if (paused)
        {{
            if (mGyroscope != nullptr)
            {{
                SDL_SensorClose(mGyroscope);
                mGyroscope = nullptr;
            }}
        }}
        else
            init();
        mGyroValues = osg::Vec3f();
        mGyroUpdateTimer = 0.f;
    }}

    void SensorManager::displayOrientationChanged()
"""),
    ],
    SENSOR + ".hpp": [
        ("        void displayOrientationChanged() override;\n",
         f"""        void displayOrientationChanged() override;
        void applicationPaused(bool paused) override; // {MARKER}
"""),
    ],
    "components/sdlutil/events.hpp": [
        ("        virtual void displayOrientationChanged() = 0;\n",
         f"""        virtual void displayOrientationChanged() = 0;
        virtual void applicationPaused(bool paused) = 0; // {MARKER}
"""),
    ],
    "components/sdlutil/sdlinputwrapper.cpp": [
        ("""                case SDL_APP_WILLENTERBACKGROUND:
                case SDL_APP_WILLENTERFOREGROUND:
                case SDL_APP_DIDENTERBACKGROUND:
                case SDL_APP_DIDENTERFOREGROUND:
                    // We do not need background/foreground switch event for mobile devices so far
                    break;
""", f"""                case SDL_APP_WILLENTERBACKGROUND:
                case SDL_APP_WILLENTERFOREGROUND:
                    break;

                case SDL_APP_DIDENTERBACKGROUND:
                case SDL_APP_DIDENTERFOREGROUND:
                    // {MARKER}: SDL waits for this event to be handled before it blocks the paused app.
                    if (mSensorListener)
                        mSensorListener->applicationPaused(evt.type == SDL_APP_DIDENTERBACKGROUND);
                    break;
"""),
    ],
}

root = Path(sys.argv[1])
if MARKER in (root / (SENSOR + ".cpp")).read_text(encoding="utf-8"):
    print("The gyro changes are already applied.")
    raise SystemExit

results = {}
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Applied the gyro changes.")
