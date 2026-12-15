-- Stutter benchmark (test app only): teleport, weather and VFX on request of the player script.
local core = require('openmw.core')
local world = require('openmw.world')
local util = require('openmw.util')

local function findWeather(name)
    for _, w in ipairs(core.weather.records) do
        if w.recordId:lower() == name:lower() or (w.name or ''):lower() == name:lower() then return w end
    end
    return nil
end

return {
    eventHandlers = {
        BenchTeleport = function(e)
            local player = world.players[1]
            player:teleport('', e.pos, { rotation = util.transform.rotateZ(e.yaw) })
        end,
        BenchWeather = function(e)
            local player = world.players[1]
            local region = player.cell and player.cell.region
            local w = findWeather(e.name)
            if region and w then
                core.weather.changeWeather(region, w)
                print(string.format('BENCH weather -> %s (region %s)', w.recordId, tostring(region)))
            else
                print(string.format('BENCH weather %s not applied (region %s)', e.name, tostring(region)))
            end
        end,
        BenchVfx = function(e)
            world.vfx.spawn(e.model, e.pos, { useAmbientLight = true })
        end,
        BenchQuit = function() core.quit() end,
    },
}
