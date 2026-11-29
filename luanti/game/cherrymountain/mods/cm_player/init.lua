-- A blocky player model (models/cm_character.obj, from tools/make_media.py)
-- whose shirt takes a color from the player's name, so everyone can tell who is
-- who at a glance; the name tag floats above as usual.
local COLORS = { "e04848", "e8913a", "e8cf4a", "5cb85c", "46b8c8", "4a78d8", "8e5ad8", "d05ab8", "f0f0f0", "8a8f96" }

local function color_of(name)
  local h = 0
  for i = 1, #name do h = (h * 31 + name:byte(i)) % 2147483647 end
  return COLORS[h % #COLORS + 1]
end

core.register_on_joinplayer(function(p)
  p:set_properties({
    visual = "mesh", mesh = "cm_character.obj", visual_size = { x = 1, y = 1 },
    textures = { "cm_character.png^[multiply:#" .. color_of(p:get_player_name()) },
    backface_culling = false,
    collisionbox = { -0.3, 0.0, -0.3, 0.3, 1.7, 0.3 }, eye_height = 1.55,
  })
end)

-- No hand to wield: the console takes a bare punch.
core.override_item("", { wield_image = "blank.png", range = 10 })
