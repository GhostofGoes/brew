-- Where the frame and the event API are. In the range, sim-ctl's cm-viz (8090)
-- and event API (8081) reach the phenix host through phenix's autotunnel, on
-- random host ports (docs/range/phenix.md). With cm_world.phenix_url and
-- cm_world.experiment set, the mod looks the ports up in phenix's forwards API,
-- and looks again whenever the feed drops. Without them, it uses
-- cm_world.frame_url and cm_world.events_url as they are (the offline harness,
-- or a fixed tunnel).
--
-- In a forward, `clusterHost` and `clusterPort` say where the tunnel listens.
-- `srcPort` does not: it is the port that phenix-tunneler takes on the computer
-- of a user, and nothing listens on it here.
local http = cm.http
local F = {}
cm.feeds = F
F.phenix = core.settings:get("cm_world.phenix_url")
F.phenix = F.phenix and F.phenix:gsub("/+$", "")
if F.phenix == "" then F.phenix = nil end
F.exp = core.settings:get("cm_world.experiment") or "cherrymountain-lite"
F.vm = core.settings:get("cm_world.simctl_vm") or "sim-ctl"
F.token = core.settings:get("cm_world.phenix_token")
-- Until phenix names the tunnels there is no address: 8090 and 8081 of this host are someone else's.
if F.phenix then cm.settings.frame_url, cm.settings.events_url = nil, nil end
F.state = F.phenix and ("looking up " .. F.vm .. "'s tunnels in " .. F.exp) or "fixed addresses"
--- Guest ports on sim-ctl: cm-viz and the event API.
local VIZ, EVENTS = 8090, 8081
local NAME = { [VIZ] = "cm-viz", [EVENTS] = "the event API" }

-- What phenix and minimega containers add to the name of their host.
local function trim(host) return (host:gsub("%-minimega$", ""):gsub("%-phenix$", "")) end
--- This host's own names (the entry point fills them in), whose tunnels are on 127.0.0.1.
local here = { ["localhost"] = true, ["127.0.0.1"] = true }
for name in (core.settings:get("cm_world.local_names") or ""):gmatch("%S+") do here[trim(name)] = true end

--- The address of an open tunnel ("host:port"), or nil and why there is none.
local function address(l)
  local port = tonumber(l.clusterPort)
  if l.status and l.status ~= "active" then
    return nil, "is " .. tostring(l.status) .. (l.error and (": " .. tostring(l.error)) or "")
  end
  if not port then return nil, "has no host port in phenix's answer; the range's phenix (branch brew) gives one" end
  local host = tostring(l.clusterHost or "127.0.0.1")
  return (here[trim(host)] and "127.0.0.1" or host) .. ":" .. string.format("%d", port)
end
--- Both tunnels are open. While they are not, init.lua keeps asking.
F.complete = not F.phenix
--- cm-viz answers only a request for a loopback name, as a tunnel on this host
--- gives it. A tunnel on another host of the cluster gets the same name.
F.headers = { "Host: 127.0.0.1" }
local busy, last = false, -1e9

function F.resolve(force)
  if not F.phenix or busy then return end
  local now = core.get_us_time() / 1e6
  if not force and now - last < 10 then return end
  busy, last = true, now
  local headers = { "Accept: application/json" }
  -- phenix leaves Authorization to a proxy in front of it, and reads a header of its own.
  if F.token and F.token ~= "" then headers[#headers + 1] = "X-phenix-auth-token: Bearer " .. F.token end
  local url = F.phenix .. "/api/v1/experiments/" .. F.exp .. "/vms/" .. F.vm .. "/forwards"
  http.fetch({ url = url, timeout = 5, extra_headers = headers }, function(res)
    busy = false
    if not res.succeeded or res.code ~= 200 then
      F.state = "phenix at " .. F.phenix .. " answered " .. tostring(res.code) .. " for " .. F.exp .. "/" .. F.vm
      return
    end
    local doc = core.parse_json(res.data, nil)
    local at, why = {}, {}
    for _, l in ipairs(type(doc) == "table" and type(doc.listeners) == "table" and doc.listeners or {}) do
      local dst = tonumber(l.dstPort)
      if NAME[dst] and not at[dst] and (l.dstHost == "127.0.0.1" or l.dstHost == "localhost") then
        at[dst], why[dst] = address(l)
      end
    end
    local function take(dst, key, path)
      local url = at[dst] and ("http://" .. at[dst] .. path)
      if url and url ~= cm.settings[key] then
        cm.settings[key] = url
        core.log("action", "cm_world: " .. NAME[dst] .. " is at " .. url)
      end
    end
    take(VIZ, "frame_url", "/frame.json")
    take(EVENTS, "events_url", "/api/v1/events")
    local miss = not at[VIZ] and VIZ or not at[EVENTS] and EVENTS
    F.state = miss and (F.vm .. "'s tunnel to " .. NAME[miss] .. " (" .. miss .. ") " .. (why[miss] or "is not in phenix yet")) or "open"
    F.complete = not miss
  end)
end
