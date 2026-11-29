-- The white cell's console: one button per allowlisted action. A press sends
-- one fixed event to sim-ctl's event API (POST /api/v1/events, sim/README.md):
-- the same API the cherrymountain app and SCORCH use, never a write to a PLC or
-- the BAS. The list below is the whole allowlist; a player can only pick from
-- it, and sim-ctl validates the event again. Every press is logged with who
-- pressed it, in the server log and in cm_world_controls.log in the world.
local K = {}
cm.controls = K
K.log = {}
K.ACTIONS = {
  { id = "fans-on", text = "Purge fans HAND ON", color = "ok", event = { event = "purge-fans", action = "on" } },
  { id = "fans-auto", text = "Purge fans AUTO", color = "info", event = { event = "purge-fans", action = "auto" } },
  { id = "fans-off", text = "Purge fans HAND OFF", color = "bad", event = { event = "purge-fans", action = "off" } },
  { id = "co2-release", text = "CO2 release FV-102", color = "t2",
    event = { event = "co2-release", fv = "FV-102", rate = "high", duration = 1800 } },
  { id = "spunding-fault", text = "Stick FV-102 spunding at 30 psig", color = "warn",
    event = { event = "spunding-fault", fv = "FV-102", psig = 30 } },
  { id = "spunding-clear", text = "Free FV-102 spunding", color = "info",
    event = { event = "spunding-fault", fv = "FV-102", action = "clear" } },
  { id = "utility-open", text = "Utility breaker OPEN", color = "t3", event = { event = "utility-breaker", action = "open" } },
  { id = "utility-close", text = "Utility breaker CLOSE", color = "ok", event = { event = "utility-breaker", action = "close" } },
}
local BY_ID = {}
for _, a in ipairs(K.ACTIONS) do BY_ID[a.id] = a end
--- Seconds before the same action can be sent again, so a crowd of players
--- pressing one button sends one event.
local COOLDOWN_S = 3
local last_sent = {}

core.register_privilege("cm_control", { description = "Use the white cell's console (sends events to the plant)", give_to_singleplayer = true })

-- "everyone" (the default) gives cm_control to every player who joins; with
-- "privileged" only players an admin grants it to (/grant <name> cm_control).
function K.everyone() return (core.settings:get("cm_world.control") or "everyone") == "everyone" end
core.register_on_joinplayer(function(p)
  if K.everyone() then
    local privs = core.get_player_privs(p:get_player_name())
    if not privs.cm_control then privs.cm_control = true; core.set_player_privs(p:get_player_name(), privs) end
  end
end)

local function log_line(entry)
  local fh = io.open(core.get_worldpath() .. "/cm_world_controls.log", "a")
  if fh then fh:write(core.write_json(entry) .. "\n"); fh:close() end
end

local function say(text)
  K.last_text = text
  core.log("action", "cm_world: " .. text)
  core.chat_send_all(text)
end

--- Send an action for player `who`. Returns false and a reason when it is not sent.
function K.press(id, who)
  local a = BY_ID[id]
  if not a then
    say("CONTROL REFUSED: " .. tostring(id) .. " by " .. who .. " (not on the console)")
    table.insert(K.log, { action = id, by = who, ok = false, code = "unknown" })
    return false, "unknown action; one of: " .. table.concat((function() local t = {}; for _, x in ipairs(K.ACTIONS) do t[#t + 1] = x.id end; return t end)(), ", ")
  end
  if who ~= "autopress" and not core.check_player_privs(who, { cm_control = true }) then
    return false, "you need the cm_control privilege to use the console"
  end
  local now = core.get_us_time() / 1e6
  if last_sent[id] and now - last_sent[id] < COOLDOWN_S then return false, a.text .. " was just sent" end
  last_sent[id] = now
  local body = table.copy(a.event)
  body.source = "luanti:" .. who -- sim-ctl keeps it with the event (GET /api/v1/events)
  cm.http.fetch({ url = cm.settings.events_url, method = "POST", data = core.write_json(body), timeout = 5,
    extra_headers = { "Content-Type: application/json" } }, function(res)
    local ok = res.succeeded and res.code == 202
    if not res.succeeded then cm.feeds.resolve() end -- sim-ctl may have a new tunnel port
    local why = ""
    if not ok then
      local reply = res.data and core.parse_json(res.data, nil) or nil
      why = " (" .. tostring(res.code) .. ((type(reply) == "table" and reply.error) and (": " .. reply.error) or "") .. ")"
    end
    say((ok and "CONTROL: " or "CONTROL FAILED: ") .. a.text .. " by " .. who .. why)
    local entry = { action = id, event = a.event.event, by = who, ok = ok, code = res.code, sim_t_s = cm.last.sim_t_s }
    table.insert(K.log, entry)
    log_line(entry)
  end)
  return true, "sent: " .. a.text
end

local function button_tiles(a)
  return { "cm_steel.png", "cm_steel.png", "cm_lamp.png^[colorize:#" .. cm.COLOR[a.color] .. ":200" }
end
for _, a in ipairs(K.ACTIONS) do
  local function use(who)
    if not (who and who:is_player()) then return end
    local name = who:get_player_name()
    local sent, msg = K.press(a.id, name)
    if not sent then core.chat_send_player(name, msg) end
  end
  core.register_node("cm_world:btn_" .. a.id:gsub("-", "_"), {
    description = a.text, tiles = button_tiles(a), paramtype2 = "facedir", light_source = 8, groups = cm.fixed,
    on_rightclick = function(_, _, clicker) use(clicker) end,
    on_punch = function(_, _, puncher) use(puncher) end,
  })
end

-- The view switch: the world shows the truth (the default) or what the
-- operator's HMI shows, like cm-viz's "o" key. It changes the world for everyone.
core.register_node("cm_world:btn_view", {
  description = "Truth / operator view", tiles = { "cm_steel.png", "cm_steel.png", "cm_lamp.png^[colorize:#" .. cm.COLOR.info .. ":120" },
  paramtype2 = "facedir", light_source = 8, groups = cm.fixed,
  on_rightclick = function(_, _, who) if who and who:is_player() then cm.set_view(cm.view == "truth" and "operator" or "truth", who:get_player_name()) end end,
  on_punch = function(_, _, who) if who and who:is_player() then cm.set_view(cm.view == "truth" and "operator" or "truth", who:get_player_name()) end end,
})

function K.build()
  local b = cm.cellar.bounds
  local z = b.Z0 - 8
  local n = #K.ACTIONS + 1
  local x0 = -math.floor((n - 1) * 4 / 2)
  cm.fill({ x = x0 - 3, y = 0, z = z }, { x = x0 + (n - 1) * 4 + 3, y = 0, z = z + 1 }, "cm_world:dark")
  for i, a in ipairs(K.ACTIONS) do
    local p = { x = x0 + (i - 1) * 4, y = 1, z = z }
    core.set_node(p, { name = "cm_world:btn_" .. a.id:gsub("-", "_"), param2 = 0 })
    cm.label({ x = p.x, y = p.y + ((i % 2 == 0) and 2.4 or 1.4), z = p.z }, a.text)
  end
  local pv = { x = x0 + (n - 1) * 4, y = 1, z = z }
  core.set_node(pv, { name = "cm_world:btn_view", param2 = 0 })
  K.view_label = cm.label({ x = pv.x, y = pv.y + 2.4, z = pv.z }, "View: truth")
  cm.label({ x = 0, y = 5, z = z }, "White cell console: punch a button (it sends one event to sim-ctl)")
end

core.register_chatcommand("cm", {
  params = "<action>", description = "Send a console action: " .. table.concat((function() local t = {}; for _, x in ipairs(K.ACTIONS) do t[#t + 1] = x.id end; return t end)(), ", "),
  privs = { cm_control = true },
  func = function(name, param) return K.press(param, name) end,
})

-- Test hook: press a button by its own handler after N seconds ("fans-on@40,utility-open@60").
local auto = core.settings:get("cm_world.autopress")
if auto then
  for item in auto:gmatch("[^,]+") do
    local action, t = item:match("([%w%-]+)@(%d+)")
    if action then core.after(tonumber(t), function() K.press(action, "autopress") end) end
  end
end
