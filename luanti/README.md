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
`cm-luanti.sh join` prints the card again. Clients from Luanti 5.6 to 5.18
were tested.

| Command | What it does |
|---|---|
| `up [options]` | Starts or restarts the server, waits for the first frame, and prints the card |
| `join` | Prints the card again |
| `status` | Shows the container, the frame and sim time the world has, the player count, and recent joins and console actions |
| `logs` | Follows the server log |
| `down` | Stops the server. The accounts and the console's log stay in the `cm-luanti` volume |
| `reset` | Stops the server and deletes its data: every account and the saved password |

| Option of `up` | Environment | Default |
|---|---|---|
| `--experiment NAME` | `CM_EXPERIMENT` | The running `cherrymountain-brewery` or `cherrymountain-lite` |
| `--password WORD` | `CM_PASSWORD` | The saved one, or a new random one |
| `--port N` | `CM_PORT` | 30000 (UDP) |
| `--address HOST` | `CM_ADDRESS` | This host's IPv4 addresses, for the card only |
| `--control WHO` | `CM_CONTROL` | `everyone`. `privileged` limits the console to players with `cm_control` and makes a console word |
| `--admin NAME` | `CM_ADMIN` | None. That player name gets every privilege and a password of its own |
| | `CM_ADMIN_PASSWORD` | The saved one, or a new random one (with `--admin`) |
| | `CM_CONTROL_PASSWORD` | The saved console word, or a new random one (with `--control privileged`) |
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
and player model. Coworkers need the Luanti client. The downloads page has
installers that work offline.

## How it works

```mermaid
flowchart LR
  P["phenix API<br/>/vms/sim-ctl/forwards"] -- "host ports of 8090 and 8080" --> W
  V["cm-viz on sim-ctl<br/>/frame.json"] -- "autotunnel" --> W["cm-luanti<br/>(Luanti server, cm_world mod)"]
  W -- "POST /api/v1/events" --> E["sim-ctl event API"]
  W -- "UDP 30000" --> C["Luanti clients<br/>(white cell, guests)"]
```

Text alternative: the server runs on the phenix host's network. The `cm_world`
mod asks phenix for sim-ctl's forwards. The forwards map sim-ctl's ports 8090
(cm-viz) and 8080 (the event API) to random host ports. The mod reads cm-viz's
`/frame.json` twice a second and redraws what changed. A console button posts
an event to the event API. Players connect to the server over UDP.

The forwarded ports change when sim-ctl restarts. When the feed stops for 5
seconds, the mod asks phenix again and follows the new port. Meanwhile, the HUD
shows "Waiting for cm-viz".

### The console

The console is a row of buttons beside the cellar (`/cmcam controls`). To press
a button, punch it or right-click it. `/cm <action>` does the same from the chat.

| Button | Event sent to sim-ctl |
|---|---|
| `fans-on`, `fans-auto`, `fans-off` | `purge-fans` with `action` `on`, `auto` or `off`: the hand-off-auto switch of the purge fans |
| `co2-release` | `co2-release` at FV-102, high, for 30 minutes |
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
| The HMI's layer, when it disagrees | A ring of blue lamps on the walls at the height the HMI shows |
| CO₂ sensors, purge fans | Lamps in tier colors with labels. A rotor that turns only while the fan really runs |
| Vessels | Glass shells with fill columns colored by temperature. Lamps for the PSV, spunding and glycol. Vent plumes for leaks and PSV lifts |
| Power | A one-line diagram you can walk on. Conductors turn grey on a dead bus, and chevrons move with the flow |
| Topology | A terrace per Purdue level, a platform per VLAN, a tower per host, and cables on trays from each router or firewall |
| Operator view (`/cmview operator`) | What the HMI shows: its sensors, gas layer, fans, vessel temperatures, pressures and valves. FV fill is unknown |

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
- The admin (`--admin`) does not use the join password. The mod sets the
  admin's own password (`CM_ADMIN_PASSWORD`) at every start, so a guest cannot
  take the admin's name, even before the admin first joins. The image refuses to
  start with an admin and a join password but no admin password.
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
- Anyone who can reach the phenix host can reach the event API without the
  world. The world adds no new path to the plant.

## Files

| Path | What it is |
|---|---|
| `GUIDE.md` | The guide for operators and players: start the server, install Luanti, and join |
| `cm-luanti.sh` | The launcher on the phenix host |
| `Dockerfile`, `container/entrypoint.sh` | The image: linuxserver.io's Luanti 5.18 server (pinned by digest) and the game. The entry point writes the settings from `CM_*` variables and runs the server as an unprivileged user |
| `game/cherrymountain/` | The game: `cm_world` (the plant, the console, the feeds, the HUD, the tour) and `cm_player` (the player model) |
| `harness.py` | cm-viz's offline harness, and an event API that validates like sim-ctl's and hands the event to the federation's thread. For work without a range |
| `tools/smoke_test.py` | The headless test: no client, no display |
| `tools/fake_phenix.py` | A stand-in for the two phenix API calls, for the smoke test |
| `tools/make_media.py` | Writes the textures and the player model with no library |
| `tools/topo_gen.py` | Writes `topology.json` from the phenix topology modules |
| `tools/run_live.sh`, `tools/shoot_tour.sh`, `confs/` | A local session under Xvfb that takes screenshots on a tour |

The [Luanti workflow](../.github/workflows/luanti.yml) builds the image and runs
the smoke test on each pull request that touches `luanti/`, `sim/` or `viz/`. A
push to `main`, or a manual run, publishes the tested image to GHCR.

## Develop without a range

```shell
python3 -m venv .venv && .venv/bin/pip install -e sim -e 'viz[local]'

# cm-viz and an event API on 8090 and 8080, with the co2-attack scenario at 5x
.venv/bin/python luanti/harness.py --helics topology/plant/generated/full/helics.json --scenario co2-attack --speed 5

# The server from a local build, reading the harness (no phenix)
docker build -t cm-luanti:dev luanti
docker run --rm --network host -e CM_PASSWORD=dev -v cm-luanti-dev:/data cm-luanti:dev

# The smoke test (the image, or luantiserver on PATH)
.venv/bin/python luanti/tools/smoke_test.py --engine image --image cm-luanti:dev
.venv/bin/python luanti/tools/smoke_test.py --engine local
```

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

- The world was tested against the offline harness and a fake phenix. It has
  not run against a real experiment yet.
- The `ci` variant has no cm-viz or event API, so the world needs `lite` or
  `full`.
- Every player sees the same view. `/cmview` switches it for everyone.
- The topology is static. Live link or alert state needs a new source.
