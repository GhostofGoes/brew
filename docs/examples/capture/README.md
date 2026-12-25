# Capture scripts for the Examples section

These scripts take the screenshots in [the Examples section of the
README](../../../README.md#examples). Every picture is real software showing the
range's real files; the scripts draw nothing. What is staged is data, and each
caption in the README says which.

| File | What it does |
|---|---|
| `capture_all.sh` | Runs everything below in order and writes the PNGs to `docs/examples/` |
| `viz_shots.py` | cm-viz: runs the offline federation (`LocalSource`), plays a viz scenario, serves the real page, and has headless Chromium take the picture once a condition on the frame holds |
| `fuxa_snapshot.py` | Runs the offline federation to a moment of a scenario and writes the values the stand-in plant serves (see the file's header for which values come from where, including the bottling line's staged PLC outputs) |
| `fuxa_plant.mjs`, `fuxa_s7.cjs` | The stand-in plant: OPC UA (plc-brewhouse), Modbus TCP (plc-cellar, plc-utilities, plc-power), S7 (plc-packaging), and BACnet servers on loopback that serve a snapshot. With `--live-batch` the brewhouse handshake is the tests' port of plc-brewhouse's program (`topology/fuxa/tests/brewhouse_sim.mjs`) |
| `fuxa_prep.py` | Copies a generated FUXA project with only the device addresses changed to the loopback ones |
| `fuxa_run.sh` | Starts the plant and a real FUXA 1.3.6 server, then runs the range's own `cm-fuxa-provision.sh` (admin password, operator account, project import) |
| `fuxa_shots.cjs` | Playwright: opens FUXA views (optionally with the alarm list or the sign-in dialog open) and takes the picture |
| `hmi_kiosk.sh` | Runs the range's own `cm-kiosk` with Chromium in kiosk mode on an Xvfb display of 1440x900 and takes the display |
| `shrink_pngs.py` | Saves the FUXA and HMI pictures with a 256-color palette (about a third of the bytes; needs Pillow) |

## Where the values come from

- **cm-viz** runs the real federates in one process (`cherrymountain_sim.local`, no
  HELICS) and plays one of the scenarios of `viz/cherrymountain_viz/scenarios.py`.
  The weather is the simulation's synthetic Denver year, because the TMY3 file is not
  on the machine that took the pictures.
- **FUXA** is a real server with the unchanged `topology/fuxa/full/*-project.json` (only the
  devices' addresses were changed to loopback) and the range's own
  `cm-fuxa-provision.sh`. Behind it a stand-in plant serves values over OPC UA,
  Modbus TCP, S7, and BACnet/IP in place of the PLCs and building controllers. Every
  tag the I/O map ties to a federate value shows that value from the offline
  simulation. The fermentation profile is something the PLC computes, so it is staged
  from the offline cellar's state: the profile is on for all four fermenters; a
  fermenter's stage is 0 when its extract is under 0.5 °P, 1 at 5 °P or more, 3 under
  5 °P with the side temperature under 60 °F, and 2 otherwise. Its side and cone
  setpoints (the PLC writes one value to both with the profile on) follow the
  function block `FermentProfile` in `plc-cellar-plant.st` for the beer's side
  temperature: the beer plus 1 °F for stage 0 (empty); the lesser of the stage's
  temperature (66 °F for stage 1, 70 °F for stage 2) and the beer plus 1 °F for
  stages 1 and 2; and the greater of 34 °F and the beer less 1.5 °F for stage 3,
  limited to 20 to 90 °F. **The crash value is an approximation.** The PLC's crash
  setpoint is a curve that starts at the beer's temperature when the crash begins and
  falls toward the 28 °F glycol by 25 % of what is left each hour, never under the
  34 °F crash setpoint, so its value at one moment depends on how long the crash has
  lasted, which a still picture cannot show; likewise a setpoint in stage 1 or 2 stays
  where it rose to when the beer cools, and a fill follows the wort down. The bright
  tanks' setpoints are the targets of the offline cellar's built-in operator, and the
  other setpoints are the numbers the PLC programs start with. A high, high-high, or
  state alarm bit is 1 when the simulated value is past its limit in `alarms.json`, or
  past the setpoint that is its limit
  (the PLC's on-delay is not applied; a jam alarm stays 0 while the line is Stopped
  or Aborted, and the low-bowl and line-held alarms also while it waits for beer, as in
  the PLC). Low and deviation alarms, and everything else a PLC program would compute
  (batch state, the CIP step, entry permits, the power PLC's schedule bits), read 0.
  Three results are staged from the PLC programs' formulas: the kettle's boiling point
  (`BH.KTL.TB01.PV`), from the air pressure; each bright tank's head pressure at
  equilibrium (`CEL.BBTnnn.PT01.SP`), from its two setpoints; and the load shed of an
  outage (`PWR.DMD.XS02.SHED` with the boiler, packaging, and RTU-1 feeders held
  open), which is on while the utility is lost. The CO₂ supply's latched shutoff
  (`UTL.CO2.XS02.SHUTOFF`) is staged by plc-utilities' rule for one moment: it is 1
  while the shutoff relay input (`UTL.CO2.XS01.CO2_OK`) is 0. The CIP's "held: return
  flow or route lost" (`UTL.CIP.XA01.PV`) is listed in the snapshot at 0, because no
  wash runs; it would read 0 without that, and the entry only makes it explicit.
- **The bottling line** is also something the PLC computes (`plc-packaging.st`), so
  `fuxa_snapshot.py` applies the program's rules to the machines' values at the one
  moment of the snapshot. The line's state and mode are the filler's. The line's run
  bit is 1 unless that state is 2 (Stopped) or 9 (Aborted). It waits for beer while it
  runs, BBT-202's low-level switch is made, and the filler's bowl is low. The line's
  counts are the shift's (the PLC adds up, wrap-safe, the filler's processed bottles and
  the five machines' rejects since the shift began): the bottle count is the filler's, and the
  reject count is the sum of the rinser's, filler's, coder's, labeler's, and packer's
  (the keg line is not in it). The packaging federate's `shift_bottles` is the packer's
  good bottles, not the filler's processed count, so it is not staged; the machines'
  counters start at 0 with the offline run and the line runs only in its shift, so
  they already are the shift's counts (the script stops if `shift_bottles` and the
  packer's total differ, which would mean bottles were packed before the shift). The stop reason is the number
  of the first machine, in line order, that is jammed or Held (1 rinser, 2 filler,
  3 coder, 4 labeler, 5 packer, 6 keg line), else 0. The shift OEE is the filler's
  speed over the line's speed setpoint (at most 1) times the share of the shift's
  processed bottles that are good (1 while none are counted), in percent to 0.1. A conveyor runs when the machine it
  feeds is Executing and its jam eye is clear, and the filler's product valve is open
  while the filler Executes, with the bowl at the air's 12.1 psia otherwise; these
  replace the simulation's own values, which do not follow the machines. The keg
  washer's heater is off while the keg line is Stopped or Aborted, and otherwise on
  under 165 °F and off from 175 °F; between the two the PLC keeps its last state,
  which one moment cannot show, so that value stays the simulation's. The line's mode
  command is 1 (production), where the program starts it. What this simplifies: the
  speed is one reading, and the PLC sees it every scan; the PLC's `REAL` to integer
  step may truncate where this rounds, so the OEE can differ by 0.1 %; and the
  line-held alarm (10-minute on-delay) is on whenever the line is Held and does not
  wait for beer.
- **The cellar's transfer, entry, and CO₂ bits** are staged the same way
  (`fuxa_snapshot.py`, header): the transfer is active when its pump runs and the CIP
  permit is its opposite; a vessel is empty when its density meter or its level reads
  none and its head is vented; no entry permit is set, so every empty vessel may be
  cleaned; which fermenter may take wort, and the reasons beside the knockout, the
  transfer, and the dry hop, follow from the same values and the panels' switches; and
  the carbonation inhibit follows the gas relay (open means inhibited). The copies
  of these that plc-utilities reads from plc-cellar take the same values.
- **The brew** is not staged. The Brewhouse and Batch pictures of `baseline-brew-day`
  and the brewhouse HMI station come from a run with `fuxa_run.sh up ... live`. The
  plant's values are those of 11:00, and the batch engine takes the tests' port of the
  brewhouse PLC (`topology/fuxa/tests/brewhouse_sim.mjs`) through its phases against
  them, so the phase bar, the batch counters, and the Batch view are live and the vessel
  values are not that brew's. The engine waits 8 s before each command, so the first
  phase, MILL, takes about half a minute. The stand-in PLC makes the second, HLT_HEAT,
  60 s long and the others 4 s, so the pictures show a phase that runs. The batch
  engine passes the strike liquor in liters as the MASH_IN phase's parameter
  (`BH.BATCH.XC03.PARAM`, 1310 while phase 3 runs, for the default recipe), and
  plc-brewhouse fills the mash tun to a level computed from it (554, or 55.4 %). Neither
  is staged: the pictures are taken in HLT_HEAT, before MASH_IN, and the stand-in
  serves the plant's mash tun level (42.5 %), which no phase moves.
- Unless a caption says otherwise the plant is at 11:00:30 on its first Wednesday
  (simulated time) with nothing injected; the packaging pictures are from 08:00, when
  the line has beer to fill. A trend holds only what FUXA stored since it started,
  a few seconds to a few minutes, not an hour. The FUXA and HMI pictures are saved with a
  256-color palette to keep the files small (the 17 FUXA pictures go from 3.3 MB to
  1.1 MB). A color that fills an area keeps its exact value, and at most 0.07 % of a
  picture's pixels change visibly, on the edges of text and shapes.

## Needs

- Python 3.12 with the repository's test dependencies (pydantic, websockets,
  opendssdirect, so that `viz` and `sim` import; the viz and sim `pyproject.toml`
  files list them). Put that environment's `bin` first on `PATH`, or set `PYTHON`.
- Node 24 and the `playwright` package with its Chromium (`NODE_PATH` must find it).
- A FUXA 1.3.6 checkout with its `node_modules` (the `server/` directory of
  `frangoteam/FUXA` at the commit `images/cm-fuxa.yml` pins, after `npm install`;
  `npm ci` refuses the lockfile of that release).
  Set `FUXA_SERVER` to that `server/` directory.
- A directory with the two driver packages FUXA loads on demand. Set `FUXA_PKG`:

  ```shell
  mkdir -p /path/to/pkg && cd /path/to/pkg
  echo '{"name":"fuxa-plugin-runtime","private":true,"version":"1.0.0"}' > package.json
  npm install node-bacnet@0.2.4 node-snap7@1.0.9
  ```

- `Xvfb` and ImageMagick's `import` (the HMI pictures), Pillow (`shrink_pngs.py`; set
  `SHRINK_PYTHON` if `PYTHON` has none), and permission to bind port 102 (the S7
  server; root does).
- The viz capture needs no FUXA. The FUXA and HMI captures show nothing of cm-viz, but
  `fuxa_snapshot.py` imports the `viz` and `sim` packages to run the simulation.

## Run

```shell
export FUXA_SERVER=/path/to/FUXA/server FUXA_PKG=/path/to/pkg
docs/examples/capture/capture_all.sh            # all four groups
docs/examples/capture/capture_all.sh viz        # or one: viz, fuxa, hmi, brand
```

Environment: `OUT` (where the PNGs go; default `docs/examples/`), `WORK` (scratch;
default `/tmp/cm-examples`), `CM_ROOT` (the repository root;
default found from this file), `PYTHON`, `XDISPLAY` (default 98), and
`REMAKE_SNAPSHOTS=1` to run the simulation again (snapshots are kept in
`$WORK/snapshots/`). The whole set takes about 23 minutes: about seven for the
simulation to 11:00 of the plant's day (six snapshots) and cm-viz's scenes, and the rest
for the starts of FUXA and the time its views need.

## What the pieces assume

- FUXA runs in secure mode, as in the range. The views are the generated
  `topology/fuxa/full/*-project.json` files, unchanged but for the device addresses.
- The BACnet driver of FUXA binds to a non-loopback address of the host and the
  `node-bacnet` server drops requests from `127.0.0.1`, so `fuxa_run.sh` uses the
  host's own address (`CM_BACNET_IFACE` overrides the one it finds) and the stand-in
  BACnet devices listen on `127.0.0.2`, `127.0.0.3`, and so on.
- `node-snap7`'s server crashes when it shares a process with the others, so
  `fuxa_s7.cjs` is a process of its own. It answers each request itself, and a value that
  FUXA writes is kept until the next snapshot and is in `/status`, as with the others.
- Headless Chromium draws the 3D scenes with SwiftShader (software WebGL); the
  footer of each cm-viz picture names the renderer.
