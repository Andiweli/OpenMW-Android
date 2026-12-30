// Gyro aiming (issue #38): the device's axes for every display rotation, and no sensor in the background.
// Compiles the engine's real sensormanager.cpp with OSG's real matrices; SDL's sensor functions are replaced below.
#include <apps/openmw/mwinput/sensormanager.hpp>
#include <components/settings/values.hpp>

#include <osg/Notify>

#include <cmath>
#include <iostream>
#include <string_view>

namespace
{
    SDL_DisplayOrientation orientation = SDL_ORIENTATION_LANDSCAPE;
    int openSensors = 0;
    int opened = 0;
    int checks = 0;
    int failures = 0;
    int sensorStorage = 0;

    SDL_Sensor* sensor()
    {
        return reinterpret_cast<SDL_Sensor*>(&sensorStorage);
    }

    void check(bool ok, std::string_view label)
    {
        ++checks;
        if (!ok)
        {
            ++failures;
            std::cerr << "FAIL: " << label << '\n';
        }
    }
}

// The only parts of OSG's log that its matrices use.
bool osg::isNotifyEnabled(osg::NotifySeverity)
{
    return false;
}
std::ostream& osg::notify(osg::NotifySeverity)
{
    return std::cerr;
}

extern "C"
{
    SDL_DisplayOrientation SDL_GetDisplayOrientation(int) { return orientation; }
    int SDL_NumSensors() { return 2; }
    SDL_SensorType SDL_SensorGetDeviceType(int i) { return i == 1 ? SDL_SENSOR_GYRO : SDL_SENSOR_ACCEL; }
    const char* SDL_SensorGetDeviceName(int) { return "gyro"; }
    const char* SDL_GetError() { return ""; }
    SDL_Sensor* SDL_SensorOpen(int) { ++openSensors; ++opened; return sensor(); }
    void SDL_SensorClose(SDL_Sensor*) { --openSensors; }
    SDL_Sensor* SDL_SensorFromInstanceID(SDL_SensorID) { return openSensors > 0 ? sensor() : nullptr; }
    SDL_SensorType SDL_SensorGetType(SDL_Sensor*) { return SDL_SENSOR_GYRO; }
}

int main()
{
    struct Case
    {
        SDL_DisplayOrientation mOrientation;
        std::string_view mName;
        // Android's rule for the axes of the picture, from the device's x and y at this display rotation.
        float mScreenX[2];
        float mScreenY[2];
    };
    // SDL reports Android's ROTATION_0 as portrait, also on devices whose natural orientation is landscape.
    const Case cases[] = {
        { SDL_ORIENTATION_PORTRAIT, "ROTATION_0", { 1, 0 }, { 0, 1 } },
        { SDL_ORIENTATION_LANDSCAPE, "ROTATION_90", { 0, -1 }, { 1, 0 } },
        { SDL_ORIENTATION_PORTRAIT_FLIPPED, "ROTATION_180", { -1, 0 }, { 0, -1 } },
        { SDL_ORIENTATION_LANDSCAPE_FLIPPED, "ROTATION_270", { 0, 1 }, { -1, 0 } },
    };

    Settings::input().mEnableGyroscope = true;
    MWInput::SensorManager manager;
    check(manager.isGyroAvailable() && openSensors == 1, "the gyroscope is opened");
    for (const Case& test : cases)
    {
        orientation = test.mOrientation;
        manager.displayOrientationChanged();
        SDL_SensorEvent event{};
        event.data[0] = 0.3f;
        event.data[1] = -0.7f;
        event.data[2] = 0.2f;
        manager.sensorUpdated(event);
        const auto values = manager.getGyroValues();
        const float screenX = test.mScreenX[0] * event.data[0] + test.mScreenX[1] * event.data[1];
        const float screenY = test.mScreenY[0] * event.data[0] + test.mScreenY[1] * event.data[1];
        // The default settings of the engine: horizontal axis -x, vertical axis y. Turning the device to the left is a
        // positive turn around the picture's y axis and must turn the player to the left (negative yaw); tilting it up
        // is a positive turn around the x axis and must look up (negative pitch).
        const float yaw = -values[0];
        const float pitch = values[1];
        check(std::abs(yaw + screenY) < 1e-5f, test.mName);
        check(std::abs(pitch + screenX) < 1e-5f, test.mName);
        check(std::abs(values[2] - event.data[2]) < 1e-5f, test.mName);
    }

    manager.applicationPaused(true);
    check(openSensors == 0 && !manager.isGyroAvailable(), "the sensor is off in the background");
    check(manager.getGyroValues()[0] == 0.f && manager.getGyroValues()[1] == 0.f, "no old movement");
    manager.applicationPaused(true);
    check(openSensors == 0, "pausing twice");
    manager.applicationPaused(false);
    check(openSensors == 1 && manager.isGyroAvailable(), "the sensor is on again");
    manager.applicationPaused(false);
    check(openSensors == 1, "resuming twice");

    Settings::input().mEnableGyroscope = false;
    manager.processChangedSettings({ { "Input", "enable gyroscope" } });
    check(openSensors == 0, "switched off");
    const int before = opened;
    manager.applicationPaused(true);
    manager.applicationPaused(false);
    check(opened == before, "a switched off gyroscope stays off after a pause");

    std::cout << checks << " checks, " << failures << " failures\n";
    return failures ? 1 : 0;
}
