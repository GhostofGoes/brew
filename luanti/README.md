# The CherryMountain world in Luanti

A walkable copy of the plant for the white cell and guests. It runs live from the
range. [Luanti](https://www.luanti.org/) (formerly Minetest) is a free,
open-source voxel game with no accounts. The world shows the cellar, the
fermenters, the plant's power and the phenix topology. It reads the same frames
as cm-viz ([viz/README.md](../viz/README.md)). A console in the world sends
white-cell events to sim-ctl's event API.

![Two players at the white cell's console](../spikes/luanti-world/evidence/turnkey/two-players-console.png)

The world shows the ground truth. Give the password to the white cell and
guests. Do not give it to trainees.

The world needs the range's own phenix (branch `brew` of the fork, the one in
[Install phenix](../docs/get-started/install.md)). Only that phenix says on which port of the
host a tunnel is. [Known gaps](#known-gaps) says what is not proven yet.

[GUIDE.md](GUIDE.md) is the step-by-step guide for operators and players. It
needs no knowledge of Luanti and covers the install of the client.

## Start the server and let coworkers join

On the phenix host, with a `lite` or `full` experiment running:

```shell
luanti/cm-luanti.sh up
```

The script finds the running experiment (`cherrymountain-brewery` or
`cherrymountain-lite`). It pulls `ghcr.io/ghostofgoes/brew/cm-luanti:latest` and
starts the server in Docker on UDP port 30000. Then it prints a card to give to
coworkers:

```text
  CherryMountain Brewery is open in Luanti. To join from your own computer:

    1. Install Luanti (free, no account): https://www.luanti.org/downloads/
       Windows, macOS, Linux (Flatpak, or your distribution's package), Android.
    2. Open Luanti and pick the Join Game tab.
    3. Address: 10.0.0.5    Port: 30000
    4. Name: any name you like.   Password: k7rmd3xq2p
    5. Press Login. Inside: press K to fly, J to go fast; /cmcam cellar,
       fermenters, controls, power or topology jumps to a view.
    6. To keep your name, change its password: Esc, Change Password.
       Until then, anyone with this password can log in as you.
```

The password is random the first time. The script saves it in
`~/.config/cm-luanti/password` and uses it again on each `up`.
`cm-luanti.sh join` prints the card again. The clients 5.6.1 and 5.10.0 were
tested against the 5.18.0 server. Luanti's clients and servers of 5.x work
together, but the current 5.18.1 client was not tried here.

| Command | What it does |
|---|---|
| `up [options]` | Starts or restarts the server, waits for live data, and prints the card. It keeps `--port`, `--address`, `--control` and `--admin` of the last time |
| `join` | Prints the card again |
| `status` | Shows the container, the feed (`live`, `stale` or `waiting`, with the reason), the player count, and recent joins and console actions |
| `logs` | Follows the server log |
| `down` | Stops the server. The accounts and the console's log stay in the `cm-luanti` volume |
| `reset` | Stops the server and deletes its data: every account, the saved passwords and the saved options |

| Option of `up` | Environment | Default |
|---|---|---|
| `--experiment NAME` | `CM_EXPERIMENT` | The running `cherrymountain-brewery` or `cherrymountain-lite` |
| `--password WORD` | `CM_PASSWORD` | The saved one, or a new random one |
| `--port N` | `CM_PORT` | 30000 (UDP) |
| `--address HOST` | `CM_ADDRESS` | This host's IPv4 addresses, for the card only |
| `--control WHO` | `CM_CONTROL` | `everyone`, for demos. `privileged`, for exercises, limits the console to players with `cm_control` and makes a console word |
| `--admin NAME` | `CM_ADMIN` | None. That player name gets every privilege and a password of its own. `--admin none` removes a saved admin |
| | `CM_ADMIN_PASSWORD` | The saved one, or a new random one (with `--admin`) |
| | `CM_CONTROL_PASSWORD` | The saved console word, or a new random one (with `--control privileged`) |
| `--vm NAME` | `CM_SIMCTL_VM` | `sim-ctl`. At a site of the fleet, it is `<site>-sim-ctl`, for example `ep-sim-ctl` |
| `--phenix URL` | `CM_PHENIX_URL` | `http://127.0.0.1:3000` |
| `--image REF` | `CM_IMAGE` | `ghcr.io/ghostofgoes/brew/cm-luanti:latest` |
| `--no-pull` | | Pulls the image. Use `--no-pull` in the air gap |

When phenix needs a login, set `CM_PHENIX_TOKEN` to an API token.

With `--admin` or `--control privileged`, `up` also prints the admin's password
and the console word, above the card and for you only. They are saved in
`~/.config/cm-luanti/admin-password` and `control-password`. Do not put them on
the card.

If coworkers cannot connect, check the host's firewall. The card shows the `ufw`
or `firewalld` command when one of them blocks the port. Luanti uses UDP only.

### In the air gap

On a computer with internet access:

```shell
docker pull ghcr.io/ghostofgoes/brew/cm-luanti:latest
docker save ghcr.io/ghostofgoes/brew/cm-luanti:latest | gzip > cm-luanti.tar.gz
```

On the phenix host:

```shell
gunzip -c cm-luanti.tar.gz | docker load
luanti/cm-luanti.sh up --no-pull
```

The image needs no download when it runs. The game has its own blocks, textures
and player model. `/usr/share/doc/cm-luanti` in the image has the licenses of what
it redistributes. Coworkers need the Luanti client. The downloads page has
installers that work offline.

## How it works

```mermaid
flowchart LR
  P["phenix API<br/>/vms/sim-ctl/forwards"] -- "host ports of 8090 and 8081" --> W
  V["cm-viz on sim-ctl<br/>/frame.json"] -- "autotunnel" --> W["cm-luanti<br/>(Luanti server, cm_world mod)"]
  W -- "POST /api/v1/events" --> E["sim-ctl event API"]
  W -- "UDP 30000" --> C["Luanti clients<br/>(white cell, guests)"]
```

Text alternative: the server runs on the phenix host's network. The `cm_world`
mod asks phenix for sim-ctl's forwards. The forwards map sim-ctl's ports 8090
(cm-viz) and 8081 (the event API) to random host ports. The mod reads cm-viz's
`/frame.json` twice a second and redraws the scenes from it. A console button
posts an event to the event API. Players connect to the server over UDP.

In a forward, `clusterPort` is the port on the host. `srcPort` (18090, 18080) is
the port that `phenix-tunneler` takes on a user's computer, and nothing listens on
it on the host
([Reaching a service in a VM](../docs/range/phenix.md#reaching-a-service-in-a-vm)).
phenix's own `main` does not list `clusterPort`.

The host ports change when the experiment restarts. When the feed stops for 5
seconds, the mod asks phenix again and follows the new port. The world always
says what it has:

| HUD and `status` | Meaning |
|---|---|
| Sim time, CO₂ and grid power (`live`) | Frames arrive |
| `NO NEW DATA` (`stale`), grey | cm-viz answers, but the simulation has stopped. The world shows the last frame |
| `NO DATA: waiting for cm-viz` (`waiting`), grey | cm-viz does not answer, or its tunnel is not open. The line gives the reason |
| `ERROR` (`error`), grey | The world cannot draw the frame. The log has the reason |

### The console

The console is a row of buttons beside the cellar (`/cmcam controls`). To press
a button, punch it or right-click it. `/cm <action>` does the same from the chat.

| Button | Event sent to sim-ctl |
|---|---|
| `fans-on`, `fans-auto`, `fans-off` | `purge-fans` with `action` `on`, `auto` or `off`: the hand-off-auto switch at the starters of the purge fans. The BACnet command points do not change |
| `co2-release` | `co2-release` at FV-102, high, for 30 minutes. Not sent while FV-102 leaks, because releases add up and no event ends one |
| `spunding-fault`, `spunding-clear` | `spunding-fault` at FV-102: its spunding valve holds 30 psig, then clears |
| `utility-open`, `utility-close` | `utility-breaker` `open` or `close` |
| `View` | Switches between the truth and the operator view (`/cmview`) |

Each event carries `source: luanti:<player>`. The mod writes each press, with the
player and sim-ctl's answer, to `cm_world_controls.log` in the world directory.
The mod refuses an action that is not on the console and logs the refusal there
too. The status file keeps the last 50 presses. sim-ctl validates each event as
it does for `plantevent`. Each action has a 3-second cooldown.

### What the world shows

| cm-viz | In the world |
|---|---|
| CO₂ layer | A see-through layer of tinted blocks. Its height comes from the sensed ppm and its color from the tier |
| The HMI's layer, when it disagrees (offline harness only) | A ring of blue lamps on the walls at the height the HMI shows |
| CO₂ sensors, purge fans | Lamps in tier colors with labels. A rotor that turns only while the fan really runs |
| Vessels | Glass shells with fill columns colored by temperature. Lamps for the PSV, spunding and glycol. Vent plumes for leaks and PSV lifts |
| Power | A one-line diagram you can walk on. Conductors turn grey on a dead bus, and chevrons move with the flow |
| Topology | A terrace per Purdue level, a platform per VLAN, a tower per host, and cables on trays from each router or firewall. It is the full variant: the hosts that `lite` does not have are marked `(full only)` |
| Operator view (`/cmview operator`, offline harness only) | What the HMI shows: its sensors, gas layer, fans, vessel temperatures, pressures and valves. FV fill is unknown |

In the range, cm-viz does not get the HMI's values yet
([viz/README.md](../viz/README.md)). The world then refuses the operator view,
because it would show the truth under another name. The two pictures below are from
the offline harness.

| Truth | Operator view, same moment |
|---|---|
| ![Truth during co2-attack](../spikes/luanti-world/evidence/turnkey/cellar-truth.png) | ![Operator view during co2-attack](../spikes/luanti-world/evidence/turnkey/cellar-operator-view.png) |

![Topology city](../spikes/luanti-world/evidence/turnkey/topology.png)

### Access

- A new name logs in with the join password (`default_password` with
  `disallow_empty_password`). Luanti does not ask for a new password. The join
  password stays the password of that name until the player changes it inside
  (Esc, Change Password). Until then, anyone with the join password can log in
  under that name. The world tells each player this when they join.
- A new join password (`up --password`) is only for new names. A name that joined
  before keeps its password. To lock everyone out, run `reset`.
- The admin (`--admin`) does not use the join password. The mod sets the
  admin's own password (`CM_ADMIN_PASSWORD`) at every start, so a guest cannot
  take the admin's name, even before the admin first joins. The image refuses to
  start with an admin and a join password but no admin password. When another name
  becomes the admin, the last one is a normal player again, and the new one gets a
  new password.
- No one can dig or build: the world is protected except for players with the
  `server` privilege.
- The console needs `cm_control`. With `--control everyone`, each player gets it
  on joining. With `--control privileged`, a player types
  `/cmunlock <word>` with the console word. That gives `cm_control` until the
  player leaves. A wrong word waits 5 seconds and goes in the log. Because the
  grant ends with the session, someone who logs in under another player's name
  does not get that player's console. The admin can also
  `/grant <name> cm_control`, which also lasts until that player leaves.
- `/cmview` and the View button change the view for everyone, so they also need
  `cm_control`.
- minimega's tunnels listen on every address of the phenix host. So anyone who can
  reach the host's ports 50000 to 64999 can post events without the world. When a
  firewall opens only UDP 30000, the console is the one path to the event API from
  outside, and by default each player can use it. Use `--control privileged` there.

## Files

| Path | What it is |
|---|---|
| `GUIDE.md` | The guide for operators and players: start the server, install Luanti, and join |
| `cm-luanti.sh` | The launcher on the phenix host |
| `Dockerfile`, `container/entrypoint.sh` | The image: linuxserver.io's Luanti 5.18 server (pinned by digest) and the game. The entry point writes the settings from `CM_*` variables and runs the server as an unprivileged user |
| `game/cherrymountain/` | The game: `cm_world` (the plant, the console, the feeds, the HUD, the tour) and `cm_player` (the player model) |
| `harness.py` | cm-viz's offline harness, and an event API that validates like sim-ctl's and hands the event to the federation's thread. For work without a range |
| `container/licenses/` | The licenses of what the image redistributes |
| `tools/smoke_test.py`, `tools/smoke_probe.lua` | The headless test: no client, no display. The probe is a mod that looks at the world from the inside |
| `tools/fake_phenix.py` | A stand-in for the two phenix API calls, for the smoke test. Its answers have the fields of the range's phenix |
| `tools/make_media.py` | Writes the textures and the player model with no library |
| `tools/topo_gen.py` | Writes `topology.json` from the phenix topology modules |
| `tools/run_live.sh`, `tools/shoot_tour.sh`, `confs/` | A local session under Xvfb that takes screenshots on a tour |

The [Luanti workflow](../.github/workflows/luanti.yml) builds the image and runs
the smoke test on each pull request that touches `luanti/`, `sim/` or `viz/`. A
push to `main`, or a manual run, publishes the tested image to GHCR.

## Develop without a range

```shell
python3 -m venv .venv && .venv/bin/pip install -e sim -e 'viz[local]'

# cm-viz and an event API on 8090 and 8081, with the co2-attack scenario at 5x
.venv/bin/python luanti/harness.py --helics topology/plant/generated/full/helics.json --scenario co2-attack --speed 5

# The server from a local build, reading the harness (no phenix)
docker build -t cm-luanti:dev luanti
docker run --rm --network host -e CM_PASSWORD=dev -v cm-luanti-dev:/data cm-luanti:dev

# The smoke test (the image, or luantiserver on PATH)
.venv/bin/python luanti/tools/smoke_test.py --engine image --image cm-luanti:dev
.venv/bin/python luanti/tools/smoke_test.py --engine local
```

The smoke test has no client, so it does not see what a player sees. After a change
to the scenes, the HUD or the tour, join with a client and look. Wait a minute
before you join: a label or a lamp that the engine unloads is gone only then.

Join the local server at `127.0.0.1`, port 30000, with the password `dev`.

After a change to `tools/make_media.py` or to the topology modules, write the
generated files again:

```shell
python3 luanti/tools/make_media.py
.venv/bin/python luanti/tools/topo_gen.py topology/phenix-configs/topology-{core,soc,remote-access}.yml \
    --out luanti/game/cherrymountain/mods/cm_world/topology.json
```

The [spike](../spikes/luanti-world/README.md) has the first runs, the findings
and the evidence.

## Known gaps

- The world has not run against a booted `lite` or `full` yet. On 2026-12-28 it
  ran through a real phenix and minimega (branch `brew`, one host) with the offline
  harness in a VM named `sim-ctl`: a client joined over the network, the console's
  event reached the VM, and the world followed two restarts of the experiment.
- The current clients (5.18.1), and the ones for Windows, macOS and Android, were
  not tried. The clients 5.6.1 and 5.10.0 for Linux were.
- The console's `fans-*` and `spunding-*` need a `cm-sim` image that has the two
  events. An older one refuses them, and the chat says so.
- The operator view and the ring of blue lamps have data only in the offline
  harness.
- The `ci` variant has no cm-viz or event API, so the world needs `lite` or
  `full`.
- One world shows one site. For a site of the fleet, give `--experiment` and
  `--vm`. The topology is always the full single-site range, and a button for a part
  that the site does not have gets an error.
- `up` finds the experiment once. After a change from `lite` to `full`, run `up`
  again.
- On a phenix cluster, a tunnel can be on another host than the headnode. The world
  connects to the host that phenix names, but this was not tested.
- Every player sees the same view. `/cmview` switches it for everyone.
- The topology is static. Live link or alert state needs a new source.
- No tool updates the pinned base image. When Luanti has a security release, move
  the digest in `Dockerfile` by hand. Luanti had such releases in 2026, for example
  5.15.2.
