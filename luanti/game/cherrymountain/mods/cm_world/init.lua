-- cm_world: the CherryMountain plant in Luanti, live from cm-viz's /frame.json
-- (luanti/README.md). Modules:
--   feeds.lua     where cm-viz and the event API are (phenix's tunnels)
--   access.lua    the admin's password, who may use the console
--   common.lua    nodes, colors, helpers, the scale
--   cellar.lua    the cellar and fermenters scenes
--   power.lua     the plant power scene
--   controls.lua  the white cell's console (allowlisted events to sim-ctl)
--   topology.lua  the phenix topology as a city (topology.json from tools/topo_gen.py)
--   tour.lua      joining, camera presets, the screenshot tour
cm = {}
local MP = core.get_modpath("cm_world")
cm.http = core.request_http_api()
assert(cm.http, "cm_world: add cm_world to secure.http_mods")
cm.settings = {
  frame_url = core.settings:get("cm_world.frame_url") or "http://127.0.0.1:8090/frame.json",
  events_url = core.settings:get("cm_world.events_url") or "http://127.0.0.1:8080/api/v1/events",
  poll_s = tonumber(core.settings:get("cm_world.poll_s") or "0.5"),
  write_status = core.settings:get_bool("cm_world.write_status", false),
}
--- "truth" (what cm-viz shows by default) or "operator" (what the HMI shows).
cm.view = core.settings:get("cm_world.view") == "operator" and "operator" or "truth"
dofile(MP .. "/feeds.lua")
dofile(MP .. "/access.lua")
dofile(MP .. "/common.lua")
dofile(MP .. "/cellar.lua")
dofile(MP .. "/power.lua")
dofile(MP .. "/controls.lua")
dofile(MP .. "/topology.lua")
dofile(MP .. "/tour.lua")

-- Nobody builds or digs here: the world is the plant's picture, rebuilt from
-- the frame. A player with the server privilege (the admin) still can.
local is_protected = core.is_protected
function core.is_protected(pos, name)
  if name ~= "" and core.check_player_privs(name, { server = true }) then return is_protected(pos, name) end
  return true
end

-- Generate the map around every scene once, then build the static parts.
local REGIONS = { cm.cellar.region, cm.power.region, cm.topology.region }
local pending = #REGIONS
cm.ready = false
core.after(0, function()
  cm.feeds.resolve(true)
  for _, r in ipairs(REGIONS) do
    core.emerge_area(r[1], r[2], function(_, _, remaining)
      if remaining == 0 then
        pending = pending - 1
        if pending == 0 then
          local t0 = core.get_us_time()
          cm.cellar.build(); cm.power.build(); cm.controls.build(); cm.topology.build()
          cm.ready = true
          core.log("action", string.format("cm_world: static scenes built in %.0f ms", (core.get_us_time() - t0) / 1000))
        end
      end
    end)
  end
end)

cm.last = { seq = -1 }
local force = false
function cm.set_view(view, who)
  if not core.check_player_privs(who, { cm_control = true }) then
    return false, "you need the cm_control privilege to switch the view for everyone"
  end
  if view ~= "truth" and view ~= "operator" then return false, "the view is truth or operator" end
  cm.view, force = view, true
  if cm.controls.view_label then cm.relabel(cm.controls.view_label, "View: " .. view) end
  core.chat_send_all("View: " .. (view == "operator" and "what the operator's HMI shows" or "the truth") .. " (" .. who .. ")")
  return true, "view " .. view
end
core.register_chatcommand("cmview", { params = "<truth|operator>", description = "Show the truth or what the operator's HMI shows",
  privs = { cm_control = true },
  func = function(name, param) return cm.set_view(param ~= "" and param or (cm.view == "truth" and "operator" or "truth"), name) end })

-- Poll the frame; apply only a new one. A failed fetch or a stale frame greys the HUD.
local busy, acc, last_ok = false, 0, 0
core.register_globalstep(function(dtime)
  acc = acc + dtime
  if not cm.ready or busy or acc < cm.settings.poll_s then return end
  acc, busy = 0, true
  cm.hud_set()
  cm.http.fetch({ url = cm.settings.frame_url, timeout = 3 }, function(res)
    busy = false
    local now = core.get_us_time() / 1e6
    if not res.succeeded or res.code ~= 200 then
      if now - last_ok > 5 then
        cm.feeds.resolve()
        cm.hud_set({ "Waiting for cm-viz at " .. cm.settings.frame_url .. " (" .. tostring(res.code) .. ")", "Feed: " .. cm.feeds.state }, true)
      end
      return
    end
    last_ok = now
    local f = core.parse_json(res.data)
    if not (f and f.cellar and f.power) or (f.seq == cm.last.seq and not force) then return end
    force = false
    local t0 = core.get_us_time()
    -- An error here must not stop the server, so the whole frame, the HUD
    -- included, is applied under pcall.
    local ok, err = pcall(function()
      local c = cm.cellar.apply(f)
      local p = cm.power.apply(f)
      cm.last = { seq = f.seq, sim_t_s = f.sim_t_s, cellar = c, power = p, findings = #(f.findings or {}),
        controls = cm.controls.log, players = #core.get_connected_players(), apply_ms = (core.get_us_time() - t0) / 1000 }
      local lines = { "CherryMountain (cm-viz frame " .. tostring(f.seq) .. ", " .. tostring(f.source) .. ")",
        "Sim time " .. tostring(f.sim_time) .. "    CO2 " .. cm.fmt(c.avg_ppm) .. " ppm    grid " .. cm.fmt(f.power.grid_kw) .. " kW" }
      if cm.view == "operator" then
        lines[#lines + 1] = f.operator and ("OPERATOR VIEW: what the HMI shows" .. (f.operator.frozen and " (frozen)" or ""))
          or "OPERATOR VIEW: no HMI data in this frame, showing the truth"
      end
      for _, fd in ipairs(f.findings or {}) do
        lines[#lines + 1] = string.upper(tostring(fd.level or "info")) .. ": " .. tostring(fd.text)
      end
      if cm.controls.last_text then lines[#lines + 1] = cm.controls.last_text end
      cm.hud_set(lines, f.stale)
      if cm.settings.write_status then cm.write_world_file("cm_world_status.json", core.write_json(cm.last)) end
    end)
    if not ok then core.log("error", "cm_world: frame " .. tostring(f.seq) .. ": " .. tostring(err)) end
  end)
end)
