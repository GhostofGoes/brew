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
-- The handle can reach every address of this host, so it stays local to this
-- mod: the files below take their copy while they load.
local http = core.request_http_api()
assert(http, "cm_world: add cm_world to secure.http_mods")
cm.http = http
cm.settings = {
  frame_url = core.settings:get("cm_world.frame_url") or "http://127.0.0.1:8090/frame.json",
  events_url = core.settings:get("cm_world.events_url") or "http://127.0.0.1:8081/api/v1/events",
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
cm.http = nil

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
  -- Without the HMI's values, the "operator view" would be the truth under another name.
  if view == "operator" and not cm.has_hmi then
    return false, "not switched: cm-viz sends no HMI values here, so the world has only the truth to show"
  end
  cm.view, force = view, true
  if cm.controls.view_label then cm.relabel(cm.controls.view_label, "View: " .. view) end
  core.chat_send_all("View: " .. (view == "operator" and "what the operator's HMI shows" or "the truth") .. " (" .. who .. ")")
  return true, "view " .. view
end
core.register_chatcommand("cmview", { params = "<truth|operator>", description = "Show the truth or what the operator's HMI shows",
  privs = { cm_control = true },
  func = function(name, param) return cm.set_view(param ~= "" and param or (cm.view == "truth" and "operator" or "truth"), name) end })

-- One line for `cm-luanti.sh up` and `status`: what the world shows now.
-- The server log gets each change between live, stale, and no data.
local feed_line, feed_kind
local function feed(line)
  local kind = line:match("^live") or line:gsub("frame %d.*", "")
  if kind ~= feed_kind then core.log(kind == "live" and "action" or "warning", "cm_world: feed: " .. line) end
  feed_kind = kind
  if cm.settings.write_status and line ~= feed_line then cm.write_world_file("cm_world_feed.txt", line .. "\n") end
  feed_line = line
end

-- Poll the frame; apply only a new one. A failed fetch or a stale frame greys
-- the HUD. cm-viz marks the last frame stale and keeps its seq, so a frame is
-- new when its seq, its stale mark, or its reason moves.
local busy, acc, last_ok = false, 0, 0
--- Seconds between tries while there is no data: the engine logs each failure.
local LOST_POLL_S = 3
local wait_s = cm.settings.poll_s
local seen
core.register_globalstep(function(dtime)
  acc = acc + dtime
  if not cm.ready or busy or acc < wait_s then return end
  acc = 0
  cm.hud_set()
  if not cm.feeds.complete then cm.feeds.resolve() end
  local function lost(code)
    if core.get_us_time() / 1e6 - last_ok <= 5 then return end
    wait_s = LOST_POLL_S
    cm.feeds.resolve()
    seen = nil
    local at = cm.settings.frame_url and (" at " .. cm.settings.frame_url
      .. (code == 0 and " (no answer)" or " (HTTP " .. tostring(code) .. ")")) or ""
    cm.hud_set({ "NO DATA: waiting for cm-viz" .. at, "Tunnels: " .. cm.feeds.state }, true)
    feed("waiting for cm-viz" .. at .. "; tunnels: " .. cm.feeds.state)
  end
  if not cm.settings.frame_url then return lost() end
  busy = true
  http.fetch({ url = cm.settings.frame_url, timeout = 3, extra_headers = cm.feeds.headers }, function(res)
    busy = false
    local f = res.succeeded and res.code == 200 and core.parse_json(res.data) or nil
    if not (type(f) == "table" and f.cellar and f.power) then return lost(res.code) end
    last_ok, wait_s = core.get_us_time() / 1e6, cm.settings.poll_s
    local key = tostring(f.seq) .. "/" .. tostring(f.stale) .. "/" .. tostring(f.problem)
    if key == seen and not force then return end
    seen, force = key, false
    local t0 = core.get_us_time()
    -- An error here must not stop the server, so the whole frame, the HUD
    -- included, is applied under pcall.
    local ok, err = pcall(function()
      cm.has_hmi, cm.leaks = f.operator ~= nil, {}
      for _, v in ipairs(f.cellar.vessels or {}) do cm.leaks[v.label or ""] = v.leak_gps end
      local c = cm.cellar.apply(f)
      local p = cm.power.apply(f)
      cm.last = { seq = f.seq, stale = f.stale or false, labels = cm.count_labels(), sim_t_s = f.sim_t_s, cellar = c, power = p, findings = #(f.findings or {}),
        controls = cm.controls.log, players = #core.get_connected_players(), apply_ms = (core.get_us_time() - t0) / 1000 }
      local lines = { (f.site_name or "CherryMountain") .. " (cm-viz frame " .. tostring(f.seq) .. ", " .. tostring(f.source) .. ")",
        "Sim time " .. tostring(f.sim_time), "CO2 " .. cm.fmt(c.shown_ppm) .. " ppm" .. (c.view == "operator" and " (HMI)" or "")
          .. (f.power.present ~= false and ("    grid " .. cm.fmt(f.power.grid_kw) .. " kW") or "") }
      if f.stale then table.insert(lines, 1, "NO NEW DATA: " .. tostring(f.problem or "the simulation has stopped") .. ". What you see is old.") end
      if cm.view == "operator" then
        lines[#lines + 1] = f.operator and ("OPERATOR VIEW: what the HMI shows" .. (f.operator.frozen and " (frozen)" or ""))
          or "NOT THE OPERATOR VIEW: cm-viz sends no HMI values, so this is the TRUTH"
      end
      for _, fd in ipairs(f.findings or {}) do
        lines[#lines + 1] = string.upper(tostring(fd.level or "info")) .. ": " .. tostring(fd.text)
      end
      if cm.controls.last_text then lines[#lines + 1] = cm.controls.last_text end
      cm.hud_set(lines, f.stale)
      feed((f.stale and "stale: " .. tostring(f.problem or "the simulation has stopped") or "live") .. "; frame " .. tostring(f.seq)
        .. ", sim time " .. tostring(f.sim_time) .. ", players " .. cm.last.players)
      if cm.settings.write_status then cm.write_world_file("cm_world_status.json", core.write_json(cm.last)) end
    end)
    if not ok then
      core.log("error", "cm_world: frame " .. tostring(f.seq) .. ": " .. tostring(err))
      cm.hud_set({ "ERROR: the world cannot draw frame " .. tostring(f.seq) .. ". What you see is old. See cm-luanti.sh logs." }, true)
      feed("error: the world cannot draw frame " .. tostring(f.seq) .. ": " .. tostring(err):gsub("%s+", " "))
    end
  end)
end)
