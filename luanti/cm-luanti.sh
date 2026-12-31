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
# Options of `up` (each also as an environment variable). `up` keeps the port, the
# address, --control and --admin of the last time until you give others, so a
# restart does not unlock the console; `reset` forgets them.
#   --experiment NAME   phenix experiment (CM_EXPERIMENT); default: the running
#                       one of cherrymountain-brewery and cherrymountain-lite
#   --password WORD     join password (CM_PASSWORD); default: the saved one, or a
#                       new random one, saved in ~/.config/cm-luanti/password
#   --port N            UDP port (CM_PORT, 30000)
#   --address HOST      the address coworkers type (CM_ADDRESS); default: this
#                       host's IPv4 addresses
#   --control WHO       everyone (default) or privileged (CM_CONTROL): who may
#                       press the console's buttons. privileged makes a console
#                       word (CM_CONTROL_PASSWORD), saved in control-password
#   --admin NAME        a player name with every privilege (CM_ADMIN), or none. It
#                       gets a password of its own (CM_ADMIN_PASSWORD), saved in
#                       admin-password
#   --vm NAME           the experiment's sim-ctl VM (CM_SIMCTL_VM, sim-ctl)
#   --phenix URL        phenix's web address (CM_PHENIX_URL, http://127.0.0.1:3000)
#   --image REF         the image (CM_IMAGE, ghcr.io/ghostofgoes/brew/cm-luanti:latest)
#   --no-pull           use the image already on this host (the air gap)
set -euo pipefail

# The container and its volume (another name is for tests).
NAME=${CM_LUANTI_NAME:-cm-luanti}
VOLUME=$NAME
STATE=${CM_LUANTI_STATE:-${XDG_CONFIG_HOME:-$HOME/.config}/cm-luanti}
IMAGE=${CM_IMAGE:-ghcr.io/ghostofgoes/brew/cm-luanti:latest}
PHENIX=${CM_PHENIX_URL:-http://127.0.0.1:3000}
PORT=${CM_PORT:-}
EXPERIMENT=${CM_EXPERIMENT:-}
VM=${CM_SIMCTL_VM:-sim-ctl}
PASSWORD=${CM_PASSWORD:-}
ADDRESS=${CM_ADDRESS:-}
CONTROL=${CM_CONTROL:-}
ADMIN=${CM_ADMIN:-}
ADMIN_PASSWORD=${CM_ADMIN_PASSWORD:-}
CONTROL_PASSWORD=${CM_CONTROL_PASSWORD:-}
PULL=1

die() { echo "cm-luanti: $*" >&2; exit 1; }
say() { echo "cm-luanti: $*"; }
need() { command -v "$1" >/dev/null 2>&1 || die "this needs $1"; }

usage() { sed -n '2,/^set -euo/p' "$0" | sed -e '$d' -e 's/^# \{0,1\}//'; }

# GET a phenix API path, with the API token when there is one.
phenix_get() {
    # The header comes from a file, so the token is not in the list of processes.
    # phenix is on this host or next to it, so no proxy.
    curl -fsS --noproxy '*' --max-time 5 -H @<([[ -z ${CM_PHENIX_TOKEN:-} ]] || echo "X-phenix-auth-token: Bearer $CM_PHENIX_TOKEN") \
        "$PHENIX/api/v1/$1" 2>/dev/null
}

# Print the values of one key, one per line, from the objects of a phenix JSON
# list where another key is set and not false (or of all of them). python3 reads
# the JSON; without it, a pattern that expects phenix's own key order.
json_values() {
    local key=$1 where=${2:-}
    if command -v python3 >/dev/null 2>&1; then
        python3 -c '
import json, sys
key, where = sys.argv[1], sys.argv[2]
def objects(d):
    if isinstance(d, dict):
        yield d
        for v in d.values():
            yield from objects(v)
    elif isinstance(d, list):
        for v in d:
            yield from objects(v)
try:
    doc = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
for o in objects(doc):
    if key in o and (not where or o.get(where)):
        print(o[key])
' "$key" "$where"
    elif [[ -n $where ]]; then
        tr '{' '\n' | grep -E "\"$where\": *(true|[1-9])" | grep -oE "\"$key\": *\"?[^,\"}]*" | sed -E 's/.*: *"?//'
    else
        grep -oE "\"$key\": *\"?[^,\"}]*" | sed -E 's/.*: *"?//'
    fi
}

# The running experiment that has sim-ctl, from phenix's API.
find_experiment() {
    local list running name
    list=$(phenix_get experiments) ||
        die "phenix does not answer at $PHENIX (set --phenix or CM_PHENIX_TOKEN, or pass --experiment)"
    running=$(json_values name running <<<"$list")
    for name in cherrymountain-brewery cherrymountain-lite; do
        if grep -qxF "$name" <<<"$running"; then
            echo "$name"
            return
        fi
    done
    die "no running cherrymountain-brewery or cherrymountain-lite in phenix; start one, or pass --experiment"
}

# Whether sim-ctl's tunnels to cm-viz (8090) and the event API (8081) are open.
# An open one has a clusterPort, its port on this host, which only the range's
# phenix (branch brew) lists. phenix lists a tunnel before it is open.
check_tunnels() {
    local fw open port waits=0
    fw=$(phenix_get "experiments/$EXPERIMENT/vms/$VM/forwards") || {
        say "warning: phenix did not list $VM's tunnels in $EXPERIMENT; the world waits for them"
        return
    }
    open=$(json_values dstPort clusterPort <<<"$fw")
    for port in 8090 8081; do
        grep -qxF "$port" <<<"$open" || {
            say "warning: $VM has no open tunnel to port $port yet; the world waits for it"
            waits=1
        }
    done
    ((waits)) || return 0
    if [[ -n $(json_values dstPort <<<"$fw") ]]; then
        say "         The tunnels open when the VM is up. If this stays, look at the phenix version:"
        say "         only the range's phenix (branch brew) says on which port a tunnel is."
    else
        say "         phenix lists no tunnel of $VM in $EXPERIMENT. Is that the name of its sim-ctl VM (--vm)?"
    fi
}

# Ten letters and digits, without the ones people misread (0 O 1 l I).
new_word() { LC_ALL=C tr -dc 'abcdefghijkmnpqrstuvwxyz23456789' </dev/urandom | head -c 10 || true; }

# Print the word saved in $STATE/$1, or $2.
saved() { if [[ -s $STATE/$1 ]]; then cat "$STATE/$1"; else echo "$2"; fi; }

# keep FILE VALUE: VALUE, or the word saved in $STATE/FILE, or a new one; saved
# in $STATE/FILE (mode 600) either way.
keep() {
    local file=$STATE/$1 value=$2
    if [[ -z $value && -s $file ]]; then value=$(<"$file"); fi
    [[ -n $value ]] || value=$(new_word)
    [[ $value != *[[:space:]]* ]] || die "a password has no spaces or line breaks"
    mkdir -p "$STATE"
    (umask 077 && printf '%s\n' "$value" >"$file")
    echo "$value"
}

save_options() {
    local before
    before=$(saved password "")
    PASSWORD=$(keep password "$PASSWORD")
    if [[ -n $before && $before != "$PASSWORD" ]]; then
        say "warning: the join password is new, but each name that joined before keeps its old password."
        say "         To lock everyone out, run: $0 reset"
    fi
    # The last admin knows the saved password, so another admin gets a new one.
    if [[ $ADMIN != "$(saved admin "")" ]]; then rm -f "$STATE/admin-password"; fi
    printf '%s\n' "$PORT" >"$STATE/port"
    printf '%s\n' "$CONTROL" >"$STATE/control"
    printf '%s\n' "$ADMIN" >"$STATE/admin"
    printf '%s\n' "$ADDRESS" >"$STATE/address"
    if [[ -n $ADMIN ]]; then ADMIN_PASSWORD=$(keep admin-password "$ADMIN_PASSWORD"); fi
    if [[ $CONTROL == privileged ]]; then CONTROL_PASSWORD=$(keep control-password "$CONTROL_PASSWORD"); fi
}

# What only the operator reads: never on the card.
print_secrets() {
    [[ -n $ADMIN || $CONTROL == privileged ]] || return 0
    echo
    echo "  For you only, not for the card:"
    if [[ -n $ADMIN ]]; then
        echo "    Admin: log in as $ADMIN with the password $ADMIN_PASSWORD"
        echo "    (saved in $STATE/admin-password)."
    fi
    if [[ $CONTROL == privileged ]]; then
        echo "    Console word: $CONTROL_PASSWORD. Give it to the white cell; inside,"
        echo "    /cmunlock $CONTROL_PASSWORD opens the console until the player leaves"
        echo "    (saved in $STATE/control-password)."
    fi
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
    local open
    # Only root may run "ufw status"; anyone can read whether ufw is on. So a user
    # who is not root gets the hint whenever ufw is on.
    if grep -qs '^ENABLED=yes' /etc/ufw/ufw.conf; then
        open=$(ufw status 2>/dev/null || true)
        grep -qE "^$PORT(/udp)?[[:space:]]+ALLOW" <<<"$open" ||
            echo "  The firewall (ufw) may block it. To open the port: sudo ufw allow $PORT/udp"
    elif command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
        open=$(firewall-cmd --list-ports 2>/dev/null || true)
        grep -qw "$PORT/udp" <<<"$open" ||
            echo "  The firewall (firewalld) may block it. To open the port: sudo firewall-cmd --add-port=$PORT/udp"
    fi
}

print_join() {
    [[ -s $STATE/password ]] || die "no saved password; run up first"
    PASSWORD=$(<"$STATE/password")
    PORT=$(saved port "${PORT:-30000}")
    [[ -n $ADDRESS ]] || ADDRESS=$(saved address "")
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
    5. Press Login. Inside: press K to fly, J to go fast; /cmcam cellar,
       fermenters, controls, power or topology jumps to a view.
    6. To keep your name, change its password: Esc, Change Password.
       Until then, anyone with this password can log in as you.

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
            --no-pull | -h | --help) ;;
            --*) (($# > 1)) || die "$1 needs a value (see --help)" ;;
        esac
        case $1 in
            --experiment) EXPERIMENT=$2; shift ;;
            --password) PASSWORD=$2; shift ;;
            --port) PORT=$2; shift ;;
            --address) ADDRESS=$2; shift ;;
            --control) CONTROL=$2; shift ;;
            --admin) ADMIN=$2; shift ;;
            --vm) VM=$2; shift ;;
            --phenix) PHENIX=$2; shift ;;
            --image) IMAGE=$2; shift ;;
            --no-pull) PULL=0 ;;
            -h | --help) usage; exit 0 ;;
            *) die "unknown option $1 (see --help)" ;;
        esac
        shift
    done
    PHENIX=${PHENIX%/}
    PORT=${PORT:-$(saved port 30000)}
    ADDRESS=${ADDRESS:-$(saved address "")}
    CONTROL=${CONTROL:-$(saved control everyone)}
    ADMIN=${ADMIN:-$(saved admin "")}
    [[ $ADMIN != none ]] || ADMIN=
    [[ $CONTROL == everyone || $CONTROL == privileged ]] || die "--control is everyone or privileged"
    [[ $PORT =~ ^[1-9][0-9]{0,4}$ && $PORT -le 65535 ]] || die "--port is a port number, not $PORT"
    [[ -n $EXPERIMENT ]] || EXPERIMENT=$(find_experiment)
    say "experiment $EXPERIMENT, phenix at $PHENIX"
    say "console: $CONTROL; admin: ${ADMIN:-none}"
    [[ -z $ADMIN || $ADMIN =~ ^[A-Za-z0-9_-]{1,20}$ ]] || die "--admin is a Luanti name: up to 20 letters, digits, - and _"
    check_tunnels
    save_options
    if ((PULL)); then
        docker pull -q "$IMAGE" >/dev/null || die "could not pull $IMAGE (in the air gap: docker load it, then use --no-pull)"
    fi
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    # The host's network: the server reaches phenix and the tunnels on
    # 127.0.0.1, and coworkers reach UDP $PORT on the host's addresses.
    # A bare -e NAME takes the value from this environment, so no password is in
    # the list of processes.
    CM_PASSWORD=$PASSWORD CM_ADMIN_PASSWORD=$ADMIN_PASSWORD CM_CONTROL_PASSWORD=$CONTROL_PASSWORD \
        CM_PHENIX_TOKEN=${CM_PHENIX_TOKEN:-} \
        docker run -d --name "$NAME" --restart unless-stopped --network host \
        --log-opt max-size=10m --log-opt max-file=3 -v "$VOLUME:/data" \
        -e CM_PASSWORD -e CM_ADMIN_PASSWORD -e CM_CONTROL_PASSWORD -e CM_PHENIX_TOKEN \
        -e CM_PORT="$PORT" -e CM_CONTROL="$CONTROL" -e CM_ADMIN="$ADMIN" \
        -e CM_PHENIX_URL="$PHENIX" -e CM_EXPERIMENT="$EXPERIMENT" -e CM_SIMCTL_VM="$VM" \
        "$IMAGE" >/dev/null
    say "started $NAME ($IMAGE); waiting for the world"
    local built=0
    for _ in $(seq 60); do
        if grep -q "static scenes built" <<<"$(docker logs "$NAME" 2>&1)"; then
            built=1
            break
        fi
        running || break
        sleep 1
    done
    if ((!built)) || ! running; then
        docker logs --tail 20 "$NAME" >&2
        docker stop "$NAME" >/dev/null 2>&1 || true # or Docker starts it again and again
        die "the server did not start; the lines above are its log. Is UDP port $PORT in use?"
    fi
    # The entry point deletes the file at each start, so it is this server's.
    local feed=
    for _ in $(seq 30); do
        feed=$(feed_line)
        [[ $feed == live* ]] && break
        sleep 1
    done
    if [[ $feed == live* ]]; then
        say "the world is live: frames arrive from cm-viz"
    else
        say "warning: no live data from cm-viz (${feed:-the world has not said why}); see: $0 status"
    fi
    print_secrets
    print_join
}

# Whether the server runs, and is still in its first start: Docker restarts a server
# that crashes, and lists it as running in between.
running() { [[ $(docker inspect -f '{{.State.Running}} {{.RestartCount}}' "$NAME" 2>/dev/null) == "true 0" ]]; }

# What the world shows now: "live; frame N, ...", "stale: why; ...", or "waiting for ...".
feed_line() { docker exec "$NAME" cat /data/world/cm_world_feed.txt 2>/dev/null || true; }

cmd_status() {
    need docker
    if [[ $(docker inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null) != true ]]; then
        echo "cm-luanti: not running (start it with: $0 up)"
        return 1
    fi
    docker ps -f "name=^$NAME\$" --format '{{.Names}}  {{.Status}}  {{.Image}}'
    echo "feed: $(feed_line)"
    docker logs --tail 200 "$NAME" 2>&1 | grep -E "cm_world: (feed|cm-viz|the event API|the admin|CONTROL|CONSOLE|console)|joins game|leaves game" | tail -10 || true
}

case ${1:-} in
    up) shift; cmd_up "$@" ;;
    join) print_join ;;
    status) cmd_status ;;
    logs) need docker; docker logs -f "$NAME" ;;
    down) need docker; docker rm -f "$NAME" >/dev/null && say "stopped (the accounts stay in the $VOLUME volume)" ;;
    reset)
        need docker
        docker info >/dev/null 2>&1 || die "docker does not answer, so nothing is deleted"
        docker rm -f "$NAME" >/dev/null 2>&1 || true
        if docker volume inspect "$VOLUME" >/dev/null 2>&1; then
            docker volume rm "$VOLUME" >/dev/null || die "the accounts are still in the volume $VOLUME"
        fi
        rm -f "$STATE"/{password,admin-password,control-password,port,address,control,admin}
        say "stopped, and deleted every account, the saved passwords, and the saved options"
        ;;
    -h | --help | help | "") usage ;;
    *) die "unknown command $1 (see --help)" ;;
esac
