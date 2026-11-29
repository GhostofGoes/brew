#!/usr/bin/env bash
# Run the CherryMountain Luanti server on the phenix host, so the white cell and
# coworkers can join from their own computers (luanti/README.md).
#
#   luanti/cm-luanti.sh up        start (or restart) the server, then print how to join
#   luanti/cm-luanti.sh join      print how to join again
#   luanti/cm-luanti.sh status    the server, its feed from the range, and who is on
#   luanti/cm-luanti.sh logs      follow the server's log
#   luanti/cm-luanti.sh down      stop it (accounts and the console's log are kept)
#   luanti/cm-luanti.sh reset     stop it and delete its data (every account)
#
# Options of `up` (each also as an environment variable):
#   --experiment NAME   phenix experiment (CM_EXPERIMENT); default: the running
#                       one of cherrymountain-brewery and cherrymountain-lite
#   --password WORD     join password (CM_PASSWORD); default: the saved one, or a
#                       new random one, saved in ~/.config/cm-luanti/password
#   --port N            UDP port (CM_PORT, 30000)
#   --address HOST      the address coworkers type (CM_ADDRESS); default: this
#                       host's IPv4 addresses
#   --control WHO       everyone (default) or privileged (CM_CONTROL): who may
#                       press the console's buttons
#   --admin NAME        a player name with every privilege (CM_ADMIN)
#   --phenix URL        phenix's web address (CM_PHENIX_URL, http://127.0.0.1:3000)
#   --image REF         the image (CM_IMAGE, ghcr.io/ghostofgoes/brew/cm-luanti:latest)
#   --no-pull           use the image already on this host (the air gap)
set -euo pipefail

NAME=cm-luanti
VOLUME=cm-luanti
STATE=${CM_LUANTI_STATE:-${XDG_CONFIG_HOME:-$HOME/.config}/cm-luanti}
IMAGE=${CM_IMAGE:-ghcr.io/ghostofgoes/brew/cm-luanti:latest}
PHENIX=${CM_PHENIX_URL:-http://127.0.0.1:3000}
PORT=${CM_PORT:-30000}
EXPERIMENT=${CM_EXPERIMENT:-}
PASSWORD=${CM_PASSWORD:-}
ADDRESS=${CM_ADDRESS:-}
CONTROL=${CM_CONTROL:-everyone}
ADMIN=${CM_ADMIN:-}
PULL=1

die() { echo "cm-luanti: $*" >&2; exit 1; }
say() { echo "cm-luanti: $*"; }
need() { command -v "$1" >/dev/null 2>&1 || die "this needs $1"; }

usage() { sed -n '2,/^set -euo/p' "$0" | sed -e '$d' -e 's/^# \{0,1\}//'; }

# The running experiment that has sim-ctl, from phenix's API.
find_experiment() {
    local list name
    list=$(curl -fsS --max-time 5 "$PHENIX/api/v1/experiments" 2>/dev/null) ||
        die "phenix does not answer at $PHENIX (set --phenix, or --experiment)"
    for name in cherrymountain-brewery cherrymountain-lite; do
        if grep -Eq "\"name\": *\"$name\"[^}]*\"running\": *true|\"running\": *true[^}]*\"name\": *\"$name\"" <<<"$list"; then
            echo "$name"
            return
        fi
    done
    die "no running cherrymountain-brewery or cherrymountain-lite in phenix; start one, or pass --experiment"
}

# The host ports of sim-ctl's tunnels to cm-viz (8090) and the event API (8080).
check_tunnels() {
    local fw
    fw=$(curl -fsS --max-time 5 "$PHENIX/api/v1/experiments/$EXPERIMENT/vms/sim-ctl/forwards" 2>/dev/null) || {
        say "warning: phenix did not list sim-ctl's tunnels in $EXPERIMENT; the world waits for them"
        return
    }
    for port in 8090 8080; do
        grep -Eq "\"dstPort\": *${port}[,}]" <<<"$fw" ||
            say "warning: sim-ctl has no tunnel to port $port yet (is the simulation up?); the world waits for it"
    done
}

saved_password() {
    if [[ -n $PASSWORD ]]; then
        :
    elif [[ -s $STATE/password ]]; then
        PASSWORD=$(<"$STATE/password")
    else
        # Ten letters and digits, without the ones people misread (0 O 1 l I).
        PASSWORD=$(LC_ALL=C tr -dc 'abcdefghijkmnpqrstuvwxyz23456789' </dev/urandom | head -c 10 || true)
    fi
    mkdir -p "$STATE"
    (umask 077 && printf '%s\n' "$PASSWORD" >"$STATE/password")
    printf '%s\n' "$PORT" >"$STATE/port"
}

addresses() {
    if [[ -n $ADDRESS ]]; then
        echo "$ADDRESS"
        return
    fi
    # This host's IPv4 addresses, without loopback and Docker's bridges.
    if command -v ip >/dev/null 2>&1; then
        ip -4 -o addr show scope global 2>/dev/null |
            awk '$2 !~ /^(docker|br-|veth|virbr|mega_)/ {split($4, a, "/"); print a[1]}' |
            head -3 || true
    else
        hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9.]+$' | grep -v '^172\.17\.' | head -3 || true
    fi
}

firewall_hint() {
    if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
        ufw status 2>/dev/null | grep -q "^$PORT/udp" ||
            echo "  The firewall (ufw) may block it. To open the port: sudo ufw allow $PORT/udp"
    elif command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
        firewall-cmd --list-ports 2>/dev/null | grep -q "$PORT/udp" ||
            echo "  The firewall (firewalld) may block it. To open the port: sudo firewall-cmd --add-port=$PORT/udp"
    fi
}

print_join() {
    [[ -s $STATE/password ]] || die "no saved password; run up first"
    PASSWORD=$(<"$STATE/password")
    [[ -s $STATE/port ]] && PORT=$(<"$STATE/port")
    local addrs
    addrs=$(addresses | paste -sd ' ' -)
    [[ -n $addrs ]] || addrs="(this host's address)"
    cat <<EOF

  CherryMountain Brewery is open in Luanti. To join from your own computer:

    1. Install Luanti (free, no account): https://www.luanti.org/downloads/
       Windows, macOS, Linux (Flatpak, or your distribution's package), Android.
    2. Open Luanti and pick the Join Game tab.
    3. Address: $addrs    Port: $PORT
    4. Name: any name you like.   Password: $PASSWORD
       The first time, Luanti asks you to confirm the password: it becomes
       the password of your name on this server.
    5. Press Login. Inside: press K to fly, J to go fast; /cmcam cellar,
       fermenters, controls, power or topology jumps to a view.

  The world shows the plant's ground truth: give the password to the white
  cell and guests, not to trainees. The port is UDP $PORT on this host.
EOF
    firewall_hint
}

cmd_up() {
    need docker
    need curl
    while (($#)); do
        case $1 in
            --experiment) EXPERIMENT=$2; shift ;;
            --password) PASSWORD=$2; shift ;;
            --port) PORT=$2; shift ;;
            --address) ADDRESS=$2; shift ;;
            --control) CONTROL=$2; shift ;;
            --admin) ADMIN=$2; shift ;;
            --phenix) PHENIX=$2; shift ;;
            --image) IMAGE=$2; shift ;;
            --no-pull) PULL=0 ;;
            -h | --help) usage; exit 0 ;;
            *) die "unknown option $1 (see --help)" ;;
        esac
        shift
    done
    [[ $CONTROL == everyone || $CONTROL == privileged ]] || die "--control is everyone or privileged"
    [[ -n $EXPERIMENT ]] || EXPERIMENT=$(find_experiment)
    say "experiment $EXPERIMENT, phenix at $PHENIX"
    check_tunnels
    saved_password
    if ((PULL)); then
        docker pull -q "$IMAGE" >/dev/null || die "could not pull $IMAGE (in the air gap: docker load it, then use --no-pull)"
    fi
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    # The host's network: the server reaches phenix and the tunnels on
    # 127.0.0.1, and coworkers reach UDP $PORT on the host's addresses.
    docker run -d --name "$NAME" --restart unless-stopped --network host \
        -v "$VOLUME:/data" \
        -e CM_PASSWORD="$PASSWORD" -e CM_PORT="$PORT" -e CM_CONTROL="$CONTROL" \
        -e CM_ADMIN="$ADMIN" -e CM_PHENIX_URL="$PHENIX" -e CM_EXPERIMENT="$EXPERIMENT" \
        -e CM_PHENIX_TOKEN="${CM_PHENIX_TOKEN:-}" \
        "$IMAGE" >/dev/null
    say "started $NAME ($IMAGE); waiting for the world"
    local i
    for i in $(seq 60); do
        docker logs "$NAME" 2>&1 | grep -q "static scenes built" && break
        docker ps -q -f "name=^$NAME\$" | grep -q . || { docker logs --tail 20 "$NAME" >&2; die "the server stopped"; }
        sleep 1
    done
    for i in $(seq 30); do
        docker exec "$NAME" sh -c 'grep -q "\"seq\":[1-9]" /data/world/cm_world_status.json' 2>/dev/null && {
            say "the world is live: frames arrive from cm-viz"
            break
        }
        ((i == 30)) && say "warning: no frame from cm-viz yet; see: $0 status"
        sleep 1
    done
    print_join
}

cmd_status() {
    need docker
    if ! docker ps -q -f "name=^$NAME\$" | grep -q .; then
        echo "cm-luanti: not running (start it with: $0 up)"
        return 1
    fi
    docker ps -f "name=^$NAME\$" --format '{{.Names}}  {{.Status}}  {{.Image}}'
    docker exec "$NAME" sh -c 'cat /data/world/cm_world_status.json 2>/dev/null' |
        sed -E 's/.*"players":([0-9]+).*"seq":([-0-9]+),"sim_t_s":([0-9.]+).*/players \1, cm-viz frame \2, sim time \3 s/' || true
    echo
    docker logs --tail 200 "$NAME" 2>&1 | grep -E "cm_world: (cm-viz|the event API|CONTROL)|joins game|leaves game" | tail -10 || true
}

case ${1:-} in
    up) shift; cmd_up "$@" ;;
    join) print_join ;;
    status) cmd_status ;;
    logs) need docker; docker logs -f "$NAME" ;;
    down) need docker; docker rm -f "$NAME" >/dev/null && say "stopped (the accounts stay in the $VOLUME volume)" ;;
    reset)
        need docker
        docker rm -f "$NAME" >/dev/null 2>&1 || true
        docker volume rm "$VOLUME" >/dev/null 2>&1 || true
        rm -f "$STATE/password"
        say "stopped, and deleted every account and the saved password"
        ;;
    -h | --help | help | "") usage ;;
    *) die "unknown command $1 (see --help)" ;;
esac
