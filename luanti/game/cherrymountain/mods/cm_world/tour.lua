-- Joining, camera presets, a /cmcam command, and a timed tour for screenshots:
-- the tour writes the preset it is on to cm_world_tour.txt in the world
-- directory, so a script outside the game knows when to take each picture.
local PRESETS = {
  cellar = { 13, 13, -17, 36, 22 },
  fermenters = { 0, 9, -10, 20, 12 },
  controls = { 0, 9, -42, 0, 14 },
  power = { 84, 20, -30, 0, 34 },
  topology = { 0, 40, -190, 0, 20 },
}
cm.presets = PRESETS
local joins = 0
local function place(p, name, slot)
  local c = PRESETS[name]
  if not c then return false end
  if name == "topology" then
    local ctr = cm.topology.center
    c = { ctr.x + 62, ctr.y + 40, ctr.z + 58, 131, 25 }
  end
  -- Players arriving at one view stand side by side, not inside each other.
  local dx = slot and ({ 0, 1.5, -1.5, 3, -3 })[slot % 5 + 1] or 0
  p:set_pos({ x = c[1] + dx, y = c[2], z = c[3] })
  p:set_look_horizontal(math.rad(c[4])); p:set_look_vertical(math.rad(c[5]))
  -- A player starts to fall before the client hears that gravity is 0, and then
  -- keeps that speed and sinks to the floor.
  local v = p:get_velocity()
  if v and v.y ~= 0 then p:add_velocity({ x = 0, y = -v.y, z = 0 }) end
  return true
end
local NAMES = { "cellar", "fermenters", "controls", "power", "topology" }
core.register_chatcommand("cmcam", { params = "<" .. table.concat(NAMES, "|") .. ">", description = "Jump to a view of the plant",
  func = function(name, param)
    local p = core.get_player_by_name(name)
    if not (p and place(p, param)) then return false, "views: " .. table.concat(NAMES, ", ") end
    return true, param
  end })

local WELCOME = {
  "Welcome to the CherryMountain Brewery, live from the range's simulation.",
  "Press K to fly, J to go fast, H to go through walls.",
  "/cmcam jumps to a view: " .. table.concat(NAMES, ", ") .. ".",
  "Punch a button on the console (/cmcam controls) to act on the plant.",
}

core.register_on_joinplayer(function(p)
  core.set_timeofday(0.5)
  -- The views are in the air, so nobody falls. Without gravity a jump would never
  -- end, so there is none; with fly on, Space still goes up.
  p:set_physics_override({ gravity = 0, jump = 0 })
  local tour = core.settings:get("cm_world.tour")
  -- The crosshair aims at the console's buttons; the screenshot tour hides it.
  p:hud_set_flags({ hotbar = false, healthbar = false, breathbar = false, wielditem = false, crosshair = not tour, minimap = false })
  p:set_sky({ type = "plain", base_color = "#1b2026", clouds = false })
  p:set_sun({ visible = false, sunrise_visible = false }); p:set_moon({ visible = false }); p:set_stars({ visible = false })
  local start = core.settings:get("cm_world.camera_preset") or "cellar"
  local slot = joins
  joins = joins + 1
  core.after(1, function() if p:is_player() then place(p, start, slot) end end)
  if not tour then
    for _, line in ipairs(WELCOME) do core.chat_send_player(p:get_player_name(), line) end
    for _, line in ipairs(cm.access.welcome(p:get_player_name())) do core.chat_send_player(p:get_player_name(), line) end
  end
  if tour then
    -- "cellar@25,power@60": go to a preset at a time (s after joining).
    local last_t = 0
    for name, t in tour:gmatch("([%w]+)@(%d+)") do
      t = tonumber(t); last_t = math.max(last_t, t)
      core.after(t, function()
        if not p:is_player() then return end
        place(p, name)
        core.after(4, function() cm.write_world_file("cm_world_tour.txt", name .. "@" .. t .. " seq " .. tostring(cm.last.seq)) end)
      end)
    end
    core.after(last_t + 8, function() cm.write_world_file("cm_world_tour.txt", "done") end)
  end
end)
