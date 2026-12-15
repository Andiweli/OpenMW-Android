-- Stutter benchmark (test app only). Flies a fixed route twice (noclip, god mode, AI off),
-- changes weather, spawns every magic-effect VFX, logs frame-time spikes per phase, then quits.
local core = require('openmw.core')
local self = require('openmw.self')
local util = require('openmw.util')
local types = require('openmw.types')
local dbg = require('openmw.debug')
local anim = require('openmw.animation')

local ROUTE = {
    util.vector2(-10500, -71500),
    util.vector2(-2000, -72500),
    util.vector2(8000, -74000),
    util.vector2(17000, -77000),
    util.vector2(26000, -80000),
}
local HOVER = 350
local WEATHERS = { 'Rain', 'Ashstorm', 'Snow', 'Clear' }
local WEATHER_SECS = 20

local phases = {}
local function add(p) phases[#phases + 1] = p end
add({ name = 'settle', dur = 6 })
for pass = 1, 2 do
    add({ name = 'tp' .. pass, teleport = true, dur = 12 })
    add({ name = 'route' .. pass, route = true, maxDur = 180 })
    add({ name = 'weather' .. pass, weather = true, dur = #WEATHERS * WEATHER_SECS })
    add({ name = 'vfx' .. pass, vfx = true })
end
add({ name = 'done', dur = 3 })

local idx, phaseStart, frames, wp = 0, 0, {}, 2
local vfxModels, vfxNext, weatherNext = nil, 1, 1
local started, quitting = false, false
local lastNow = nil

local function clamp(v, a, b) return math.max(a, math.min(b, v)) end
local function wrap(a)
    while a > math.pi do a = a - 2 * math.pi end
    while a < -math.pi do a = a + 2 * math.pi end
    return a
end

local function collectVfx()
    local seen, list = {}, {}
    for _, eff in pairs(core.magic.effects.records) do
        for _, key in ipairs({ 'castStatic', 'boltStatic', 'hitStatic', 'areaStatic' }) do
            local id = eff[key]
            if id and id ~= '' then
                local rec = types.Static.records[id]
                if rec and rec.model and rec.model ~= '' and not seen[rec.model] then
                    seen[rec.model] = true
                    list[#list + 1] = { model = rec.model, particle = eff.particle }
                end
            end
        end
    end
    table.sort(list, function(a, b) return a.model < b.model end)
    return list
end

local function summary(name, t)
    local n = #t
    if n == 0 then print('BENCH ' .. name .. ' frames=0') return end
    local s = {}
    local sum, over50, over100, over200, excess = 0, 0, 0, 0, 0
    for i, d in ipairs(t) do
        s[i] = d; sum = sum + d
        if d > 0.05 then over50 = over50 + 1 end
        if d > 0.1 then over100 = over100 + 1 end
        if d > 0.2 then over200 = over200 + 1 end
        if d > 0.0334 then excess = excess + (d - 0.0334) end
    end
    table.sort(s)
    local function pct(p) return s[math.max(1, math.ceil(p * n))] * 1000 end
    print(string.format('BENCH SUMMARY %s frames=%d secs=%.1f fps=%.1f p50=%.1f p95=%.1f p99=%.1f max=%.1f '
        .. '>50ms=%d >100ms=%d >200ms=%d stutter_ms=%.0f',
        name, n, sum, n / sum, pct(0.5), pct(0.95), pct(0.99), s[n] * 1000, over50, over100, over200, excess * 1000))
end

local function enterPhase(i, now)
    if idx > 0 then summary(phases[idx].name, frames) end
    idx, phaseStart, frames = i, now, {}
    local p = phases[i]
    if not p then return end
    print(string.format('BENCH PHASE %s start realtime=%.3f pos=%s', p.name, now, tostring(self.position)))
    if p.teleport then
        local a, b = ROUTE[1], ROUTE[2]
        core.sendGlobalEvent('BenchTeleport', { pos = util.vector3(a.x, a.y, 1200), yaw = math.atan2(b.x - a.x, b.y - a.y) })
        core.sendGlobalEvent('BenchWeather', { name = 'Clear' })
        wp = 2
    elseif p.weather then
        weatherNext = 1
    elseif p.vfx then
        vfxModels = vfxModels or collectVfx()
        vfxNext = 1
        print('BENCH vfx models=' .. #vfxModels)
    elseif p.name == 'done' then
        print(string.format('BENCH END realtime=%.3f', now))
    end
end

local function fly(dt, target)
    local pos = self.position
    local dx, dy = target.x - pos.x, target.y - pos.y
    local yaw = self.rotation:getYaw()
    self.controls.yawChange = clamp(wrap(math.atan2(dx, dy) - yaw), -1.5 * dt, 1.5 * dt)
    local ground = 0
    for _, k in ipairs({ 0, 500, 1000, 1600, 2400 }) do
        local h = core.land.getHeightAt(util.vector3(pos.x + math.sin(yaw) * k, pos.y + math.cos(yaw) * k, 0), self.cell)
        if h and h > ground then ground = h end
    end
    local wantPitch = clamp(-math.atan2(ground + HOVER - pos.z, 1200), -0.7, 0.7)
    self.controls.pitchChange = clamp(wantPitch - self.rotation:getPitch(), -1.0 * dt, 1.0 * dt)
    self.controls.movement = 1
    self.controls.run = true
    return math.sqrt(dx * dx + dy * dy)
end

local function onFrame(dt)
    if quitting then return end
    local now = core.getRealTime()
    if not started then
        started = true
        if not dbg.isGodMode() then dbg.toggleGodMode() end
        if dbg.isAIEnabled() then dbg.toggleAI() end
        types.Actor.stats.attributes.speed(self).base = 350
        lastNow = now
        enterPhase(1, now)
        return
    end
    local p = phases[idx]
    if not p then return end
    -- real wall-clock delta (getRealFrameDuration is clamped to 200 ms)
    local fd = now - (lastNow or now)
    lastNow = now
    frames[#frames + 1] = fd
    local t = now - phaseStart
    if fd > 0.08 then
        print(string.format('BENCH SPIKE %s t=%.2f frame=%.0fms pos=(%.0f,%.0f,%.0f)', p.name, t, fd * 1000,
            self.position.x, self.position.y, self.position.z))
    end
    self.controls.movement = 0
    self.controls.yawChange = 0
    self.controls.pitchChange = 0
    local nextPhase = false
    if p.route then
        if dbg.isCollisionEnabled() and self.cell and self.cell.isExterior then dbg.toggleCollision() end
        local target = ROUTE[wp]
        if fly(dt, target) < 700 then
            wp = wp + 1
            print(string.format('BENCH %s waypoint %d t=%.1f', p.name, wp - 1, t))
            if wp > #ROUTE then nextPhase = true end
        end
        if t > p.maxDur then print('BENCH ' .. p.name .. ' timeout'); nextPhase = true end
    elseif p.weather then
        if weatherNext <= #WEATHERS and t >= (weatherNext - 1) * WEATHER_SECS then
            core.sendGlobalEvent('BenchWeather', { name = WEATHERS[weatherNext] })
            weatherNext = weatherNext + 1
        end
        self.controls.yawChange = 0.4 * dt
        if t >= p.dur then nextPhase = true end
    elseif p.vfx then
        if vfxNext <= #vfxModels and t >= (vfxNext - 1) / 3 then
            local v = vfxModels[vfxNext]
            local yaw = self.rotation:getYaw()
            local at = self.position + util.vector3(math.sin(yaw) * 350, math.cos(yaw) * 350, 60)
            core.sendGlobalEvent('BenchVfx', { model = v.model, pos = at })
            if vfxNext % 4 == 0 then
                pcall(anim.addVfx, self, v.model, { particleTextureOverride = v.particle or '' })
            end
            vfxNext = vfxNext + 1
        end
        if vfxNext > #vfxModels and t >= (#vfxModels / 3) + 4 then nextPhase = true end
    else
        if t >= p.dur then nextPhase = true end
    end
    if nextPhase then
        enterPhase(idx + 1, now)
        if idx > #phases then
            quitting = true
            core.sendGlobalEvent('BenchQuit', {})
        end
    end
end

return { engineHandlers = { onFrame = onFrame } }
