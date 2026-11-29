-- Where the frame and the event API are. In the range, sim-ctl's cm-viz (8090)
-- and event API (8080) reach the phenix host through phenix's autotunnel, on
-- random host ports that change when sim-ctl restarts (spikes/autotunnel). With
-- cm_world.phenix_url and cm_world.experiment set, the mod looks the ports up
-- in phenix's forwards API, and looks again whenever the feed drops. Without
-- them, it uses cm_world.frame_url and cm_world.events_url as they are (the
-- offline harness, or a fixed tunnel).
local F = {}
cm.feeds = F
F.phenix = core.settings:get("cm_world.phenix_url")
if F.phenix == "" then F.phenix = nil end
F.exp = core.settings:get("cm_world.experiment") or "cherrymountain-lite"
F.vm = core.settings:get("cm_world.simctl_vm") or "sim-ctl"
F.token = core.settings:get("cm_world.phenix_token")
F.state = F.phenix and ("looking up " .. F.vm .. "'s tunnels in " .. F.exp) or "fixed addresses"
--- Guest ports on sim-ctl: cm-viz and the event API.
local VIZ, EVENTS = 8090, 8080
local busy, last = false, -1e9

function F.resolve(force)
  if not F.phenix or busy then return end
  local now = core.get_us_time() / 1e6
  if not force and now - last < 10 then return end
  busy, last = true, now
  local headers = { "Accept: application/json" }
  if F.token and F.token ~= "" then headers[#headers + 1] = "Authorization: Bearer " .. F.token end
  local url = F.phenix .. "/api/v1/experiments/" .. F.exp .. "/vms/" .. F.vm .. "/forwards"
  cm.http.fetch({ url = url, timeout = 5, extra_headers = headers }, function(res)
    busy = false
    if not res.succeeded or res.code ~= 200 then
      F.state = "phenix at " .. F.phenix .. " answered " .. tostring(res.code) .. " for " .. F.exp .. "/" .. F.vm
      return
    end
    local doc = core.parse_json(res.data, nil)
    local ports = {}
    for _, l in ipairs(type(doc) == "table" and doc.listeners or {}) do
      if l.dstHost == "127.0.0.1" or l.dstHost == "localhost" then ports[l.dstPort] = l.srcPort end
    end
    local frame = ports[VIZ] and ("http://127.0.0.1:" .. ports[VIZ] .. "/frame.json")
    local events = ports[EVENTS] and ("http://127.0.0.1:" .. ports[EVENTS] .. "/api/v1/events")
    if frame and frame ~= cm.settings.frame_url then core.log("action", "cm_world: cm-viz is at " .. frame) end
    if events and events ~= cm.settings.events_url then core.log("action", "cm_world: the event API is at " .. events) end
    cm.settings.frame_url = frame or cm.settings.frame_url
    cm.settings.events_url = events or cm.settings.events_url
    F.state = (frame and events) and "found" or (F.vm .. " has no tunnel to " .. (frame and EVENTS or VIZ) .. " yet")
  end)
end
