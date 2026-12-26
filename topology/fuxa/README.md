# FUXA projects

`build_project.py` builds every FUXA project of the range from plantgen's tag
lists and alarm list. This file describes the ci project first, then
[the full and lite projects](#the-full-and-lite-projects),
[the projects of the sites](#the-projects-of-the-sites) of the fleet, the
[process graphics](#the-process-graphics) every project has, and the
[brewhouse batch engine](#the-brewhouse-batch-engine) on scada-fuxa.

| File | What it is |
|---|---|
| `build_project.py` | Builds a project: devices, tags, alarms, the generated points tables, the Batch view, the layout |
| `hmi_base.py` | What the builder and the graphics share: ids, the brand's colors, the plantgen records, the plain view builder |
| `hmi_kit.py` | The drawing kit of the process graphics: vessels, scales, flags, pumps, pipes, trends |
| `hmi_views.py` | The screens, laid out with the kit |
| `batch_engine.js` | The brewhouse batch engine (a FUXA server script) |

## The ci project

`scada-fuxa-project.json` is the project that `cm-fuxa-provision` POSTs to
FUXA's `/api/project` on scada-fuxa ([DESIGN.md
12.2](../../docs/DESIGN.md#122-fuxa-two-instances)). It is generated; do not edit it by
hand.

```shell
python3 -I build_project.py          # rewrite scada-fuxa-project.json
python3 -I build_project.py --check  # fail if it is stale
```

The builder reads `topology/plant/generated/ci/fuxa/scada-fuxa-tags.json` and
`topology/plant/generated/ci/alarms.json`, so tag IDs, addresses, and alarm texts always
come from `plant.yaml`. After a change, run plantgen, then `build_project.py`,
then `sync.py` (it copies the project into `topology/phenix-injects/fuxa/`).

## Contents

- **Device `plc-cellar`:** Modbus TCP to `10.20.10.12`, unit 1, polled every
  second, with the 61 generated tags. Addresses are 1-based, as FUXA expects
  (it subtracts 1), and analog values use FUXA's `divisor` (raw / 100).
  `socketReuse` makes a write wait for the poll, because OpenPLC's Modbus server
  loses one of two requests that arrive together.
- **View `Cellar`:** the [Cellar graphic](#the-process-graphics) with the four
  fermenters: side and cone temperature and their setpoints (writable), the
  glycol jackets, head pressure and the spunding valve, extract, a flag for
  each of the five alarm bits, and two trends. The bright tanks, the transfer,
  and the fermentation profile are drawn only where the plant has them (full
  and lite). Pressures are absolute (psia), as stored in the PLC.
- **Alarms:** one FUXA alarm per PLC alarm bit (20 in ci). It is active while the
  bit is 1. The PLC applies the on-delay, so FUXA's own delay is 0. The severity
  comes from `fuxa_severity` in `alarms.json`.
- **DAQ:** PV tags store to FUXA's built-in SQLite (no historian in ci), which
  is also where a trend gets the hour before the view was opened.

## The full and lite projects

`build_project.py --all` also writes `full/` and `lite/`: one project for
scada-fuxa and one for bas-fuxa. The cherrymountain app builds the same
projects at pre-start, so these files are for review and for the `--check`.

- **Devices.** One per PLC, by its northbound plugin: Modbus TCP (plc-cellar,
  plc-utilities, plc-power), OPC UA (plc-brewhouse, node ids `ns=2;s=<tag>`),
  and S7 (plc-packaging, `DB<n>.DBW<byte>` and `DB<n>.DBX<byte>.<bit>`), plus
  one BACnet client device for the building controllers.
- **Scaling.** FUXA applies `divisor` in its Modbus driver only. OPC UA and S7
  tags carry the same factor as a linear `scale` (`rawHigh` = the factor),
  which every driver applies on reads and inverts on writes. BACnet values
  are engineering values already.
- **DAQ.** The analog PV tags, what a trend draws, and the packaging counts
  (`PACKML.PROCESSED` and `PACKML.DEFECTIVE`), which the historian's three-year
  `records` bucket copies ([DESIGN.md
  12.4](../../docs/DESIGN.md#124-historian-and-engineering-workstation)).
- **Views.** The [process graphics](#the-process-graphics) first (Overview,
  Brewhouse, Cellar, Packaging, Utilities, Power, and Cellar CO2 on
  scada-fuxa; Building on bas-fuxa), the Batch view after Brewhouse, then a
  generated table per device: Brewhouse points, Cellar points, Packaging
  points, Utilities points, Power points, and Cellar CO2 points on scada-fuxa;
  Building points on bas-fuxa. In a table each row is a label and a value or
  lamp. A table is at most three columns across (1,240 px) and thirty rows
  down, so it fits an HMI station's 1440x900 screen beside the menu; a device
  with more tags (Cellar points) continues in a second band below, which the
  page scrolls to.
  A tag the operator may write (`access: read-write` in the plantgen tag
  list) also has an input box in its table: a number in the tag's range, or 1
  and 0 for a bit. The graphics have a box or a button for what an operator
  changes most (setpoints, the line's and the CIP skid's commands, the CO2
  shutoff reset); the tables have every writable tag, which is how an
  operator sets an entry permit (`CEL.ENTRY.HS0n.ENTRY` on Cellar points,
  `BH.ENTRY.HS0n.ENTRY` on Brewhouse points) or gives a phase command.
- **Who writes BACnet.** Only bas-fuxa. The BACnet tags of scada-fuxa are
  read-only (DESIGN.md 10.3), and so is the multi-state occupancy mode on
  bas-fuxa, because FUXA's driver writes analog and binary objects only.
- **Alarms.** The four plant priorities map to FUXA's four levels (critical
  to `highhigh`). Every level but the lowest must be acknowledged. A PLC alarm
  bit carries its own on-delay; an alarm FUXA evaluates on a BACnet value gets
  the rationalized on-delay as `timedelay`, and no deadband, because FUXA's alarms
  have none. (Its tags do, but a tag's deadband steps the displayed value and can hold
  the alarm back: [DESIGN.md 6.5](../../docs/DESIGN.md#65-alarm-philosophy-isa-182).)
- **Who may acknowledge.** Every alarm carries `permission: 2`, FUXA's Operator
  group: everyone sees the alarm, `operator` and `admin` can acknowledge it, and
  FUXA answers 401 to anyone else. Without it FUXA takes an acknowledgement from a
  client that never signed in.
- **Connection status.** FUXA's own `FUXA Server` device holds one tag per device
  (`<device> Connection Status`: 0 off, 3 late, 5 on), as FUXA's editor makes them.
  `cm-fuxa-provision` reads them to see that the runtime polls.

## The projects of the sites

`build_project.py --all` also writes `fleet/<code>/`: one project for each FUXA
host of each site of the fleet. A site is the plant with parts left out and with
its own hostnames ([plantgen README](../tools/plantgen/README.md#sites)).
`--check` covers these projects too.

```shell
python3 -I build_project.py --site fc                      # the SCADA host of one site
python3 -I build_project.py --site cs --host cs-bas-fuxa
```

| Site | FUXA hosts | Screens of the SCADA host |
|---|---|---|
| `fr` | `fr-scada-fuxa`, `fr-bas-fuxa` | The screens of the whole plant |
| `ep` | `ep-scada-fuxa`, `ep-bas-fuxa` | The screens of the whole plant |
| `cs` | `cs-scada-fuxa`, `cs-bas-fuxa` | No Power screen |
| `fc` | `fc-scada-fuxa` | No Packaging and no Power screen, and it has the Building screen |

The builder reads the plantgen output of the site
(`topology/plant/generated/fleet/<code>/`) and knows no hostname:

- **Hosts.** A FUXA host is a tag list in that directory. The default host is the
  first one that reads a PLC.
- **Devices.** A device is a PLC or the BACnet client by its type. Its points table
  takes its name from the area of its tags (`BH` gives "Brewhouse points").
- **Names in texts.** A caption or an alarm text that names a controller takes the
  name from `tags.json`: at `cs`, a caption says `cs-plc-cellar`. The room that the
  rooftop unit cools has its name from the description of its temperature: it is a
  tasting room at `ep`.
- **The site's name.** The header of every screen and the page title end with the short
  name of the site (`site_name` in its `tags.json`), so an operator with two sites open
  can tell them apart. The projects of a plant that is no site have the brewery's name
  only.
- **Where the beer goes.** The Overview and the Cellar screen show beer that flows out
  of a bright tank to packaging. `fc` has no packaging line. There the pipe goes to the
  taps, and it shows flow while the outlet valve of BBT-202 is open.
- **The batch engine** goes to the host that reads the state tag of the brewhouse
  PLC. It reads and writes tags of the brewhouse and the cellar PLC only, so a site
  without packaging or power runs the same script. The tests run two engine
  scenarios on the project of each site.
- **Screens.** They follow the tags of the host. A host that reads the brewhouse
  gets the Overview, with one panel for each area that its tags cover, and the
  screen of each of those areas. A host that reads the building controllers gets
  the Building screen.
- **`fc` has no building front end.** Its one SCADA host reads and writes every
  point of the building, so it has both sets of screens, and on its Overview a
  Building panel has the place of the Power panel. Its BACnet device has a
  `broadcastAddress`, as that of `bas-fuxa` has: the controllers are on the network
  of the SCADA host, and the site has no BBMD. plantgen sets the value (`fuxa_doc`
  in `render.py`).

A test walks every project and checks that each tag, view, chart, and device that
the project uses is in it.

The cherrymountain app builds the project of a site at pre-start, as it does for
the full and lite projects. Two things are not done:

- The comments in `batch_engine.js` say `scada-fuxa` and `plc-cellar` for every
  site. The script is in the full and lite projects too, so a change there changes
  those.
- The screens of `fc` show a CO2 sensor at the filler, and `fc` has no filler: the
  Cellar CO2 screen, the Building screen, the points tables, and the alarm list. Its
  building controller still has that point.

## The process graphics

`hmi_views.py` draws the screens an operator works from, with the kit in
`hmi_kit.py`. They follow the high-performance HMI practice of ISA-101.

**The hierarchy**

| Level | View | What it is for |
|---|---|---|
| 1 | Overview | The whole plant at a glance, product moving left to right: the brewhouse vessels, the fermenters and bright tanks, the line's state and OEE, the utilities on scales, the power one-line, the cellar's CO2, and two trends. Nothing to operate; a click on a panel opens its area |
| 2 | Brewhouse | The vessels as they stand, the phase of the batch across the top, steam along the bottom, the knockout to the cellar |
| 2 | Cellar | The four fermenters and two bright tanks, the racking line and transfer pump, setpoints, the profile's stage. Under them, a lamp for everything that keeps wort, beer, or a wash from a vessel, the fermenter selected for the knockout and for a dry hop, and the reason in words when an inlet is shut, the pump is not permitted, or a dose is refused |
| 2 | Packaging | The line from glass to cases with each machine's PackML state, the line's commands, the keg line |
| 2 | Utilities | Glycol, steam, air, CO2 supply, water, wastewater neutralization, and the CIP skid with its steps |
| 2 | Power | The one-line diagram: service, switchboard, PV, battery, feeders, transfer switch, generator, demand |
| 2 | Cellar CO2 | Where the CO2 comes from, what is read, and what the detection did: the supply and its shutoff valve, the cellar from above (a ring around a fermenter that is venting, a flag at a relief valve that lifted, each sensor on a bar cut at the three tiers, the purge fans), each tier with what its relay does and whether it happened, the other areas' sensors, and the last hour (read only) |
| 2 | Building (bas-fuxa) | The building as a plan: taproom and RTU-1, cold room, the brewhouse hood, and the cellar's plan and tiers as on Cellar CO2, here with the buttons for the purge fans and the horns and the trouble lamp of the detection panel |
| 3, 4 | Batch, `... points` | The batch's controls; every tag of a controller |

A screen is 1,240 by 820 px: an HMI station's 1440x900 display less the menu
and the header. `hmi-brewhouse` and `hmi-packaging` open the Brewhouse and
Packaging screens by name.

**The rules the kit keeps**

- **Gray is normal.** Equipment is gray on the brand's process-area gray. A
  screen with nothing wrong has no alarm color on it.
- **Alarm colors are only alarms.** The four reserved colors of
  `brand/tokens.json` appear only in a flag, and a flag is also a shape with
  the priority's number: 1 square (critical), 2 triangle (high), 3 inverted
  triangle (medium), 4 diamond (low). A flag stands beside the value its alarm
  watches and is hidden until the alarm is active; the alarm's text is its
  tooltip. Every alarm of a project has a flag on a graphic; the batch engine's
  five are in the Batch panel of Brewhouse. (The Batch view, a level 3 table, shows
  those five as plain red lamps too.)
- **Media have their own muted colors** (`MEDIA` in `hmi_kit.py`), used for
  what is in a vessel or a pipe and for nothing else.
- **Running is filled, stopped is hollow**, in one "live" blue. A fan that
  runs also turns, and a pipe with flow in it shows the flow moving.
- **A value comes with its range.** A measurement with limits is a scale: the
  normal band, each alarm limit of `alarms.json` as a mark, a pointer at the
  value, a hollow marker at the setpoint. A quantity (a level, a charge, a
  valve's opening) is a fill; a vessel's level fills the vessel's own shape.
  The band over the demand bar is a fill too: it goes up to the target that the
  operator set, as the limit of the demand alarm does, and a tick on it marks
  the design value.
  A CO2 reading is a bar cut into equal parts at the three tiers (5,000,
  15,000, 30,000 ppm), each part filling as the reading goes through it: on
  one straight scale to 30,000 ppm the first tier would be a sixth of the bar
  and a normal room a sliver.
- **A safety action is shown with its effect.** Each CO2 tier is a lamp, and
  under it is a lamp (or the fan itself) for each thing its relay does, read
  from the controller that does it: a tier that is lit over an effect that is
  not is what a failed or defeated interlock looks like.
- **A control is only on a writable tag.** `Canvas.entry` and `Canvas.button`
  stop the build for a tag that is not `read-write` in the plant model.
- **An input box, the tag's range, and the PLC's limits are one set of numbers.**
  `Canvas.entry` takes its limits from the tag's `range` in `plant.yaml` and has no
  argument for others, and `sim/tests/test_plc_setpoints.py` checks that the compiled
  PLC keeps a value at each end of that range and brings a value past an end back to it.
  A box never takes a value that the PLC would then replace.
- **A wrong tag name stops the build.** Every element is bound by tag name;
  only the Cellar asks whether the plant has the bright tanks.

**How the elements are written for FUXA 1.3.6.** All of them were run in a real
server against a stand-in plant ([docs/examples/capture](../../docs/examples/capture/README.md)).

| Element | FUXA item | Notes |
|---|---|---|
| Number | `svg-ext-value` | FUXA takes 0 fraction digits as "not set" and shows the tag's own rounding, so the kit asks for 1 digit on a scaled tag |
| Lamp | `svg-ext-gauge_semaphore` | One circle whose fill follows `ranges` |
| Valve, breaker, wire, jacket, a fermenter's contents, the ring around a venting vessel | `svg-ext-shapes-*` with `ranges` | Any SVG element whose id starts with `svg_`; a range sets its fill, or its stroke for a wire or a ring |
| Fill, pointer, setpoint marker, a part of a tier bar | `svg-ext-shapes-*` with a `moveByTags` action | FUXA moves the element between two positions as the tag goes from one value to another and holds it at the ends (which is what lets a tier bar be three fills side by side, one for each span). A fill moves behind a `<clipPath>` of the vessel's outline. (`svg-ext-gauge_progress` was not used: it draws an empty bar for a value above its range) |
| Alarm flag, a state's word | `svg-ext-shapes-*`, `hide: true`, with `show` and `hide` actions | A PLC alarm bit shows its flag at 1; an alarm FUXA evaluates shows it past the limit. A word is one hidden text per state |
| Fan blades | `svg-ext-shapes-g` with `clockwise` and `stop` | An unseen circle centers the group's box on the hub, which FUXA turns it about |
| Pipe with flow | `svg-ext-pipe` with `clockwise` and `hidecontent` | FUXA scrolls the dashes with a 20 ms timer per pipe at a fixed speed, so only pipes with a pump, valve, or flow meter behind them move |
| Input box, button | `svg-ext-html_input`, `svg-ext-html_button` | As in the points tables. An input box takes 0 fraction digits as "not set" too and then shows up to five decimals, which a narrow box cuts off, so the kit asks for 1 digit on a scaled tag |
| Trend | `svg-ext-html_chart` (`realtime1`, 60 minutes) and an entry of the project's `charts` | It loads what FUXA has stored, then follows live values, so every trended tag has `daq.enabled`. The legend is drawn by the kit; FUXA's own is off (`legendMode: follow` keeps the tooltip). FUXA still leaves room for its legend and two axis titles under the plot, so the kit makes the chart 57 px taller than its card |
| Dial | `svg-ext-html_bag` (donut) | Shift OEE only. It does not move to its value (`animationSpeed` 1): FUXA first makes a gauge of its own on the same canvas, red and at 1, and on a slow station that one drew last and stayed when the OEE was 0 |
| Link | `svg-ext-shapes-rect` with an `onpage` click event | A transparent rectangle over a panel |

To see a change, build the projects and run the capture scripts' FUXA
(`docs/examples/capture/fuxa_run.sh up scada <snapshot>`), then open a view.

## The brewhouse batch engine

The scada-fuxa project of `full` and `lite` (not ci, which has no brewhouse, and
not bas-fuxa) carries one server script, `cmBatchEngine`, from `batch_engine.js`,
and a **Batch** view after Brewhouse ([DESIGN.md
12.2](../../docs/DESIGN.md#122-fuxa-two-instances)). The script runs every second (its
interval is 0.5 s, because FUXA looks once a second and runs a script when *more* than
the interval has passed), and only an administrator can run it by hand
(`permission: 128`). It
sequences the ten phases of plc-brewhouse, one brew after another: set the
phase's setpoints and parameter, command Start, wait for Complete, command Reset,
go on to the next. The recipe's numbers (grain bill, mash steps, boil and
whirlpool minutes, temperatures) are read from `../recipes/fire-of-the-phenix.json`
by the builder and embedded in the script, so changing the recipe and running
`build_project.py` changes the brew; plantgen puts the same file into `helics.json`
for the simulation, so regenerate both. All batch state is in tags of FUXA's own
`FUXA Server` device (`BATCH.*`), which FUXA restores after a restart, so a FUXA
restart resumes the batch where it was; the Batch view shows those tags. FUXA writes
them to its disk every 5 s and not when it stops, so the engine sends a Start or a Reset
only when the step before it is 8 s old (`store_s`): what FUXA restores then never
trails the PLC by a phase. This costs about 16 s a phase. A button pressed in the last
seconds before FUXA stops can be lost with it, so look at the Status line after a
restart.

**Operator, on the Batch view** (the buttons write `BATCH.CMD`; the engine takes
the command and clears it):

- **Start** adds one brew to the queue. It starts when the brewhouse PLC is Idle,
  neither brewhouse vessel is in confined-space entry, and a fermenter is empty
  and ready for wort; otherwise the Status line says why and, after 10 s, the *Refused*
  alarm lights. The brew stays queued and starts when the cause clears.
- **Hold** is taken at the next safe point: at once between phases, or by
  commanding Hold of the running PLC phase (every phase output off; a timed step
  keeps the time it has served). A Hold pressed while the batch restarts is taken as
  soon as the phase runs. **Restart** continues from Held (after a restart of the
  PLC it runs the whole phase again: the time served is lost), and is refused
  while a vessel is in entry.
- **Abort** aborts the PLC phase, resets it, empties the queue, and ends the batch
  *Aborted* when the PLC is Idle (the simulation's brewer dumps what the vessels
  hold when the next brew mills). While the PLC does not take the command, or its link
  is down, the batch stays *Aborting* with the *PLC* alarm and the engine keeps trying.
  Abort also stops a phase someone started at the PLC by hand, which the Status line
  shows as one outside a batch. **Reset** acknowledges a Complete or Aborted batch, clears the queue
  and the engine's alarms, and resets the PLC. It does not touch a phase that runs or is
  held outside a batch (Abort does).

**Unattended.** The `start-batch` plantevent (SCORCH `baseline-brew-day`) reaches
the brewhouse federate, which counts a request at the panel
(`BH.BATCH.XI02.REQUESTS`, through rio-brewhouse and plc-brewhouse over OPC UA).
The engine queues every new count, writes the count it has taken to
`BH.BATCH.XC02.ACCEPTED` (the PLC copies it back to the panel's
`BH.BATCH.XI03.ACCEPTED`), and starts the brew when the brewhouse is ready, so a
request made while FUXA is down waits at the panel and is taken when it is back. A new
FUXA, with nothing restored, takes the accepted count from the PLC, so it does not brew
old requests again; only when the PLC is new as well does it take the panel's whole
count for new brews. A counter that shows 0 is the panel's restart only after 60 s
(`counter_zero_s`): a PLC or a RIO that has just started shows 0 until its first good
read.

The panel has a second counter for requests that were taken back before their brew
started (`BH.BATCH.XI04.WITHDRAWN`; the `withdraw-batch` event, which the end of
`baseline-brew-day` posts). The engine takes each new count off the queue once it has
stood for 6 s (`retry_s`), so that the requests are in the queue by then, and starts no
brew while it waits. A brew that has started is not touched. A new FUXA takes the count
as it stands, except when the PLC is new as well: then the withdrawn requests are among
those that it takes for new ones, so it counts them from 0. A counter that shows 0 is read
like the one of the requests.
Without a PLC the federate runs its own autopilot instead (`sim/README.md`).

**Fermenters.** A fermenter is free when its extract meter reads 0 and plc-cellar
reports it ready for wort (`CEL.KO.XSnn.READY`: cleaned, the CIP line off it, nobody
in it). A brew does not start without one. Knockout then reserves it, selects its
knockout inlet at plc-cellar (`CEL.KO.XC01.SEL`, the one tag the engine writes there),
and starts the phase once the limit switch says that the inlet is open. If the vessel
was lost since the start, or the inlet does not open, the batch waits in KNOCKOUT with
the *Nofv* alarm after 10 min and the wort stays in the kettle; the Status line says
which of the two it is, and the Cellar view says what keeps an inlet shut. While the
wort runs the engine writes the selection again when it is gone (a plc-cellar that
restarts has none) or when somebody changed it. There is one exception: when the
reserved fermenter may not take wort any more and the operator selects another that may,
and that was empty, the rest of the brew goes there. (`READY` is also on for a full
fermenter in its first days, which has no room.) A knockout that starts over, because
plc-brewhouse restarted in it, goes on in the fermenter that has the first part. The
selection is cleared after the phase and after an Abort, and one that an operator makes
outside a batch is left alone.

A brew day's two brews go into the same fermenter, which the view then
shows as full. A Reset between the brews keeps it reserved, and so does an Abort, except
of a knockout, which leaves an unknown amount in it.

**Faults.** A phase that does not complete in its timeout holds the PLC phase,
raises the *Timeout* alarm, and holds the batch. An outage does not use the timeout
up: the engine leaves out the time in which plc-power reports no 480 V service
(`PWR.DMD.XS08.SERVICE`) or load shed (`PWR.DMD.XS02.SHED`), so the limit moves by the
length of the outage and by no more. The Status line shows that time. It is added up over
the phase in `BATCH.DARK_S` and `BATCH.T_DARK`, which FUXA restores: a FUXA that restarts
in an outage also counts the time it was away. The engine counts in a hold and without the
link to plc-brewhouse too, because the PLC's phase can run on. While plc-power does not
answer, the power is what it last was. At 2 h without power in one phase (`dark_max_s`), in one outage or in
several, the same alarm holds the batch, with the reason "stood without power for too
long": mash or wort that stood for hours is for the brewer to judge, and a power signal
that somebody holds at "no power" does not turn the time limit off. A site without a power
PLC (`cs`, `fc`) gives the engine no signal of an outage, so there the limit does not move,
and the alarm's text does not name the power. Restart gives a held
phase a new clock. A PLC that does not
answer a command in 30 s, one that aborts or loses the phase, and a PLC link down for
60 s also hold the batch (*PLC* alarm). A phase that the PLC holds by itself (an entry permit for a vessel
it uses, or another client's Hold), also in the second in which it starts, holds the batch
too. The 60 s start when FUXA drops the PLC's values: at once when the
connection closes, but for a PLC or a network that goes silent only when the OPC UA
session times out, 40 to 60 s later, so that hold comes after about 100 to 120 s. A
script that fails three runs in a row raises the *Engine*
alarm. Every hold names its cause on the Status line, and Restart or Abort clears
it.

`tests/` runs the generated script under Node (22 or newer) against a stub of
FUXA's script API and a simulator of plc-brewhouse and of plc-cellar's knockout inlets:

```shell
python3 -m pytest topology/fuxa/tests         # from the repository root
```

`test_batch_engine.py` runs one scenario a test (an unattended brew, a double brew day,
Hold and Restart, Abort at every moment around a Start and while the PLC or its link
does not answer, a phase that never completes, outages of every length in a phase, no
fermenter at the start or at knockout, an inlet that stays shut, a plc-cellar or a
plc-brewhouse that restarts in a knockout, a knockout that the operator moves, refused
starts, an entry permit or another client's command around a Start,
a lost link, a PLC or FUXA restart, a panel counter that
restarts or shows 0, a request while FUXA is down, a failing script),
`test_batch_project.py` checks what the
builder writes, and
`test_brand.py` checks the frame and the process views against `brand/tokens.json`, and
`test_plc_port.py` holds the simulator's handshake to plc-brewhouse's compiled
program scan by scan (it needs strucpp and g++, as `sim/tests/st_engine.py` does,
and skips without them). `sim/tests/test_brewhouse_control_path.py` runs the script
against the compiled PLC and the federates.

## The brand on FUXA's screens

Both FUXA hosts wear the brewery's frame ([brand/README.md](../../brand/README.md)): the
header is ink with paper text, the brewery's name, and a 3 px ember stripe under it; the
menu is coal with paper text and the full mark (48 px) at its top; the tab has the
brewery's icon and the title "CherryMountain Brewery SCADA" (or "... BAS"; a site adds its
name, as in "CherryMountain Brewery SCADA - Fort Collins"); and the sign-in
dialog is a coal card with the mark above its title, ink fields, and an ember OK button.
The process views keep their gray background and their own colors, and the alarm levels keep
the reserved colors. Where each piece comes from:

| Piece | Mechanism | Source |
|---|---|---|
| Header and menu colors, the mark in the menu | `layout.header.bkcolor`/`fgcolor`/`height`, `layout.navigation.bkcolor`/`fgcolor`/`logo` (a URL), written by `build_layout` from `brand/tokens.json` roles (`header_bg`, `header_fg`, `menu_bg`, `menu_fg`) | `client/src/app/_models/hmi.ts` (`HeaderSettings`, `NavigationSettings`); the menu template `sidenav.component.html` shows `logo` in place of FUXA's title |
| The name in the header | A header item of type `label` with the name in `property.text`. FUXA reads `header.title` but its home template never shows it | `home.component.html` (`header-items-button`), `home.component.ts` `loadHeaderItems` |
| The ember stripe, the signed-in icon, the mark's row, the sign-in dialog | `layout.customStyles`, a CSS string FUXA adds to every page; `frame_css()` writes it with the token colors, and every rule starts at `.header`, `.sidenav-menu`, `.mat-mdc-dialog-container:has(app-login)`, or `app-login`, so no view takes one | `app.component.ts` `applyCustomCss`; the dialog is Angular Material 18's MDC dialog, themed by its own custom properties (`--mdc-dialog-container-color`, `--mdc-protected-button-container-color`) |
| The mark as a file | `brand/icon.svg`, injected to `/opt/fuxa/server/_images/Brand/icon.svg`; FUXA serves `_images` at `/_images` with no sign-in | `server/main.js` (`imagesFileDir`, `app.use('/_images', ...)`) |
| The tab icon | `brand/favicon.ico`, injected over `/opt/fuxa/client/dist/favicon.ico` | `client/dist/index.html` links `favicon.ico` |
| The page title | `66-fuxa-brand.sh` rewrites `<title>FUXA</title>` in `client/dist/index.html` from `FUXA_TITLE` (the app writes it from the host's role, with the site's name at a site; the ci slice's `fuxa.env` holds it). FUXA has no setting for it | `client/dist/index.html` at the pin |

Everything on the table that is a file comes from `brand/` through `sync.py`'s copies in
`topology/phenix-injects/brand/`; the cherrymountain app injects it (`brand.py`) and the ci topology
injects the same files. The builder reads the colors from that copy of `tokens.json` too,
because on a phenix host it runs with only `topology/`: after a change to
`brand/tokens.json`, run `sync.py` before the builder. `tests/test_brand.py` checks that the frame colors are the tokens,
that the CSS names only brand colors (and no alarm color), that every rule starts in the
frame, that no view paints a brand color, that the alarm levels keep their reserved colors,
and that the Batch view's buttons keep their own readable style.

Seen rendered, in a real FUXA 1.3.6 (the pinned commit, with the `node-opcua` and
`modbus-serial` drivers, `secureEnabled` on), through the real `cm-fuxa-provision.sh` on a
fresh user directory (seeded admin, operator account, project import), with `66-fuxa-brand.sh`
run on the client's `index.html`, the two files injected, and a fake PLC behind it: the
guest view, the sign-in dialog, the operator's Cellar, Batch, Brewhouse, Cellar points, and
Packaging views, three active alarms (high, medium, and message levels in their reserved
colors) with the alarm list open, the tab's icon and title as the server serves them, and no
request to anything outside FUXA. Pressing Start on the Batch view as the signed-in operator
started a batch (the engine ran MILL), which also settles the open question below about the
buttons with `secureEnabled` on.

## Checked against FUXA source

Checked against `frangoteam/FUXA` at `56f97035` (the v1.3.6 release), the commit the
`cm-fuxa` image pins:

- Project sections and how `setProject` stores them (`server/runtime/project`).
- Modbus tag fields, memory areas, and the 1-based `address`
  (`server/runtime/devices/modbus`). The Modbus TCP port is read from an
  `address:port` suffix and defaults to 502, so the `port` property is unused.
  With `socketReuse` set to `ReuseSerial` a poll and a write take the same lock, one
  for each address. FUXA found its PLCs again with it after a restart of the PLC, a cut
  of the link, a start before the PLC, and a new import of the project, but after a long
  cut later than without it ([DESIGN.md §12.2](../../docs/DESIGN.md#122-fuxa-two-instances)).
- Alarm records and their `ackmode` keys (`float`, `ackactive`, `ackpassive`),
  as the runtime compares them (`server/runtime/alarms`), and `timedelay` in
  seconds.
- Tag scaling: `divisor` is read by `server/runtime/devices/modbus` alone;
  `scale` with `mode: linear` by `device-utils.js` for every driver.
- The S7 address forms and types (`WORD`, `INT`, `BOOL`) in
  `server/runtime/devices/s7`, and what a 1 or 0 written to a bit becomes in
  the Modbus, OPC UA, S7, and BACnet drivers. The S7 driver reads a data block as bytes
  (`DBRead`) and writes a tag as one element of its type (`WriteMultiVars`), so good
  values on a view do not show that a write arrives.
- The BACnet driver writes `REAL` to analog objects and `ENUMERATED` to
  binary objects at priority 16, and a NULL to any other type.
- `POST /api/signin`, `POST /api/users` (body `{params: {...}}`, `info` a JSON
  string), and `POST /api/project`. This resolves the spike's body-shape
  question.
- `mysettings.json` lives in `<working dir>/_appdata/` and accepts
  `secureEnabled`, `secretCode`, `tokenExpiresIn`, `nodeRedEnabled`, and
  `swaggerEnabled`.
- Server scripts: the body is wrapped in `async function name () { try {...}
  catch (fuxaError) {...} }` (`server/runtime/scripts/msm.js`), so an error is
  logged and never stops the schedule; a scheduled script runs when more than
  `interval` seconds have passed, checked once a second, without waiting for the
  run before to end (`scripts/index.js`); `$getTag`, `$setTag`, and `$getTagId`
  are `devices.getTagValue`, `setTagValue`, and `getTagId`
  (`scripts/index.js`, `devices/index.js`).
- The `FuxaServer` device's tags: a tag with `daq.restored` reads null until FUXA
  has restored it, and one without starts at its `init` or 0
  (`devices/fuxaserver/index.js` `load`). The OPC UA driver turns a written value
  into an integer before applying the linear scale (`devices/opcua/index.js`
  `setValue`: `_toValue`, then `tagRawCalculator`), so the engine writes whole
  degrees, and so must an operator: 60.7 entered in a box becomes 60.0. An input box has
  no setting that refuses decimals, so the graphic and the points table say "whole
  degrees" beside those setpoints. The fix is upstream (scale first, then convert).
  A setpoint written over Modbus can land one count low (20.4 becomes 20.39), because
  that driver cuts the scaled value to an integer instead of rounding it
  ([FUXA issue 2877](https://github.com/frangoteam/FUXA/issues/2877)).
- Restored tags reach the disk late: `storage/sqlite/currentstorage.js` writes its
  queue every 5 s, and `close` does not write what is left.
- Alarm permissions: `runtime/alarms/index.js` (`setAlarmAck`) and `runtime/index.js`
  (`checkPermission`). On a 1.3.6 server with `permission: 2` on every alarm, a guest
  saw the alarms and got 401 for an acknowledgement; `operator` and `admin` got 200.
- Layout and brand: `NavigationSettings.logo` is the menu's image (`sidenav.component.ts`
  `setLayout` copies it, the template shows it instead of the title), a header `label`
  item takes its text from `property.text` (`loadHeaderItems`), `layout.customStyles` is
  appended as a `<style>` (`applyCustomCss`), the header's account icon is colored
  `rgb(59, 144, 255)` inline once someone signed in (`home.component.html`), `index.html`
  names the page `FUXA` and links `favicon.ico`, and `server/_images` is served at `/_images`
  without sign-in (`main.js`). The layout's `mode: fix`, `type: inline`, `alarms: fix`, and
  `zoom: enabled` are keys of the enums in `client/src/app/_models/hmi.ts`, which the client
  compares by key.
- The views' items, in FUXA 1.3.6's client (`client/src/app/gauges`) and then in
  a browser on a real server: values and their digits (`gauge-base`
  `getDigits` returns nothing for 0), semaphores, shapes with `ranges` and with
  the `show`, `hide`, `clockwise`, `stop`, and `moveByTags` actions
  (`shapes.component.ts`), pipes (`pipe.component.ts`), charts
  (`chart-uplot.component.ts`: 40 px are kept for the legend), and page links.
- `layout.inputdialog` must be set: `fuxa-view.component.ts` reads it without a
  default while it binds an input box (`onBindHtmlEvent`) and stops binding
  that box when it is missing. The builder writes `"false"`.
- The project imported on a local FUXA 1.3.6 through `cm-fuxa-provision`, the
  device loaded with the `modbus-serial` plugin installed, and the admin
  password change worked on a first run and a re-run.

## Unverified

TODO(verify): a trend's first hour on lite and full. A trend loads what FUXA has
stored and then follows live values. It did so with FUXA's SQLite store (the ci
plant's, and the capture run's). On lite and full the store is InfluxDB 2
(`mysettings.json` `daqstore`), which has not been run: if FUXA cannot read the
hour back from it, a trend starts empty when its view opens and fills from then on.

The batch engine and its Batch view were run by hand in a real FUXA server
(1.3.6 at the pinned commit, with the `node-opcua` and `modbus-serial` drivers),
not in CI: the generated full scada-fuxa project was imported through
`POST /api/project` with only the two device addresses changed, against an OPC UA
server that ran the tests' port of plc-brewhouse's handshake and a Modbus server
for the fermenters' status. Seen there:

- FUXA runs the script, and a request at the panel counter becomes a batch that
  goes through all eleven phase runs, with the setpoints and the parameter
  arriving at the PLC as the registers the tests expect (167 F as 1670).
- The script's hand-over to the PLC costs about 23 s a phase run, 4 min a brew: most
  of it is the wait for FUXA's disk (`store_s`).
- Knockout reserves FV-101 from the real Modbus reads, and the second brew goes
  into the same fermenter.
- FUXA restores all state tags (21 then; `DARK_S` and `T_DARK`, which are stored the
  same way, came later) after it is stopped in the boil and started
  again, and the batch goes on without a second Start of the boil. In a brew during
  which FUXA was killed five times at random moments and started again within seconds,
  the PLC got each phase's Start and Reset exactly once.
- An Abort given in the second after a Start stops the phase and leaves the PLC Idle.
- When the PLC's server goes away, the *PLC* alarm holds the batch, and its flag
  shows on the Brewhouse graphic.
- The Batch view renders in Chromium, and Start, Hold, Restart, Abort, and Reset
  each reach the engine and the PLC. That run found the buttons dead as first
  generated (see `ViewBuilder.button`) and the view too short for its last line.

TODO(verify): still open on the first boot of the range: FUXA's own session against
OpenPLC's OPC UA server (an anonymous session of another client wrote the
plc-brewhouse tags in Docker, DESIGN.md 19); and that the phase timeouts, which are
estimates, are longer than the real phases. (The buttons do work for the signed-in
`operator` with `secureEnabled` on: the HMI kiosk's script signed in, and Start
and Abort reached the engine, in a real FUXA 1.3.6 with the image's Chromium; see
the app's README, "HMI kiosk".)

TODO(verify): on the first boot, that the injected files land where FUXA reads them
(`/opt/fuxa/client/dist/favicon.ico`, `/opt/fuxa/server/_images/Brand/icon.svg`: the
service's working directory is `/opt/fuxa/server`, and the unit may write only under
`/opt/fuxa`), and that `66-fuxa-brand.sh` runs before anyone opens the page. The harness
ran FUXA with `--userDir`, so its `_images` was in the user directory.

`cm-fuxa-provision` does not import a project again when FUXA already holds the same
devices and tags, so a layout-only change (as the brand is) does not reach a FUXA that
was provisioned before it: redeploy the experiment, or POST the project by hand.

Writing from a view was checked in a browser, signed in as `operator`, against the
real program of plc-packaging in Docker: the buttons and the speed box of the
Packaging view and the boxes of "Packaging points". `tests/integration/ci_slice_docker.sh`
calls FUXA's `POST /api/setTagValue` for `CEL.FV101.TT01.SP` (60.0), and FUXA multiplies
by the divisor and writes holding register 104 (`%MW0`) on a live OpenPLC v4.3.2.
`%MW0` to `%MW7` are holding registers 104 to 111: v4 serves `%MW` right after the
`%QW` segment, whose length is `qw_count` in `modbus_slave.json`.

FUXA does not use the `access` of a tag in the plantgen file. The builder does: it
draws a box or a button only for a `read-write` tag.
