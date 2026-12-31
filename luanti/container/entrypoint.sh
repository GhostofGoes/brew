#!/usr/bin/env bash
# Entry point of the cm-luanti image (luanti/Dockerfile): write the server's
# settings from the environment, then run the Luanti server as the unprivileged
# user abc. The world, its player accounts, and the console's log live in /data
# (a volume), so a restart keeps everyone's password.
#
# Environment (luanti/README.md has the whole table):
#   CM_PASSWORD     the join password every new player types once (required
#                   unless CM_OPEN=1)
#   CM_PHENIX_URL   phenix's web address (http://127.0.0.1:3000), to find
#                   sim-ctl's tunnels; CM_EXPERIMENT names the experiment
#   CM_SIMCTL_VM    the name of the experiment's sim-ctl VM (sim-ctl)
#   CM_FRAME_URL    cm-viz's /frame.json when there is no phenix (the harness)
#   CM_EVENTS_URL   the event API when there is no phenix (the harness)
#   CM_CONTROL      everyone (default) or privileged: who may use the console
#   CM_ADMIN        a player name that gets every privilege
#   CM_ADMIN_PASSWORD  the admin's own password, set at every start (required
#                   with CM_ADMIN and CM_PASSWORD: the join password must not
#                   open the admin's name)
#   CM_CONTROL_PASSWORD  the white cell's word for /cmunlock when CM_CONTROL is
#                   privileged
#   CM_PORT         the UDP port (30000)
#   CM_SERVER_BIN   run this server binary as the current user instead (tests)
set -euo pipefail

data=${CM_DATA:-/data}
conf="$data/minetest.conf"
port=${CM_PORT:-30000}

if [[ -z ${CM_PASSWORD:-} && ${CM_OPEN:-0} != 1 ]]; then
    echo "cm-luanti: set CM_PASSWORD (the join password), or CM_OPEN=1 for a server without one" >&2
    exit 64
fi
case ${CM_CONTROL:-everyone} in
    everyone | privileged) ;;
    *)
        echo "cm-luanti: CM_CONTROL is everyone or privileged, not ${CM_CONTROL}" >&2
        exit 64
        ;;
esac

if [[ -n ${CM_ADMIN:-} && -n ${CM_PASSWORD:-} && -z ${CM_ADMIN_PASSWORD:-} ]]; then
    echo "cm-luanti: CM_ADMIN needs CM_ADMIN_PASSWORD, or anyone with the join password can log in as ${CM_ADMIN}" >&2
    exit 64
fi
# A value is one line of minetest.conf; a newline would add settings.
for var in CM_PASSWORD CM_ADMIN CM_ADMIN_PASSWORD CM_CONTROL_PASSWORD CM_SERVER_NAME CM_MOTD \
    CM_PHENIX_URL CM_PHENIX_TOKEN CM_EXPERIMENT CM_SIMCTL_VM CM_FRAME_URL CM_EVENTS_URL; do
    if [[ ${!var:-} == *$'\n'* || ${!var:-} == *$'\r'* ]]; then
        echo "cm-luanti: $var has a line break" >&2
        exit 64
    fi
done

if [[ ! $port =~ ^[0-9]{1,5}$ ]] || ((10#$port < 1 || 10#$port > 65535)); then
    echo "cm-luanti: CM_PORT is a port number, not $port" >&2
    exit 64
fi

# The server talks only to the range. A proxy that Docker puts in each container
# (~/.docker/config.json) would take those requests.
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY

mkdir -p "$data/world"
# The mod builds the whole map again at each start. Without the old one, nothing
# of an earlier version or experiment stays in the world, and no old status looks
# like a live one. The accounts are in files of their own.
rm -f "$data/world/map.sqlite" "$data/world"/cm_world_{status.json,feed.txt,tour.txt}
{
    echo "# Written by the cm-luanti entry point at each start; set the environment instead."
    echo "server_name = ${CM_SERVER_NAME:-CherryMountain Brewery}"
    echo "server_description = ${CM_MOTD:-The brewery, live from the range. White cell and guests only: this is the ground truth.}"
    echo "motd = ${CM_MOTD:-Welcome to the CherryMountain Brewery. Press K to fly. /cmcam cellar, fermenters, controls, power, topology.}"
    echo "server_announce = false"
    echo "port = $port"
    echo "max_users = ${CM_MAX_USERS:-30}"
    # Luanti binds IPv6 by default, and a container without IPv6 then fails.
    echo "ipv6_server = ${CM_IPV6:-false}"
    echo "enable_ipv6 = ${CM_IPV6:-false}"
    # The server also has a metrics page on TCP 30000 of 127.0.0.1, and does not
    # start when that port is taken. Nothing reads the page, so take any free port.
    echo "prometheus_listener_address = 127.0.0.1:0"
    echo "secure.http_mods = cm_world"
    echo "mg_name = singlenode"
    echo "time_speed = 0"
    echo "enable_damage = false"
    echo "creative_mode = true"
    echo "static_spawnpoint = 13,13,-17"
    # See minetest.conf of the game: the labels need their blocks in memory.
    echo "server_unload_unused_data_timeout = 1000000000"
    echo "map_generation_limit = 480"
    if [[ -n ${CM_PASSWORD:-} ]]; then
        # A new name logs in with this, and keeps it until the player changes it.
        echo "default_password = ${CM_PASSWORD}"
        echo "disallow_empty_password = true"
    fi
    if [[ -n ${CM_ADMIN:-} ]]; then echo "name = ${CM_ADMIN}"; fi
    if [[ -n ${CM_ADMIN_PASSWORD:-} ]]; then echo "cm_world.admin_password = ${CM_ADMIN_PASSWORD}"; fi
    if [[ -n ${CM_CONTROL_PASSWORD:-} ]]; then echo "cm_world.control_password = ${CM_CONTROL_PASSWORD}"; fi
    echo "cm_world.control = ${CM_CONTROL:-everyone}"
    echo "cm_world.view = ${CM_VIEW:-truth}"
    if [[ -n ${CM_PHENIX_URL:-} ]]; then echo "cm_world.phenix_url = ${CM_PHENIX_URL}"; fi
    if [[ -n ${CM_PHENIX_TOKEN:-} ]]; then echo "cm_world.phenix_token = ${CM_PHENIX_TOKEN}"; fi
    echo "cm_world.experiment = ${CM_EXPERIMENT:-cherrymountain-lite}"
    echo "cm_world.simctl_vm = ${CM_SIMCTL_VM:-sim-ctl}"
    # With --network host, this is the phenix host's own name.
    echo "cm_world.local_names = $(hostname) $(hostname -s 2>/dev/null || true)"
    echo "cm_world.frame_url = ${CM_FRAME_URL:-http://127.0.0.1:8090/frame.json}"
    echo "cm_world.events_url = ${CM_EVENTS_URL:-http://127.0.0.1:8081/api/v1/events}"
    echo "cm_world.write_status = ${CM_WRITE_STATUS:-true}"
    # Extra settings, one per line (the smoke test's hooks, for example).
    if [[ -n ${CM_EXTRA_CONF:-} ]]; then printf '%s\n' "$CM_EXTRA_CONF"; fi
} > "$conf"
chmod 600 "$conf"

# The log goes to the container's output (docker logs), not to a file.
args=(--config "$conf" --world "$data/world" --gameid cherrymountain --port "$port" --logfile "" "$@")
if [[ -n ${CM_SERVER_BIN:-} ]]; then
    # Outside the image (the smoke test's local engine): this user, that binary.
    exec "$CM_SERVER_BIN" "${args[@]}"
fi
chown -R abc:abc "$data"
export HOME="$data"
unset MINETEST_GAME_PATH # the base image sets the old name; Luanti warns about it
exec s6-setuidgid abc luantiserver "${args[@]}"
