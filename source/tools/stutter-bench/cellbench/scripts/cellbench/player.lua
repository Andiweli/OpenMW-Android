-- Cell-crossing benchmark (test app only). Runs close to the ground (noclip, god mode, AI off)
-- at a normal running speed through the West Gash and into Ald'ruhn, crossing 12 cell borders,
-- logs every frame over 50 ms with the current cell, then quits.
local core = require('openmw.core')
local self = require('openmw.self')
local util = require('openmw.util')
local types = require('openmw.types')
local dbg = require('openmw.debug')

local ROUTE = {
    util.vector2(-53248, 118784), -- cell (-7, 14)
    util.vector2(-53248, 61440),  -- cell (-7, 7): 7 borders south
    util.vector2(-12288, 61440),  -- cell (-2, 7): 5 borders east
}
local HOVER = 150
local TARGET_SPEED = 350 -- units per second, a normal run

local phases = {
    { name = 'settle', dur = 8 },
    { name = 'tp', teleport = true, dur = 20 },
    { name = 'walk', route = true, maxDur = 420 },
    { name = 'done', dur = 3 },
}

local idx, phaseStart, frames, wp = 0, 0, {}, 2
local started, quitting = false, false
local lastNow = nil
local moveFactor, speedT, speedPos, lastCell = 0.6, nil, nil, nil

local function clamp(v, a, b) return math.max(a, math.min(b, v)) end
local function wrap(a)
    while a > math.pi do a = a - 2 * math.pi end
    while a < -math.pi do a = a + 2 * math.pi end
    return a
end

local function summary(name, t)
    local n = #t
    if n == 0 then print('CBENCH ' .. name .. ' frames=0') return end
    local s, sum, o50, o100, o200, excess = {}, 0, 0, 0, 0, 0
    for i, d in ipairs(t) do
        s[i] = d; sum = sum + d
        if d > 0.05 then o50 = o50 + 1 end
        if d > 0.1 then o100 = o100 + 1 end
        if d > 0.2 then o200 = o200 + 1 end
        if d > 0.0334 then excess = excess + (d - 0.0334) end
    end
    table.sort(s)
    local function pct(p) return s[math.max(1, math.ceil(p * n))] * 1000 end
    print(string.format('CBENCH SUMMARY %s frames=%d secs=%.1f fps=%.1f p50=%.1f p95=%.1f p99=%.1f max=%.1f '
        .. '>50ms=%d >100ms=%d >200ms=%d stutter_ms=%.0f',
        name, n, sum, n / sum, pct(0.5), pct(0.95), pct(0.99), s[n] * 1000, o50, o100, o200, excess * 1000))
end

local function cellName()
    local c = self.cell
    if not c then return '?' end
    if c.isExterior then return string.format('%d,%d', c.gridX, c.gridY) end
    return c.name or '?'
end

local function enterPhase(i, now)
    if idx > 0 then summary(phases[idx].name, frames) end
    idx, phaseStart, frames = i, now, {}
    local p = phases[i]
    if not p then return end
    print(string.format('CBENCH PHASE %s start realtime=%.3f pos=%s', p.name, now, tostring(self.position)))
    if p.teleport then
        local a, b = ROUTE[1], ROUTE[2]
        core.sendGlobalEvent('CellBenchTeleport', { pos = util.vector3(a.x, a.y, 2500), yaw = math.atan2(b.x - a.x, b.y - a.y) })
        wp = 2
    elseif p.name == 'done' then
        print(string.format('CBENCH END realtime=%.3f', now))
    end
end

local function walk(dt, target, now)
    local pos = self.position
    local dx, dy = target.x - pos.x, target.y - pos.y
    local yaw = self.rotation:getYaw()
    self.controls.yawChange = clamp(wrap(math.atan2(dx, dy) - yaw), -1.5 * dt, 1.5 * dt)
    local ground = -100000
    for _, k in ipairs({ 0, 300, 700, 1200 }) do
        local h = core.land.getHeightAt(util.vector3(pos.x + math.sin(yaw) * k, pos.y + math.cos(yaw) * k, 0), self.cell)
        if h and h > ground then ground = h end
    end
    if ground < 0 then ground = 0 end -- water
    local wantPitch = clamp(-math.atan2(ground + HOVER - pos.z, 600), -0.8, 0.8)
    self.controls.pitchChange = clamp(wantPitch - self.rotation:getPitch(), -1.5 * dt, 1.5 * dt)
    -- keep the horizontal speed near TARGET_SPEED (analog movement scales the speed)
    if not speedT then speedT, speedPos = now, pos end
    if now - speedT >= 0.5 then
        local d = util.vector2(pos.x - speedPos.x, pos.y - speedPos.y):length()
        local v = d / (now - speedT)
        if v > 1 then moveFactor = clamp(moveFactor * (TARGET_SPEED / v) ^ 0.5, 0.15, 1) end
        speedT, speedPos = now, pos
    end
    self.controls.movement = moveFactor
    self.controls.run = true
    return math.sqrt(dx * dx + dy * dy)
end

local lastSpeedLog = 0
local function onFrame(dt)
    if quitting then return end
    local now = core.getRealTime()
    if not started then
        started = true
        if not dbg.isGodMode() then dbg.toggleGodMode() end
        if dbg.isAIEnabled() then dbg.toggleAI() end
        types.Actor.stats.attributes.speed(self).base = 200
        lastNow = now
        enterPhase(1, now)
        return
    end
    local p = phases[idx]
    if not p then return end
    local fd = now - (lastNow or now)
    lastNow = now
    frames[#frames + 1] = fd
    local t = now - phaseStart
    local c = cellName()
    if c ~= lastCell then
        print(string.format('CBENCH CELL %s t=%.2f realtime=%.3f', c, t, now))
        lastCell = c
    end
    if fd > 0.05 then
        print(string.format('CBENCH SPIKE %s t=%.2f realtime=%.3f frame=%.0fms cell=%s pos=(%.0f,%.0f,%.0f)', p.name, t,
            now, fd * 1000, c, self.position.x, self.position.y, self.position.z))
    end
    self.controls.movement = 0
    self.controls.yawChange = 0
    self.controls.pitchChange = 0
    local nextPhase = false
    if p.route then
        if dbg.isCollisionEnabled() and self.cell and self.cell.isExterior then dbg.toggleCollision() end
        local target = ROUTE[wp]
        if walk(dt, target, now) < 300 then
            wp = wp + 1
            print(string.format('CBENCH waypoint %d t=%.1f', wp - 1, t))
            if wp > #ROUTE then nextPhase = true end
        end
        if now - lastSpeedLog > 15 then
            lastSpeedLog = now
            print(string.format('CBENCH move factor=%.2f t=%.1f pos=(%.0f,%.0f,%.0f)', moveFactor, t,
                self.position.x, self.position.y, self.position.z))
        end
        if t > p.maxDur then print('CBENCH ' .. p.name .. ' timeout'); nextPhase = true end
    else
        if t >= p.dur then nextPhase = true end
    end
    if nextPhase then
        enterPhase(idx + 1, now)
        if idx > #phases then
            quitting = true
            core.sendGlobalEvent('CellBenchQuit', {})
        end
    end
end

return { engineHandlers = { onFrame = onFrame } }
