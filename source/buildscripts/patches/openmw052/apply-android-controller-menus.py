#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: gamepad in the menus (issue #31).

1. A held D-pad button repeats: after 0.4 s the same button event goes to the
   menus again every 0.08 s, at most once per frame. It works with and without
   "controller menus" because the whole event is repeated, not only the arrow
   key. Lua gets no additional ControllerPressed events. It stops when the
   button is released, another button is pressed, the menu or window changes,
   a finger or mouse button is down, a key binding is recorded, the controller
   is removed, or the menus no longer accept the button (text input).
2. The left stick click (gamepad cursor on/off) is remembered as the player's
   choice. The stock code replaced it with the default of the window at every
   button or stick event ("controller menus") and with "on" at every touch.
   With "controller menus" the choice is valid for the active window, without
   it for all menus, as before. The default is unchanged without a click.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-controller-menus.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_CONTROLLER_MENUS"
INPUT = "apps/openmw/mwinput/"

NEW_FILES = {
    INPUT + "controllermenustate.hpp": f"""#ifndef MWINPUT_CONTROLLERMENUSTATE_H
#define MWINPUT_CONTROLLERMENUSTATE_H

#include <optional>

namespace MWInput
{{
    // {MARKER}
    // Kept free of engine includes for tools/tests/controller_menu_test.cpp.

    /// Decides when a held button is due again.
    class ButtonRepeat
    {{
    public:
        static constexpr float sDelay = 0.4f; // seconds before the first repetition
        static constexpr float sInterval = 0.08f; // seconds between repetitions

        void start()
        {{
            mActive = true;
            mTimeLeft = sDelay;
        }}

        void stop() {{ mActive = false; }}

        bool isActive() const {{ return mActive; }}

        /// To be called once per frame. A long frame gives one repetition, not several.
        bool update(float duration)
        {{
            if (!mActive)
                return false;
            mTimeLeft -= duration;
            if (mTimeLeft > 0.f)
                return false;
            mTimeLeft = sInterval;
            return true;
        }}

    private:
        bool mActive = false;
        float mTimeLeft = 0.f;
    }};

    /// Remembers whether the player switched the gamepad cursor on or off.
    class CursorChoice
    {{
    public:
        void set(bool enabled, const void* window)
        {{
            mEnabled = enabled;
            mWindow = window;
        }}

        void clear() {{ mEnabled.reset(); }}

        bool isSet() const {{ return mEnabled.has_value(); }}

        /// The player's choice for this window, or defaultValue. A choice made in another window is dropped.
        bool get(const void* window, bool defaultValue)
        {{
            if (mEnabled && mWindow != window)
                mEnabled.reset();
            return mEnabled.value_or(defaultValue);
        }}

    private:
        std::optional<bool> mEnabled;
        const void* mWindow = nullptr; // only compared, never used
    }};
}}

#endif
""",
}

EDITS = {
    "apps/openmw/mwbase/inputmanager.hpp": [
        ("        virtual void setGamepadGuiCursorEnabled(bool enabled) = 0;\n",
         f"""        // {MARKER}: keepChoice does not forget the player's left stick click.
        virtual void setGamepadGuiCursorEnabled(bool enabled, bool keepChoice = false) = 0;
"""),
    ],
    INPUT + "inputmanagerimp.hpp": [
        ("        void setGamepadGuiCursorEnabled(bool enabled) override;\n",
         "        void setGamepadGuiCursorEnabled(bool enabled, bool keepChoice = false) override;\n"),
    ],
    INPUT + "inputmanagerimp.cpp": [
        ("""    void InputManager::setGamepadGuiCursorEnabled(bool enabled)
    {
        mControllerManager->setGamepadGuiCursorEnabled(enabled);
""", """    void InputManager::setGamepadGuiCursorEnabled(bool enabled, bool keepChoice)
    {
        mControllerManager->setGamepadGuiCursorEnabled(enabled, keepChoice);
"""),
    ],
    INPUT + "mousemanager.cpp": [
        ("            input->setGamepadGuiCursorEnabled(true);\n",
         f"""            // {MARKER}: the next gamepad event brings back the player's choice.
            input->setGamepadGuiCursorEnabled(true, true);
"""),
    ],
    INPUT + "controllermanager.hpp": [
        ("""#include <components/settings/settings.hpp>

namespace MWInput
{
""", """#include <components/settings/settings.hpp>

#include "../mwgui/mode.hpp"

#include "controllermenustate.hpp"

namespace MWGui
{
    class WindowBase;
}

namespace MWInput
{
"""),
        ("""        void setGamepadGuiCursorEnabled(bool enabled) { mGamepadGuiCursorEnabled = enabled; }
""", """        void setGamepadGuiCursorEnabled(bool enabled, bool keepChoice)
        {
            mGamepadGuiCursorEnabled = enabled;
            if (!keepChoice)
                mCursorChoice.clear();
        }
"""),
        ("""        bool gamepadToGuiControl(const SDL_ControllerAxisEvent& arg);

""", f"""        bool gamepadToGuiControl(const SDL_ControllerAxisEvent& arg);

        // {MARKER}
        void toggleGamepadGuiCursor(const MWGui::WindowBase* window);
        void updateButtonRepeat(float dt);

"""),
        ("""        bool mRightTriggerGuiPressed;
    };
""", f"""        bool mRightTriggerGuiPressed;

        // {MARKER}
        CursorChoice mCursorChoice;
        ButtonRepeat mButtonRepeat;
        SDL_ControllerButtonEvent mRepeatedButton{{}};
        const MWGui::WindowBase* mRepeatWindow = nullptr; // only compared, never used
        MWGui::GuiMode mRepeatMode = MWGui::GM_None;
    }};
"""),
    ],
    INPUT + "controllermanager.cpp": [
        ("""    void ControllerManager::update(float dt)
    {
""", """    void ControllerManager::update(float dt)
    {
        updateButtonRepeat(dt);

"""),
        ("""    void ControllerManager::buttonPressed(int deviceID, const SDL_ControllerButtonEvent& arg)
    {
""", f"""    // {MARKER}
    void ControllerManager::updateButtonRepeat(float dt)
    {{
        if (!mButtonRepeat.isActive())
            return;

        MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();
        // SDL also reports a finger on the screen as the left mouse button.
        const bool pointerPressed = SDL_GetMouseState(nullptr, nullptr) & SDL_BUTTON_LMASK;
        if (!Settings::input().mEnableController || mBindingsManager->isDetectingBindingState() || pointerPressed
            || !winMgr->isGuiMode() || winMgr->getMode() != mRepeatMode
            || winMgr->getActiveControllerWindow() != mRepeatWindow)
        {{
            mButtonRepeat.stop();
            return;
        }}

        // Not consumed: the menus no longer use this button, e.g. because a text field has the focus now.
        if (mButtonRepeat.update(dt) && !gamepadToGuiControl(mRepeatedButton))
            mButtonRepeat.stop();
    }}

    void ControllerManager::toggleGamepadGuiCursor(const MWGui::WindowBase* window)
    {{
        MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();
        // An enabled cursor can be hidden, e.g. after D-pad navigation. The click shows it then.
        mGamepadGuiCursorEnabled = !(mGamepadGuiCursorEnabled && winMgr->getCursorVisible());
        mCursorChoice.set(mGamepadGuiCursorEnabled, window);
        if (mGamepadGuiCursorEnabled)
        {{
            winMgr->setControllerTooltipVisible(false);
            winMgr->setCursorVisible(true);
        }}
        winMgr->setCursorActive(mGamepadGuiCursorEnabled);
    }}

    void ControllerManager::buttonPressed(int deviceID, const SDL_ControllerButtonEvent& arg)
    {{
        mButtonRepeat.stop();

"""),
        ("""            if (gamepadToGuiControl(arg))
                return;

            if (mGamepadGuiCursorEnabled)
""", """            MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();
            const MWGui::GuiMode mode = winMgr->getMode();
            const MWGui::WindowBase* window = winMgr->getActiveControllerWindow();
            if (gamepadToGuiControl(arg))
            {
                if (arg.button == SDL_CONTROLLER_BUTTON_DPAD_UP || arg.button == SDL_CONTROLLER_BUTTON_DPAD_DOWN
                    || arg.button == SDL_CONTROLLER_BUTTON_DPAD_LEFT || arg.button == SDL_CONTROLLER_BUTTON_DPAD_RIGHT)
                {
                    mRepeatedButton = arg;
                    mRepeatMode = mode;
                    mRepeatWindow = window;
                    mButtonRepeat.start();
                }
                return;
            }

            if (mGamepadGuiCursorEnabled)
"""),
        ("""    void ControllerManager::buttonReleased(int deviceID, const SDL_ControllerButtonEvent& arg)
    {
""", """    void ControllerManager::buttonReleased(int deviceID, const SDL_ControllerButtonEvent& arg)
    {
        if (arg.button == mRepeatedButton.button)
            mButtonRepeat.stop();

"""),
        ("""    void ControllerManager::controllerRemoved(const SDL_ControllerDeviceEvent& arg)
    {
""", """    void ControllerManager::controllerRemoved(const SDL_ControllerDeviceEvent& arg)
    {
        mButtonRepeat.stop();
"""),
        ("""        MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();

        if (Settings::gui().mControllerMenus)
        {
            // Update cursor state.
            bool treatAsMouse = winMgr->getCursorVisible();
            winMgr->setCursorActive(false);

            MWGui::WindowBase* topWin = winMgr->getActiveControllerWindow();
            if (topWin && topWin->isVisible())
""", f"""        MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();
        const MWGui::WindowBase* choiceWindow = nullptr; // {MARKER}

        if (Settings::gui().mControllerMenus)
        {{
            // Update cursor state.
            bool treatAsMouse = winMgr->getCursorVisible();
            winMgr->setCursorActive(false);

            MWGui::WindowBase* topWin = winMgr->getActiveControllerWindow();
            choiceWindow = topWin;
            if (topWin && topWin->isVisible())
"""),
        ("""                mGamepadGuiCursorEnabled = topWin->isGamepadCursorAllowed();

                // Fall through to mouse click
""", """                mGamepadGuiCursorEnabled = mCursorChoice.get(topWin, topWin->isGamepadCursorAllowed());
                if (mCursorChoice.isSet())
                    winMgr->setCursorActive(mGamepadGuiCursorEnabled);

                // The windows do not use this button themselves but report it as handled.
                if (arg.button == SDL_CONTROLLER_BUTTON_LEFTSTICK)
                {
                    toggleGamepadGuiCursor(topWin);
                    return true;
                }

                // Fall through to mouse click
"""),
        ("""        // Presumption of GUI mode will be removed in the future.
        // MyGUI KeyCodes *may* change.
""", """        mGamepadGuiCursorEnabled = mCursorChoice.get(choiceWindow, mGamepadGuiCursorEnabled);

        // Presumption of GUI mode will be removed in the future.
        // MyGUI KeyCodes *may* change.
"""),
        ("""                mGamepadGuiCursorEnabled = !mGamepadGuiCursorEnabled;
                winMgr->setCursorActive(mGamepadGuiCursorEnabled);
                return true;
""", """                toggleGamepadGuiCursor(choiceWindow);
                return true;
"""),
        ("""        MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();

        if (Settings::gui().mControllerMenus)
        {
            // Left and right triggers toggle through open GUI windows.
""", """        MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();
        const MWGui::WindowBase* choiceWindow = nullptr;

        if (Settings::gui().mControllerMenus)
        {
            // Left and right triggers toggle through open GUI windows.
"""),
        ("""            MWGui::WindowBase* topWin = winMgr->getActiveControllerWindow();
            if (topWin && topWin->isVisible())
            {
                // Update cursor state
                mGamepadGuiCursorEnabled = topWin->isGamepadCursorAllowed();
""", """            MWGui::WindowBase* topWin = winMgr->getActiveControllerWindow();
            choiceWindow = topWin;
            if (topWin && topWin->isVisible())
            {
                // Update cursor state
                mGamepadGuiCursorEnabled = mCursorChoice.get(topWin, topWin->isGamepadCursorAllowed());
"""),
        ("""        switch (arg.axis)
        {
            case SDL_CONTROLLER_AXIS_TRIGGERRIGHT:
                handleTriggerPress(arg.value, mRightTriggerGuiPressed,
""", """        mGamepadGuiCursorEnabled = mCursorChoice.get(choiceWindow, mGamepadGuiCursorEnabled);

        switch (arg.axis)
        {
            case SDL_CONTROLLER_AXIS_TRIGGERRIGHT:
                handleTriggerPress(arg.value, mRightTriggerGuiPressed,
"""),
    ],
}

root = Path(sys.argv[1])
if MARKER in (root / INPUT / "controllermanager.cpp").read_text(encoding="utf-8"):
    print("The gamepad menu fixes are already applied.")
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
for name, text in NEW_FILES.items():
    results[root / name] = text

for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Applied the gamepad menu fixes.")
