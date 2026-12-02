-- Who may do what (luanti/README.md, "Access"). The join password
-- (default_password) becomes the password of every new name, and it stays so
-- until that player changes it. A name alone therefore proves nothing, and two
-- things do not rest on names:
--   * The admin's name (the `name` setting) gets its own password,
--     cm_world.admin_password, at every start. A guest with the join password
--     cannot log in as the admin, before or after the admin first joins.
--   * With cm_world.control = privileged, the console needs the white cell's
--     word, cm_world.control_password: `/cmunlock <word>` gives cm_control for
--     that session only. Nobody keeps it across a reconnect, so logging in
--     under someone else's name does not bring their console with it.
local A = {}
cm.access = A
A.admin = core.settings:get("name") or ""
local admin_pw = core.settings:get("cm_world.admin_password") or ""
local control_pw = core.settings:get("cm_world.control_password") or ""
A.privileged = core.settings:get("cm_world.control") == "privileged"
--- Seconds a player waits after a wrong word before /cmunlock tries again.
local RETRY_S = 5
local next_try = {}

core.register_privilege("cm_control", {
  description = "Use the white cell's console (sends events to the plant)",
  give_to_singleplayer = true,
})

-- The auth database is open once the mods have loaded.
core.after(0, function()
  if A.admin ~= "" and admin_pw ~= "" then
    core.set_player_password(A.admin, core.get_password_hash(A.admin, admin_pw))
    core.log("action", "cm_world: the admin " .. A.admin .. " has a password of its own")
  elseif A.admin ~= "" and core.settings:get("default_password") ~= "" then
    core.log("warning", "cm_world: the admin " .. A.admin .. " has no password of its own;"
      .. " anyone with the join password can log in as " .. A.admin)
  end
end)

local function set_control(name, on)
  local privs = core.get_player_privs(name)
  if (privs.cm_control or false) == on then return end
  privs.cm_control = on or nil
  core.set_player_privs(name, privs)
end

core.register_on_joinplayer(function(p)
  local name = p:get_player_name()
  if not A.privileged then
    set_control(name, true)
  elseif not core.check_player_privs(name, { server = true }) then
    -- A grant from an earlier session is not proof of who is on this one.
    set_control(name, false)
  end
end)

core.register_on_leaveplayer(function(p)
  local name = p:get_player_name()
  next_try[name] = nil
  if A.privileged and not core.check_player_privs(name, { server = true }) then set_control(name, false) end
end)

core.register_chatcommand("cmunlock", {
  params = "<word>",
  description = "Unlock the white cell's console for this session with the white cell's word",
  func = function(name, word)
    if not A.privileged then return true, "the console is open to everyone here" end
    if control_pw == "" then return false, "this server has no console word; ask the admin for /grant " .. name .. " cm_control" end
    local now = core.get_us_time() / 1e6
    if next_try[name] and now < next_try[name] then return false, "wait a few seconds before you try again" end
    if word ~= control_pw then
      next_try[name] = now + RETRY_S
      core.log("action", "cm_world: CONSOLE UNLOCK REFUSED for " .. name)
      return false, "that is not the white cell's word"
    end
    set_control(name, true)
    core.log("action", "cm_world: console unlocked by " .. name)
    return true, "the console is yours until you leave"
  end,
})

--- The chat lines a joining player reads about names and the console.
function A.welcome()
  local lines = {}
  if core.settings:get("default_password") ~= "" then
    lines[#lines + 1] = "Your name's password is the join password until you change it (Esc, Change Password)."
      .. " Change it, or anyone with the join password can use your name."
  end
  if A.privileged then
    lines[#lines + 1] = "The console needs the white cell's word: /cmunlock <word>."
  end
  return lines
end
