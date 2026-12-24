-- Fixed-view benchmark (test app only): shows the same views in every version, prints the
-- frame rate of each one and a VBENCH SHOT line while the host takes a screenshot, then quits.
local core = require('openmw.core')
local self = require('openmw.self')
local util = require('openmw.util')
local dbg = require('openmw.debug')
local camera = require('openmw.camera')
local types = require('openmw.types')
local I = require('openmw.interfaces')

local W = math.pi / 2
local v3 = util.vector3
local VIEWS = {
    { name = 'seyda_water', pos = v3(-11200, -73600, 260), yaw = 1.1, pitch = 0.14, hour = 12 },
    { name = 'balmora_day', pos = v3(-21800, -14600, 1000), yaw = math.pi, pitch = 0.18, hour = 10 },
    { name = 'seyda_sunset', pos = v3(-8000, -73800, 260), yaw = -W, pitch = -0.12, hour = 18.5 },
    { name = 'vivec', pos = v3(27000, -80500, 700), yaw = math.pi, pitch = 0.08, hour = 9 },
    { name = 'underwater', pos = v3(-8000, -73800, -190), yaw = -W, pitch = -0.35, hour = 12 },
    { name = 'balmora_night', pos = v3(-21800, -14600, 1000), yaw = math.pi, pitch = 0.18, hour = 22 },
    { name = 'seyda_rain', pos = v3(-11200, -73600, 260), yaw = 1.1, pitch = 0.14, hour = 12, weather = 'Rain' },
    { name = 'interior', cell = 'Balmora, ', yaw = 0, pitch = 0.05, hour = 12 },
}
local SETTLE, MEASURE, SHOT = 5, 5, 2.5

local idx, phaseStart, frames, lastNow, shot, travelled = 0, 0, {}, nil, false, false

local function wrap(a)
    while a > math.pi do a = a - 2 * math.pi end
    while a < -math.pi do a = a + 2 * math.pi end
    return a
end

local function summary(name, t)
    local s, sum, n = {}, 0, #t
    if n == 0 then return end
    for i, d in ipairs(t) do s[i] = d; sum = sum + d end
    table.sort(s)
    local function pct(p) return s[math.max(1, math.ceil(p * n))] * 1000 end
    print(string.format('VBENCH SUMMARY %s fps=%.1f p50=%.1f p95=%.1f max=%.1f', name, n / sum, pct(0.5), pct(0.95), s[n] * 1000))
end

local function go(i, now)
    idx, phaseStart, frames, shot = i, now, {}, false
    local v = VIEWS[i]
    if not v then
        print('VBENCH END')
        core.sendGlobalEvent('ViewBenchQuit', {})
        return
    end
    travelled = false
    core.sendGlobalEvent('ViewBenchTime', v)
end

local started = nil
local function onFrame(dt)
    local now = core.getRealTime()
    if not started then
        started = now
        print(string.format('VBENCH SAVE yaw=%.4f pitch=%.4f pos=%s', self.rotation:getYaw(), self.rotation:getPitch(), tostring(self.position)))
        if not dbg.isGodMode() then dbg.toggleGodMode() end
        if dbg.isAIEnabled() then dbg.toggleAI() end
        if I.UI and I.UI.setHudVisibility then I.UI.setHudVisibility(false) end
        -- No orbiting camera while the player stands still.
        types.Player.setControlSwitch(self, types.Player.CONTROL_SWITCH.VanityMode, false)
        return
    end
    if idx == 0 then
        if now - started > 4 then go(1, now) end
        return
    end
    local v = VIEWS[idx]
    if not v then return end
    local fd = now - (lastNow or now)
    lastNow = now
    if not travelled then
        if now - phaseStart > 0.5 then
            travelled, phaseStart = true, now
            camera.setMode(camera.MODE.FirstPerson)
            core.sendGlobalEvent('ViewBenchGo', v)
        end
        return
    end
    -- Loading a cell takes real time without frames: start the view again after it.
    if fd > 1 then phaseStart, frames = now, {} end
    local wantCollision = v.cell ~= nil
    if self.cell and dbg.isCollisionEnabled() ~= wantCollision then dbg.toggleCollision() end
    self.controls.movement = 0
    self.controls.sideMovement = 0
    self.controls.yawChange = wrap(v.yaw - self.rotation:getYaw())
    self.controls.pitchChange = v.pitch - self.rotation:getPitch()
    local t = now - phaseStart
    if t > SETTLE and t <= SETTLE + MEASURE then
        frames[#frames + 1] = fd
    elseif t > SETTLE + MEASURE and not shot then
        shot = true
        summary(v.name, frames)
        print('VBENCH SHOT ' .. v.name)
    elseif t > SETTLE + MEASURE + SHOT then
        go(idx + 1, now)
    end
end

return { engineHandlers = { onFrame = onFrame } }
