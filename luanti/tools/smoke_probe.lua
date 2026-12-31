-- A world mod that only the smoke test loads (tools/smoke_test.py copies it to
-- the world's worldmods). It looks at the world from the inside and logs one
-- "SMOKE name=value" line for each check. No client joins in the test, so the
-- probe asks as "guest", a name with the privileges of a new player.
local function say(name, value) core.log("action", "SMOKE " .. name .. "=" .. tostring(value)) end
local GUEST = "smokeguest"

say("http_handle_hidden", cm.http == nil)

--- Whether a call was refused for want of the console's privilege.
local function refused(ok, why) return ok == false and tostring(why):find("cm_control", 1, true) and "refused" or "ALLOWED" end

core.after(2, function()
  local auth = core.get_auth_handler()
  auth.create_auth(GUEST, core.get_password_hash(GUEST, "x"))
  core.set_player_privs(GUEST, { interact = true, shout = true })
  say("guest_press", refused(cm.controls.press("utility-open", GUEST)))
  -- A guest who takes the name of the test hook is still a guest.
  say("press_by_a_player_named_autopress", refused(cm.controls.press("utility-open", "autopress")))
  say("guest_view", refused(cm.set_view("operator", GUEST)))
  say("guest_dig", core.is_protected({ x = 0, y = 1, z = 0 }, GUEST) and "refused" or "ALLOWED")
  local unlock = core.registered_chatcommands["cmunlock"].func
  local has = function() return core.check_player_privs(GUEST, { cm_control = true }) end
  unlock(GUEST, "not the word")
  say("unlock_with_a_wrong_word", has() and "ALLOWED" or "refused")
  core.after(6, function() -- a wrong word waits 5 s
    unlock(GUEST, "smoke-word")
    say("unlock_with_the_word", has() and "allowed" or "REFUSED")
  end)
  for _, a in ipairs(cm.controls.ACTIONS) do say("event", core.write_json(a.event)) end
end)

-- The scenes that change only with the plant, or not at all, are there.
core.after(20, function()
  local caps, dark = 0, 0
  for _, t in ipairs(cm.topology.data.towers) do
    local name = core.get_node({ x = t.x, y = t.y + t.h - 1, z = t.z }).name
    if name:find("^cm_world:") then caps = caps + 1 else dark = dark + 1 end
  end
  say("towers", "built:" .. caps .. " missing:" .. dark)
end)

-- The lines at the top right, once there is a frame to describe.
local function hud()
  if not (cm.last.seq and cm.last.seq > 0) then return core.after(1, hud) end
  local lines = table.concat(cm.hud_lines or {}, " ")
  say("hud", lines:find("Sim time", 1, true) and lines:find("ppm", 1, true) and "drawn" or ("EMPTY " .. lines))
end
core.after(1, hud)

-- The ring that shows the HMI's layer is in the walls, not in the room.
local function ring()
  local b, inside, lamps = cm.cellar.bounds, 0, 0
  for y = 0, b.YH do
    for x = b.X0, b.X1 do
      if core.get_node({ x = x, y = y, z = b.Z1 }).name == "cm_world:wall" then inside = inside + 1 end
      if core.get_node({ x = x, y = y, z = b.Z1 + 1 }).name == "cm_world:lamp_info" then lamps = lamps + 1 end
    end
  end
  say("ring", "in_wall:" .. lamps .. " left_in_room:" .. inside)
  core.after(5, ring)
end
core.after(10, ring)

-- With no HMI values in the frame, the switch to the operator view is refused. The
-- admin's name has every privilege. smoke_test.py takes the values away.
local function view()
  if cm.last.seq and cm.last.seq > 0 and not cm.has_hmi then
    local ok, why = cm.set_view("operator", "smokeadmin")
    say("operator_view_without_hmi_values", (ok == false and cm.view == "truth") and "refused" or ("SWITCHED " .. tostring(why)))
    return
  end
  core.after(1, view)
end
core.after(1, view)
