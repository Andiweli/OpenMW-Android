-- Fixed-view benchmark (test app only): teleport, time of day and weather for the player script.
local core = require('openmw.core')
local world = require('openmw.world')
local util = require('openmw.util')
local types = require('openmw.types')

local function findWeather(name)
    for _, w in ipairs(core.weather.records) do
        if w.recordId:lower() == name:lower() or (w.name or ''):lower() == name:lower() then return w end
    end
end

local function setHour(hour)
    world.setGameTimeScale(0)
    local now = (world.getGameTime() / 3600) % 24
    local delta = (hour - now) % 24
    if delta > 0.01 then world.advanceTime(delta) end
end

-- Cell names are translated in localized game data, so pick the cell with the most lights.
local function brightestCell(prefix)
    local best, count = nil, -1
    for _, cell in ipairs(world.cells) do
        if not cell.isExterior and cell.name:sub(1, #prefix) == prefix and #cell:getAll(types.NPC) > 0 then
            local n = #cell:getAll(types.Light)
            if n > count then best, count = cell, n end
        end
    end
    return best, count
end

return {
    eventHandlers = {
        -- Sent some frames before ViewBenchGo: a time jump rolls new weather for all regions.
        ViewBenchTime = function(v)
            local ok, err = pcall(setHour, v.hour)
            if not ok then print('VBENCH hour failed: ' .. tostring(err)) end
        end,
        ViewBenchGo = function(v)
            local player = world.players[1]
            if v.cell then
                local cell, lights = brightestCell(v.cell)
                local npc = cell:getAll(types.NPC)[1]
                print(string.format('VBENCH interior %s lights=%d', cell.name, lights))
                player:teleport(cell.name, npc.position, { rotation = util.transform.rotateZ(v.yaw) })
                return
            end
            local w = findWeather(v.weather or 'Clear')
            local grid = world.getExteriorCell(math.floor(v.pos.x / 8192), math.floor(v.pos.y / 8192))
            -- The weather of another region applies at once when the player arrives there.
            if grid.region and w then core.weather.changeWeather(grid.region, w) end
            player:teleport('', v.pos, { rotation = util.transform.rotateZ(v.yaw) })
        end,
        ViewBenchQuit = function() core.quit() end,
    },
}
