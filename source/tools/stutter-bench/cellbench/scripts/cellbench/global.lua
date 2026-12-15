-- Cell-crossing benchmark (test app only): teleport and quit on request of the player script.
local core = require('openmw.core')
local world = require('openmw.world')
local util = require('openmw.util')

return {
    eventHandlers = {
        CellBenchTeleport = function(e)
            local player = world.players[1]
            player:teleport('', e.pos, { rotation = util.transform.rotateZ(e.yaw) })
        end,
        CellBenchQuit = function() core.quit() end,
    },
}
