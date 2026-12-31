#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: Lua handlers without work are not called in every frame.

- An onUpdate handler can return 'skipUpdates', n and is then left alone for the
  next n updates, or for good if n is negative.
- animationcontroller.lua uses this after its first and only step, music/actor.lua
  for 5 updates while its actor has no combat target, is not fleeing and has no
  weapon or spell ready. Combat music can start up to 5 updates later.
- smoothmovement.lua asks nothing about the player while the stick is centred.
- Input actions without a binding are not evaluated, their value cannot change.

A mod that replaces one of the scripts is called in every frame as before.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-idle-scripts.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_IDLE_SCRIPTS"
EDITS = {
    "components/lua/scriptscontainer.hpp": [
        ("""        // Handlers are called in the same order as scripts were added.
        void update(float dt) { callEngineHandlers(mUpdateHandlers, dt); }
""", """        // Handlers are called in the same order as scripts were added.
        // OPENMW_ANDROID_052_IDLE_SCRIPTS: a handler that returns 'skipUpdates', n is not called for the next n updates,
        // or never again if n is negative.
        void update(float dt);
"""),
        ("""            int mScriptId;
            sol::main_function mFn;
        };
""", """            int mScriptId;
            sol::main_function mFn;
            int mSkippedUpdates = 0; // still to skip, negative: all
        };
"""),
    ],
    "components/lua/scriptscontainer.cpp": [
        ("""        const ESM::LuaScript* mSavedData;
    };
}
""", """        const ESM::LuaScript* mSavedData;
    };

    // OPENMW_ANDROID_052_IDLE_SCRIPTS
    int getSkippedUpdates(const sol::protected_function_result& result)
    {
        if (result.return_count() != 2 || result.get_type(0) != sol::type::string
            || result.get_type(1) != sol::type::number || result.get<std::string_view>(0) != "skipUpdates")
            return 0;
        return result.get<int>(1);
    }
}
"""),
        ("""        list[pos].mScriptId = scriptId;
        list[pos].mFn = std::move(fn);
""", """        list[pos].mScriptId = scriptId;
        list[pos].mFn = std::move(fn);
        list[pos].mSkippedUpdates = 0;
"""),
        ("""    void ScriptsContainer::receiveEvent(std::string_view eventName, std::string_view eventData)
""", """    void ScriptsContainer::update(float dt)
    {
        ensureLoaded();
        for (Handler& handler : mUpdateHandlers.mList)
        {
            if (handler.mSkippedUpdates != 0)
            {
                if (handler.mSkippedUpdates > 0)
                    --handler.mSkippedUpdates;
                continue;
            }
            try
            {
                handler.mSkippedUpdates
                    = getSkippedUpdates(LuaUtil::call({ this, handler.mScriptId }, handler.mFn, dt));
            }
            catch (std::exception& e)
            {
                Log(Debug::Error) << mNamePrefix << "[" << scriptPath(handler.mScriptId) << "] "
                                  << mUpdateHandlers.mName << " failed. " << e.what();
            }
        }
    }

    void ScriptsContainer::receiveEvent(std::string_view eventName, std::string_view eventData)
"""),
    ],
    "components/lua/inputactions.cpp": [
        ("""            mBindingTree.traverse([this, &dependencyValues, dt](Id node) {
""", """            mBindingTree.traverse([this, &dependencyValues, dt](Id node) {
                if (mBindings[node].empty()) // OPENMW_ANDROID_052_IDLE_SCRIPTS
                    return;
"""),
    ],
    "files/data/scripts/omw/mechanics/animationcontroller.lua": [
        ("""        self:_enableLuaAnimations(true)
        initialized = true
    end
end
""", """        self:_enableLuaAnimations(true)
        initialized = true
    end
    return 'skipUpdates', -1 -- OPENMW_ANDROID_052_IDLE_SCRIPTS
end
"""),
    ],
    "files/data/scripts/omw/music/actor.lua": [
        ("""local function onUpdate(dt)
""", """-- OPENMW_ANDROID_052_IDLE_SCRIPTS
-- The random first rest spreads the actors of a cell over the frames.
local restUpdates = math.random(0, 5)

local function rest()
    local count = restUpdates
    restUpdates = 5
    return 'skipUpdates', count
end

local function onUpdate(dt)
"""),
        ("""            targets = {}
            emitTargetsChanged()
        end

        return
    end
""", """            targets = {}
            emitTargetsChanged()
        end

        return rest()
    end
"""),
        ("""    if isStanceNothing and next(targets) == nil and not AI.isFleeing() and dt > 0 then
        return
    end
""", """    if isStanceNothing and next(targets) == nil and not AI.isFleeing() and dt > 0 then
        return rest()
    end
"""),
    ],
    "files/data/scripts/omw/input/smoothmovement.lua": [
        ("""local function computeSmoothMovement()
    local controllerInput = util.vector2(
        input.getAxisValue(input.CONTROLLER_AXIS.MoveForwardBackward),
        input.getAxisValue(input.CONTROLLER_AXIS.MoveLeftRight)
    )
    return remapToWalkRun(self, controllerInput)
end
""", """local noMovement = util.vector2(0, 0)

local function computeSmoothMovement()
    local x = input.getAxisValue(input.CONTROLLER_AXIS.MoveForwardBackward)
    local y = input.getAxisValue(input.CONTROLLER_AXIS.MoveLeftRight)
    if x == 0 and y == 0 then -- OPENMW_ANDROID_052_IDLE_SCRIPTS
        return false, noMovement
    end
    return remapToWalkRun(self, util.vector2(x, y))
end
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
    raise SystemExit("Idle scripts: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Idle scripts: " + ("applied" if results else "already applied"))
