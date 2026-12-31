-- The phenix topology as a city (tools/topo_gen.py writes topology.json):
-- a terrace per Purdue level, the internet highest and the field networks on
-- the ground; a platform per VLAN; a tower per host; a cable from each router,
-- firewall or dual-homed host to every other VLAN it touches, carried on a tray
-- above the city so it never cuts through a terrace.
local T = {}
cm.topology = T
local fh = io.open(core.get_modpath("cm_world") .. "/topology.json", "r")
local data = fh and core.parse_json(fh:read("*a")) or { platforms = {}, towers = {}, cables = {}, levels = {} }
if fh then fh:close() end
T.data = data

local x0, y0, z0, x1, y1, z1 = 1e9, 1e9, 1e9, -1e9, -1e9, -1e9
for _, p in ipairs(data.platforms) do
  x0, x1 = math.min(x0, p.x0), math.max(x1, p.x1); z0, z1 = math.min(z0, p.z0), math.max(z1, p.z1)
  y0, y1 = math.min(y0, p.y), math.max(y1, p.y + 20)  -- the cable tray rides above
end
T.region = { { x = x0 - 12, y = y0 - 4, z = z0 - 8 }, { x = x1 + 12, y = y1 + 8, z = z1 + 8 } }
T.center = { x = (x0 + x1) / 2, y = (y0 + y1) / 2, z = (z0 + z1) / 2 }

local LEVEL_NODE = { "cm_world:block_red", "cm_world:block_orange", "cm_world:block_yellow", "cm_world:block_green", "cm_world:block_cyan", "cm_world:block_blue" }
local ROLE_CAP = { router = "cm_world:lamp_info", firewall = "cm_world:lamp_t3", plc = "cm_world:lamp_t1", rio = "cm_world:lamp_ok",
  hmi = "cm_world:lamp_warn", sim = "cm_world:block_violet", soc = "cm_world:block_magenta", server = "cm_world:lamp_info" }
local CABLE = { router = "cm_world:block_white", firewall = "cm_world:block_pink", plc = "cm_world:block_yellow", rio = "cm_world:block_green" }

function T.build()
  for _, p in ipairs(data.platforms) do
    local node = LEVEL_NODE[p.level + 1] or "cm_world:block_grey"
    cm.fill({ x = p.x0, y = p.y, z = p.z0 }, { x = p.x1, y = p.y, z = p.z1 }, node)
    -- Pillars down to the ground so each terrace stands on something.
    for _, c in ipairs({ { p.x0, p.z0 }, { p.x1, p.z0 }, { p.x0, p.z1 }, { p.x1, p.z1 } }) do
      if p.y > 0 then cm.fill({ x = c[1], y = 0, z = c[2] }, { x = c[1], y = p.y - 1, z = c[2] }, "cm_world:wall") end
    end
    -- The VLAN's name hangs off the middle of the platform's front edge.
    cm.label({ x = (p.x0 + p.x1) / 2, y = p.y - 0.4, z = p.z1 + 1.2 }, p.vlan)
  end
  for i, t in ipairs(data.towers) do
    cm.fill({ x = t.x, y = t.y, z = t.z }, { x = t.x, y = t.y + t.h - 2, z = t.z }, t.role == "firewall" and "cm_world:dark" or "cm_world:steel")
    cm.setn({ x = t.x, y = t.y + t.h - 1, z = t.z }, ROLE_CAP[t.role] or "cm_world:lamp_info")
    -- Neighbors' labels alternate in height so long host names do not overlap.
    -- The city is the full variant; lite does not have the hosts of its other modules.
    cm.label({ x = t.x, y = t.y + t.h + ((i % 2 == 0) and 2.2 or 0.8), z = t.z }, t.host .. (t.full_only and " (full only)" or ""))
  end
  for _, c in ipairs(data.cables) do
    for k = 1, #c.path - 1 do
      local a, b = c.path[k], c.path[k + 1]
      cm.line({ x = a[1], y = a[2], z = a[3] }, { x = b[1], y = b[2], z = b[3] }, CABLE[c.role] or "cm_world:block_white")
    end
  end
  -- Each level's title stands at the left end of its row, on a post.
  for _, l in ipairs(data.levels) do
    cm.fill({ x = l.x, y = 0, z = l.z }, { x = l.x, y = l.y, z = l.z }, "cm_world:steel")
    cm.label({ x = l.x, y = l.y + 1.6, z = l.z }, l.title)
  end
  cm.fill({ x = x0 - 10, y = -1, z = z0 - 6 }, { x = x1 + 10, y = -1, z = z1 + 6 }, "cm_world:floor")
end
