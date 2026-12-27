// Host test for the gamepad menu fixes (issue #31).
// Uses the real header from a patched OpenMW source tree.
#include "apps/openmw/mwinput/controllermenustate.hpp"

#include <cstdio>

using MWInput::ButtonRepeat;
using MWInput::CursorChoice;

static int failures = 0;
static int checks = 0;

static void check(bool condition, const char* what)
{
    ++checks;
    if (!condition)
    {
        ++failures;
        std::printf("FAIL: %s\n", what);
    }
}

// Number of repetitions while the button is held for the given time.
static int held(float seconds, float frame)
{
    ButtonRepeat repeat;
    repeat.start();
    int count = 0;
    const int frames = static_cast<int>(seconds / frame + 0.5f);
    for (int i = 0; i < frames; ++i)
        count += repeat.update(frame);
    return count;
}

int main()
{
    // A short press must stay a single step at every frame rate.
    for (float fps : { 15.f, 30.f, 60.f, 120.f })
        check(held(0.3f, 1.f / fps) == 0, "no repetition within 0.3 s");

    // Two seconds: 1.6 s after the delay, a repetition every 0.08 s plus up to one frame.
    check(held(2.f, 1.f / 120.f) >= 17 && held(2.f, 1.f / 120.f) <= 21, "pace at 120 fps");
    check(held(2.f, 1.f / 60.f) >= 17 && held(2.f, 1.f / 60.f) <= 21, "pace at 60 fps");
    check(held(2.f, 1.f / 30.f) >= 15 && held(2.f, 1.f / 30.f) <= 21, "pace at 30 fps");
    check(held(2.f, 1.f / 15.f) >= 11 && held(2.f, 1.f / 15.f) <= 21, "pace at 15 fps");

    ButtonRepeat repeat;
    check(!repeat.isActive() && !repeat.update(10.f), "nothing happens before start");
    repeat.start();
    check(repeat.update(5.f), "a long frame repeats once");
    check(!repeat.update(0.01f), "a long frame is not made up for");
    repeat.stop();
    check(!repeat.isActive() && !repeat.update(10.f), "stop ends it");
    repeat.start();
    check(!repeat.update(0.3f), "a new press waits for the full delay again");

    const int a = 0, b = 0;
    CursorChoice choice;
    check(choice.get(&a, true) && !choice.get(&a, false), "without a click the default is used");
    choice.set(false, &a);
    check(!choice.get(&a, true) && !choice.get(&a, true), "off is kept in the same window");
    check(choice.get(&b, true) && !choice.isSet(), "another window gets its default");
    check(choice.get(&a, true), "the old choice does not come back");
    choice.set(true, &a);
    check(choice.get(&a, false), "on is kept in a window without cursor");
    choice.clear();
    check(!choice.get(&a, false), "clear returns to the default");
    choice.set(false, nullptr);
    check(!choice.get(nullptr, true) && !choice.get(nullptr, true), "classic menus: one choice for all windows");

    std::printf("%d checks, %d failures\n", checks, failures);
    return failures != 0;
}
