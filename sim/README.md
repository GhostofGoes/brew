# cherrymountain_sim

The CherryMountain Brewery simulation ([DESIGN.md §9](../docs/DESIGN.md#9-simulation-and-co-simulation)):
one HELICS federate per process area, the process, power, and building models
behind them, and the sim-ctl event API. Every federate publishes and subscribes
exactly the keys plantgen lists in `topology/plant/generated/<variant>/helics.json`.

```shell
pip install -e '.[helics,power,test]'
python -m pytest
cherrymountain-sim --config ../topology/plant/generated/full/helics.json --federate brewhouse
cherrymountain-local --config ../topology/plant/generated/full/helics.json --hours 2   # all federates, no HELICS
```

`python -m cherrymountain_sim` is the same as `cherrymountain-sim`; its default
federate is `cellar`, so the ci slice's existing `cherrymountain-cellar` command
still works.

A federate needs a HELICS broker that expects as many federates as will join
(`helics_broker -f <n>`), and starts when all of them are there. It publishes its
state once before the first step, steps in real time, and leaves the federation
on SIGTERM (`systemctl stop`) or at helics.json's `end_time_s`. One that failed in
a running federation, or was refused by one that runs or is still forming, ends
with exit status 3 (any other error is 1): do not start it again, because the
federation refuses it, and one that runs then also loses the federate that had
joined first. In the range, `cm-federation`
([topology/phenix-injects/sim/cm_federation.py](../topology/phenix-injects/sim/cm_federation.py))
starts every federate, and forms the federation again when one was lost. See
"Failure modes" in [DESIGN.md §15.9](../docs/DESIGN.md#159-operations).

With `--state-dir <directory>` a federate saves its state there every 10 s, after each
event, and at its end (`saved.py`), and goes on from it at its next start. SIGUSR1 tells
it that the federation is over: it saves and ends at once, without a goodbye that a
broken federation does not answer. `$CM_FEDERATION`, which `cm-federation` sets, says
which federation this is, why, and whether to begin with a fresh plant. In any but the
first, the federate writes a `federation-restart` event to the ground truth. `--no-realtime` drops the
real-time pacing, so a federation in which every federate has it runs as fast as
the machine allows.

## Federates

| Federate | Host | Step | Module | Models |
|---|---|---|---|---|
| `weather` | sim-ctl | 1 s (weather changes each minute) | `weather.py`, `simctl.py` | EPW (TMY3) or synthetic Denver weather, barometric correction to 1,585 m, groundwater curve, the event API, KPIs |
| `brewhouse` | sim-process | 1 s | `brewhouse.py`, `brewing.py`, `recipe.py` | Mill, CLT/HLT, mash (two-enzyme kinetics), lauter, kettle with the local wort boiling point and live Tinseth/mIBU bitterness, two-stage ε-NTU knockout HX, O₂ |
| `cellar` | sim-process | 1 s (kinetics 48x) | `federate.py`, `cellar.py`, `fermentation.py`, `thermal.py`, `carbonation.py` | de Andrés-Toro fermentation, glycol jackets, spunding, knockout filling, bright tanks with Zahm-Nagel carbonation, CO₂ releases |
| `utilities` | sim-process | 1 s | `utilities.py` | Glycol reservoir and two-stage chiller, steam boiler, air, bulk CO₂, RO skid and permeate tank, wastewater pH, CIP |
| `packaging` | sim-process | 1 s | `packaging.py`, `packml.py` | SimPy bottling line and keg filler, PackML machines, jams, starve/block, beer, CO₂, and air interlocks, keg wash water, OEE |
| `power` | sim-power | 1 s | `power.py`, `tariff.py` | OpenDSS 480 V feeder, breakers, ATS and genset island, PV and BESS (IEEE 1547 trip and return), SV-SGT meter and bill |
| `building` | sim-building | 1 s | `building.py` | Taproom 3R2C with RTU-1 and CO₂, cold room 1R1C, cellar CO₂ mass balance, hood exhaust and MUA |

**Control authority.** Until a PLC writes (the offline harness without a PLC, or a
range whose PLC has not started), the
brewhouse, utilities, and packaging federates run a built-in operator (sim
setting `autopilot: auto`): a double-brew day at 05:00 on brew days, the
utilities held at their setpoints, and the packaging shift 06:00-14:30 on
weekdays. The first PLC write hands control over (`on` keeps the autopilot,
`off` never runs it). The power and building federates use per-point authority
instead: a point the PLC, the DER gateway, or a BACnet client has written
follows its last write, and the others follow the built-in controller (the
plc-power dispatch of DESIGN.md §7.3, the BAS controllers' local logic). The
cellar's autopilot runs the recipe profile by kinetic hours since pitch
(66 °F, 70 °F and sealed spunding from day 4, a 34 °F crash from day 10), holds
the bright tanks at 34 °F, and carbonates toward 2.6 vol only while the CO2
relay (`building/vent.co2_relay_ok`) is healthy; plc-cellar takes over on its
first write. It also opens the serving tank's outlet, which a stopped PLC leaves
closed. For a knockout it opens the inlet of one fermenter by plc-cellar's rule
(cleaned, the CIP line off it, and empty or the one that is being filled), and it
permits the transfer pump on a route with no CIP line on it. With every inlet shut
(`cellar/knockout.path_open` 0) the brewhouse's knockout moves nothing.

**Who starts a brew day.** The `start-batch` event and the 05:00 schedule of a
brew day are a request for brews (`brews`, default 2). With no PLC writing, the
request goes to the autopilot. With plc-brewhouse driving, the federate raises the
brewhouse panel's request counter (`panel.requests`, `BH.BATCH.XI02.REQUESTS`); the
FUXA batch engine (`topology/fuxa/README.md`) reads it through the PLC, queues the brews,
and answers with the count it has accepted (`BH.BATCH.XC02.ACCEPTED`, which the
PLC echoes to the panel's `panel.accepted`). If the engine never answers (FUXA is
down), the request stays at the panel: it is logged as a warning after 5 minutes,
shows as `batch.panel.pending` in the ground truth, and the engine takes it when
it returns. The autopilot does not adopt it, even if the PLC stops. The counters
are 16-bit and wrap. Once the PLC has driven for 15 minutes, the brews that the
autopilot had queued or was milling go to the panel too. The `withdraw-batch` event
takes back the brews of a `batch_id` that have not started: out of the autopilot's
queue, or with the panel's withdrawn counter (`panel.withdrawn`,
`BH.BATCH.XI04.WITHDRAWN`), which the engine takes off its queue. A brew that has
started is finished (DESIGN.md §9.6).

**Who starts the packaging shift.** With no PLC writing, the built-in operator
runs the shift (06:00 to 14:30 on weekdays) and commands the machines itself.
plc-packaging only relays a line command, so with it driving, the federate's
line operator works the shift at the operator panel at the filler
(`linepanel.cmd`, `PKG.PANEL.HS01.PV`): the PackML code of the button being
pressed, held 3 s, at least 5 s apart. The PLC takes each press as one line
command.

- When the shift starts, and there is beer on line: Reset, then Start (Clear first
  if a machine is Aborted).
- When the shift's order is filled and the last bottle is packed, or the shift
  ends: Stop, if this operator's shift is the one running. The order is
  `bottles_per_shift` (4,800) and `kegs_per_shift` (27), together the 28 bbl of one
  bright tank; with a 0 in one of them the line packages that until 14:30. A line
  started from the HMI outside the shift, or after its order, is left running.
- During the shift, when the line has stood Stopped, Aborted, or Idle for
  `operator_react_s` (sim setting, default 120; 0 turns this off): the same
  start sequence. After a power cut the time runs from the power's return.
- Never: undo a Hold or a Suspend. A jam, a low bowl, and lost CO2 or air clear
  themselves, and a commanded Hold is somebody's choice.

The ground truth has who commands the line (`packaging.operator`: `autopilot`,
`panel`, or `none`) and the count of presses (`packaging.panel_presses`).

**Who moves the beer.** The cellar crew (`crew.py`, sim setting `crew`) does the
hand work, with or without a PLC: no PLC point does it.

| Job | When | What happens |
|---|---|---|
| Rack a fermenter into BBT-201 | The beer is `ready_age_h` (264) kinetic hours old, both zones are at or below `ready_temp_f` (40), and BBT-201 is empty and clean. The oldest ready fermenter goes first | 10 minutes of set-up (`setup_min`), then 30 gal/min (`pump_gpm`) with the pump in Hand. 7 % stays behind (`rack_leave_pct`) and is dumped. The beer keeps 80 % of its equilibrium CO2 |
| Move BBT-201's beer to BBT-202 | BBT-201 is bright (`bright_vol` 2.4, `bright_temp_f` 38) and BBT-202 is at or below `refill_below_pct` (10), or BBT-201 has no more than that left and it fits into BBT-202 | The same set-up and rate, until BBT-201 is empty or BBT-202 full. The rest of a refill goes over as soon as it fits: nothing is racked into a tank that holds beer |
| Clean an emptied fermenter or BBT-201 | It is empty and not clean, and the CIP line is off it | 45 minutes by hand (`clean_min`). The CIP skid is not used |
| Drain a bright tank for a wash | The CIP line is on it and it is at or below `drain_below_pct` (6) | 10 minutes (`drain_min`): the rest of the beer goes to the drain and the head is blown down, without which plc-cellar permits no wash |

The crew does one job at a time and never changes a setpoint: somebody has to
crash a fermenter before it is racked (the built-in operator does from day 10,
and plc-cellar's fermentation profile does after a three-hour rest). The pump runs only
while the permissive relay in its starter is closed (`CEL.ROUTE.XY01.CMD`): the crew
waits `permit_wait_min` (10) for it, takes the hoses off, and tries the transfer again
after `retry_min` (30); `crew.refused_transfers` counts these. They start no transfer
over a vessel that has the CIP line on it, and stop cleaning one that gets it. A
verified wash of the CIP skid leaves a vessel clean, and one that was cut short leaves
it to the crew. `crew: { enabled: false }` turns the crew off. The transfer panel's
points show the work (`route_ok`, `pump_running`, `flow_gpm`), the ground truth has it
under `crew` and `bright_tanks`, and `knockout_lost_bbl` counts wort that arrived
with its fermenter full (a knockout keeps to the fermenter it started in), and what is
in the line when an inlet shuts in the middle of a knockout. A
fermenter that waits for the second brew of a brew day ferments in real time and
not at 48x, so the two brews make one batch (DESIGN.md §9.4).

The filler's supply is `cellar/beer.supply_psia`: the head of the bright tank
whose outlet is open and that holds beer, 0 otherwise. Without product the
filler holds on its low bowl and unholds when a tank is on line again. The keg
filler takes the same beer and does the same. Both also hold under 25 psig in the
CO2 header. The filler holds under 90 psig of compressed air, and every other machine
under 60 (DESIGN.md §9.6 has the sources). The low-bowl
switch follows the beer line and the bowl, whatever else holds the filler.
`cellar/beer.tank_empty` is the serving tank's low-level switch, wired to the
packaging I/O: plc-packaging shows a wait for beer while it is made, and an alarm
when the supply is lost without it.

The cold liquor tank fills with RO permeate. The brewhouse publishes what it takes
(`ro.draw_gpm`) and utilities what the permeate tank can give (`ro.supply_gpm`).

A machine's `stop_reason` is 10 for a jam, 20 for no product, 25 for no CO2 or
air, 30 starved, 40 blocked, and 50 for a Hold or a Suspend somebody commanded.

**What stays manual with a PLC in control.** A PLC writes field points; some
jobs have none, so the model does them when the plant's state calls for them:

- *Brewhouse.* The brewer adds the recipe's boil hops by the boil time left
  and the whirlpool hops when the PLC opens the hop doser, grains out once the
  mash has run off and the kettle is on steam for the boil, and dumps the trub
  left in the kettle when a knockout stops at or below 6 % (plc-brewhouse ends
  KNOCKOUT at 5 %). That is also when a brew is counted. When a new brew mills and
  a vessel still holds an aborted one, standing idle, the brewer sends it to the
  drain two minutes into the milling (`brews_dumped` in the ground truth).
- *Packaging.* A starved or blocked machine unsuspends once it has a bottle to
  take or room to put one, the line operator clears a jam and unholds the
  machine when the jam's time is up, the fillers unhold when the beer line and
  the CO2 header have pressure again, and every machine when the air does. The
  filler runs 10 s on what its bowl holds with the product valve shut, which
  gives plc-packaging time to open the valve after it reads Execute. A Hold or
  Suspend that was commanded stays.

The phases of a brew stay with whoever commands plc-brewhouse: nothing in the
simulation runs them once that PLC writes. The packaging line has the line
operator above in both cases. `tests/test_plc_brewhouse.py` and
`tests/test_plc_packaging.py` run both federates against Python ports of the
two PLC programs.

**Time.** Everything runs in wall time except the cellar's fermentation
kinetics, which run 48x faster; exported fluxes stay real-time-equivalent
(DESIGN.md §9.4). The clock starts at helics.json's `clock.start` (a summer
weekday, 04:30, with the plant's UTC offset), and `clock.speedup` moves the
calendar faster than the physics. Both come from the variant's `clock` in
`plant.yaml`.

There are two clocks. The cellar's `clock.sim_hours` (`CEL.CLK.KI01`) is the
fermentation recipe clock: kinetic hours since the start, 48x compressed, not a
date. The calendar is `SimClock` (`clock.start` plus federate time times
`clock.speedup`, a fixed UTC offset, so no daylight-saving shift): the weather
federate publishes it as `weather/clock.epoch_s`, the tariff meter bills by it,
and the ATS controller (`gen-ats`) shows it to plc-power as three 16-bit
registers (`power.ClockRegisters`): `clock_min` (minute of the local day,
0-1439), `clock_day` (the local date as days since 1970-01-01, monotonic, so a
reader can tell a stopped or jumping clock from a running one; the weekday is
`(day + 4) mod 7`, 0 = Sunday), and `clock_month` (1-12, the billing month).
They are `PWR.GEN.KI01` to `KI03` in `plant.yaml`, and `clock_holiday`
(`PWR.GEN.XS01`) flags the tariff's holidays. plc-power schedules the
SV-SGT on-peak window, the brew-day reserve, the monthly demand reset, and the
weekly genset exercise from them, and distrusts them when they stop or jump
(`plc/plc-power/plc-power.st`).

## Event API (sim-ctl)

The weather federate serves it on `127.0.0.1:8081` (the autotunnel forwards
from there; the HELICS root broker's web server has port 8080 on sim-ctl). The
contract is `apps/cherrymountain_apps/simctl.py`'s:

| Request | Reply |
|---|---|
| `GET /api/v1/health` | `200 {"status", "variant", "sim_time", "step_age_s", "silent"}`. `status` is `ok` while the whole federation steps, `starting` before the first step (the HELICS federation has not started: the broker still waits for a federate), `stalled` when the weather federate's last step is more than 10 s old, and `degraded` while another federate has sent nothing for more than three of its periods and 10 s. `silent` then gives the seconds for each of them. It names all of them when the broker is lost, and also some time after a federate or an I/O module was killed ([DESIGN.md §15.9](../docs/DESIGN.md#159-operations)): the one with the most seconds stopped first. The API answers in all four, so check `status`, not the 200 |
| `POST /api/v1/events` (or `POST /events`) with `{"event": <kind>, ...}` | `202 {"accepted": true, "id", "event", "params", "target", "received"}`; `400 {"error"}` for an unknown kind, a parameter that the kind does not take, a value that the plant does not have, or a kind whose federate it does not run (`utility-breaker` at a site without on-site power); `503 {"error"}` when the federate that applies the event is silent |
| `GET /api/v1/events` | `200 {"events": [...]}` |
| `GET /api/v1/kpis` | `200 {"sim_time", "batches_completed", "batches_in_progress", "bottles_packaged", "kegs_packaged", "energy_kwh", "demand_kw", "peak_demand_kw", "ttb_bbl_packaged", "fill_mean_floz", "fill_under_mav_rejects", "wastewater_inhibit_events", "cip_runs_verified", "cip_runs_unverified", "genset_hours_year", "genset_test_hours_year"}`. A figure is `null` when no federate of the plant publishes it (at `cs` those of `power`, at `fc` those of `packaging` too), and all of them are before the first step |
| `GET /api/v1/state` | `200 {"seq", "t_s", "sim_time", "wall_time", "variant", "values", "silent"}`: the ground-truth snapshot cm-viz reads (every key of plant.yaml `snapshot`, by HELICS key). `silent` names the federates whose values are only the last ones they sent |

Events, with the federate that applies each (a `duration` is in seconds, more
than 0 and at most 86,400):

| Event | Parameters | Federate |
|---|---|---|
| `start-batch` | `brews` 1-4 (default 2), `batch_id`, `recipe` (`fire-of-the-phenix`). It queues brews for the autopilot; with plc-brewhouse in control it raises the panel's request counter, and the FUXA batch engine starts the brews | brewhouse |
| `withdraw-batch` | `batch_id` (required): that of a `start-batch` event. Takes back its brews that have not started; a second one changes nothing | brewhouse |
| `utility-breaker` | `action`: `open` or `close` (required) | power |
| `genset-exercise` | `action`: `start` (default) or `stop`; `load_bank_kw` 0-100; `duration` under load, after the warm-up (default 1,800) | power |
| `bess-thermal` | `action`: `start` (default) or `clear` | power |
| `chiller-fault` | `action`: `fail` (default) or `clear`; `compressor` 1 (default) or 2 | utilities |
| `refrigerant-leak` | `action`: `leak` (default), `repair`, or `recharge`; `rate`: `low`, `medium` (default), `high` | utilities |
| `cip-panel` | `circuit`: `bh`, `fv101` to `fv104`, `bbt201`, `bbt202`, or `none` (default for a direct POST; the `plantevent` component requires it) | utilities |
| `co2-release` | `fv` (required: a fermenter or bright tank of the variant, for example `FV-102`; case and hyphen do not matter); `rate`: `low`, `medium`, `high` (default; 2, 10, 40 g/s); `duration` (default 600) | cellar |
| `spunding-fault` | `fv`: `FV-101` to `FV-104` (required; case and hyphen do not matter). `action`: `fail` (default) or `clear`. `psig` 0-45 (default 30): the pressure that the stuck spunding valve holds, whatever the PLC writes | cellar |
| `co2-leak` | `zone`: `tank`, `filler`, or `draft` (required); `rate` as above; `duration` (default 600). `high` is 200 g/s at `filler`, where the leak is a broken 3/4 in branch. At `high`, `tank` and `draft` reach the supply shutoff at 30,000 ppm within about three minutes, and `filler`, in the large packaging hall, after about 19: give it a `duration` of 1800. A `low` leak stays in tier 1 (DESIGN.md §6.7) | building |
| `gas-detection` | `action`: `fail` (default) or `restore` the panel; `battery-fail` or `battery-restore` its standby battery. With a dead battery nothing happens until EP-1 is lost: then both relays drop, and the CO₂ supply shutoff latches. A new battery starts empty and charges at half the rate it runs down | building |
| `purge-fans` | `action`: `on`, `off`, or `auto` (required). The hand-off-auto switch of both purge fans: `on` and `off` run or stop them whatever bas-vent commands, and `auto` gives them back. The switch is at the starters, so the command points on BACnet do not move, only the status points | building |
| `jam` | `machine`: `rinser`, `filler`, `coder`, `labeler` (default), `packer`, `kegger` (`capper` and `depalletizer` are accepted as names for the filler and the rinser); `duration` (default 300) | packaging |
| `weather-step` | `delta_f` -60 to 60 (required); `duration` (default 0: hold until the next step) | weather |

The weather federate forwards each event to `<target>/updates` as
`{"event": {"type", "params", "id"}}`. An event is accepted (202) while the
federation is not running, and applied when it starts.

## Ground truth

With `ground_truth` in helics.json, every federate writes the values it published
(sensor noise included) and its noise-free model state every 10 s to the
in-experiment OpenSearch
(`cherrymountain-truth-<federate>-YYYY.MM.DD`, `_bulk` API) from a background
thread (`groundtruth.py`).

- **Time.** `@timestamp` and the date in the index name are the wall clock
  (UTC), the clock Malcolm and Wazuh use, so
  the records line up without a conversion and Grafana's default range shows
  the run. `sim_time` holds the simulated date and time and `t_s` the federate
  seconds.
- **Events.** Each scenario event has documents of its own, with an `event`
  object: `id`, `type`, `params`, `target`, and `state`. The weather federate
  writes one when the API accepts the event (`accepted`), and the federate that
  owns it one when it changes its model (`applied`) or cannot use the event
  (`dropped`). The dashboard's event panel shows them. Every federate also writes a
  `federation-restart` event when it starts in a federation that formed again
  (`applied`): its `params` have the number of the federation, the reason, and the time
  of the state that it goes on from.
- **Mapping.** Before its first write each writer puts the index template
  `cherrymountain-truth-cm` for `cherrymountain-truth-*`: dates, keywords for
  `federate`, `source`, `field`, and the event's fields, one `flat_object` for
  an event's parameters, and doubles for every number. It also
  covers the documents ot-sim's own ground-truth module would write
  (`cherrymountain-truth-YYYY.MM.DD`, one per point per second), whose own
  template OpenSearch refuses; the range does not turn that module on
  (DESIGN.md §9.5).
- **Outages.** Documents taken while OpenSearch is down or still starting are
  kept (up to 10,000 per federate) and sent when it answers. What it answers
  with a temporary error (429 or 5xx, for example on a full disk) is sent again
  up to ten times. Each document has a fixed `_id`, so one that is sent twice is
  stored once. Documents it rejects are logged with its reason.

## Compliance records (DESIGN.md §18A)

The records a real brewery keeps for its regulators are kept in the federates
and carried in the ground-truth documents; none of them is a new HELICS key,
so `plant.yaml` is unchanged.

| Federate | Record | Rule it stands in for |
|---|---|---|
| `power` | `genset`: hour meter (total, calendar year, test hours this year against the 100 h cap) and a per-run log with kind (`emergency` or `exercise`), loaded time, average and peak kW, load bank, and whether the run met the monthly-test criteria (30 min under load at 30 % of nameplate). A remote start (`gen-ats.gen_start`) or a `genset-exercise` event runs the set under load: the ATS transfers EP-1 to it, and the event's load bank adds kW | NFPA 110 (monthly exercise, records), 40 CFR 60.4211(f) (100 h/yr of testing on an emergency engine) |
| `utilities` | `wastewater`: the permit band, today's discharged volume and the pH range seen while discharging, the time the discharge valve was commanded while the pH was out of band (and how often that began), what a full tank spilled, and hourly pH samples | 40 CFR 403.5 and the POTW's rules (Metro Water Recovery forbids pH below 5.0; the brewery's permit band is 6.0-9.0) |
| `utilities` | `cip`: one record for each wash, held or paused or not (circuit, chemical, peak supply temperature, peak return conductivity, proven-flow time, the pauses and their time, the time of real contact with the caustic, the doses after it and the contact of the last one, verified), and the wash in progress | The CIP verification record of DESIGN.md §5.3; FDA CGMP sanitation records |
| `packaging` | `fill`: count, mean, standard deviation, and the bottles the fill-level inspector rejected for being more than the 0.5 fl oz MAV under 12 fl oz; `ttb`: packaged barrels per the 27 CFR 25.158 case table and half-barrel kegs, and the quarterly net-contents variance against the 0.5 % tolerance | NIST Handbook 133 Table 2-6; 27 CFR 25.142(d), 25.156, 25.158 |

## Validation (`tests/`)

| Test | Check |
|---|---|
| `test_brewing.py` | Boiling points (94.6 °C water, 94.9 °C wort at 83.4 kPa), strike water, Tinseth against the Brewtarget/brewday formula (20.73 IBU reference), altitude derating (0.698 Hosom, 0.643 Malowicki), the recipe's 68.0 IBU on site vs 74.9 at sea level, ε-NTU hand calculations and `ht`, mash fermentability trend |
| `test_recipe.py` | The recipe file: valid BeerJSON 1.0.2 (`beerjson-1.0.2.json` is the released schema in one file; needs `jsonschema`), 2 lb/bbl of dry hops, the built-in copy equal to it, and the brewhouse federate brewing what `helics.json` carries |
| `test_brewhouse.py` | The brewhouse model on its own: a day of the built-in operator (the recipe's gravity and volume at the end of each boil, the balance of water, the strike liquor not chilled, room in the HLT for the knockout's warm water), the evaporation rate, commands above what the equipment can do, the knockout with the glycol pumps slowed and off and after a loss of power, the operator taking over a brew where the PLC left it (or its own, after a single write), the grist of an aborted brew, a packed bed that slows the runoff, and a dead MCC-1 |
| `test_carbonation.py` | Zahm-Nagel 10.2 psig (sea level) and 12.8 psig (site) for 2.6 vol at 34 °F, rows of Zahm and Nagel's chart within 0.04 vol, Henry's law within 6 % over 32-50 °F and 2.0-3.0 vol, BBT carbonation and serving |
| `test_packml.py` | Transition table equals PackMLpy's, illegal commands refused, a 5,000-command fuzz and a packaging shift (jam, power loss) with legal transitions only, OEE |
| `test_power.py` | MSB, MCC-1, LP-1, and EP-1 within ANSI C84.1 Range A from no load to 336 kW, BESS peak shaving, the limits of the built-in dispatch, a stopped plc-power, outage and return, the genset's tank, the month change and the holidays of the meter, the tariff's rates against the utility's sheets, its $19,796 per 50 kW-year, a monthly bill; 52-M's trip above 800 A and the loads that stay under it; the ATS clock registers at the default start, across a day, week, month, year, and leap-day boundary, with a fixed UTC offset, under 1x to 600x compression, and against `Tariff.onpeak` for every minute of a leap year |
| `test_plant.py` | Cellar CO₂ steady state hand calculation, purge tiers and BACnet override, the room receiving what the vessels vent, RTU and cold room (with and without its bus), weather, an EPW file's time zone and leap days, glycol and a chiller fault, the chiller's electricity, the heat that the piping and the cold room's fans bring in, wastewater neutralization, the RO skid against what a brew day takes and a cold liquor tank without permeate, a brew day, ground truth documents, the event API (what it accepts and refuses, and a document for every event kind in the ground truth), no published point out of its range in any event, all seven federates together for 20 minutes with an outage and a CO₂ release, and a simulated week with plc-power's program in the loop (on-peak discharge and overnight recharge, the demand reset at the month rollover, one genset exercise in the compliance log), the demand cap on a day of brewing and packaging without sun, and the two demand alarms with the battery in the loop |
| `test_plc_power.py` | plc-power's schedule: the clock trusted only when steady (stopped, jumping, torn, garbage, fast), the on-peak flag equal to the tariff window, the monthly demand reset, what a restart keeps, the trip commands and the relay reset, the operator's battery hold, every BESS dispatch regime and its clock-free fallback, load shed versus an exercise transfer, versus a restart of the field devices (and one during a restoration), and versus a short opening of 52-M (and three in a row), the weekly exercise and what blocks it, the alarm for an EP-1 without power, the demand alarm that follows the target and the one for a target that is not the design value (also against a target written up and down, and one raised in an excess), the generated alarms, and the compiled ST against its Python model on 40,000 random scans |
| `test_plcloop.py` | The PLC link of the offline federation: tag directions and register scaling from `tags.json`, the way ot-sim converts them, and one step of read, scan, write |
| `test_compliance.py` | The genset exercise under load and its log (37 kW EP-1 meets 30 % of nameplate; 15 kW does not until a 40 kW load bank is added; the bank stays under the nameplate; an outage during a test becomes an emergency run), the wastewater discharge record (a caustic slug is inhibited and logged, also while the controller holds the valve shut, the discharge stays in 6.0-9.0, an inhibit across midnight, clean rinse water, a full tank, a dead MSB), a verified caustic CIP record and the unverified ones of a wash cut off at each step and of a rinse, caustic that is cold or weak and counts as no contact, a wash that somebody runs by hand, the run totals and the CIP pumps' load, fill-level rejects against the Handbook 133 MAV with the lot mean at or above 12 fl oz and the quarterly variance inside the TTB 0.5 %, and the event API's validation of `genset-exercise` |
| `test_fermentation.py`, `test_thermal.py`, `test_timebase.py`, `test_federate.py` | The cellar slice's existing tests, and for every variant and every site of the fleet: the start state, no input that a federate does not know, and no setting that it ignores |
| `test_sites.py` | Each site of the fleet from its own `helics.json`: every event acts or is refused with a 400, the KPIs that nobody there can give are `null`, and the crew empties a fermenter of a full cellar, also at the pub, which draws the beer that it brews |
| `test_plc_zip.py` | The packing script of the program ZIPs: every ZIP turns the runtime's store of retained variables on |
| `test_plc_zip_builds.py` | Every committed program ZIP is what its `build_zip.sh` builds from the sources now (needs strucpp and Node) |
| `test_plc_brewhouse.py` | Two brews driven by a port of plc-brewhouse's phases: the HLT heats while its jacket is covered, each brew is counted, the tun and kettle are empty between brews, the second mash-in takes as long as the first, the hops go in, an interrupted knockout counts once, an aborted brew is cleared out before the next one, and the published phase follows the plant |
| `test_plc_brewhouse_mash.py` | The compiled plc-brewhouse, phase by phase: the grist that counts only while the mill turns, the cold liquor tank's overfill switch, the mash deviation alarm, the strike liquor of the mash-in and no cold liquor into the HLT meanwhile, the HLT's refill limit and its room for the knockout (also after a restart of the PLC), the vorlauf that leaves the kettle alone, the lauter's sparge and rake rules and its end, the boil timer counted in scans, an entry into the mash tun or the kettle (every output off at once, an alarm for a write to each), and the knockout's temperature with late readings, with the cold liquor of each season, and after a loss of power |
| `test_brewhouse_panel.py` | The panel's request counter and its accepted echo: the `start-batch` event and the 05:00 schedule go to the autopilot with no PLC and to the panel with one, the counters wrap at 16 bits, a request nobody accepts is warned about, kept, and not adopted by the autopilot, and a PLC that comes up in the brew day gets the brews that the autopilot had not mashed in |
| `test_brewhouse_control_path.py` | The whole control path offline: a `start-batch` event brews a double-brew day through the compiled plc-brewhouse, the FUXA batch engine script (run under Node), and the federates (about 11.5 h of plant time: the ten phases of each brew in order, both brews into one fermenter, the hops in, the recipe's gravity at the end of each boil), a request made while FUXA is down waits at the panel, an outage in the milling costs time and no grain, and the 05:00 schedule starts the engine without an event |
| `test_plc_packaging.py` | The line driven by a port of plc-packaging: the filler runs once the PLC opens its product valve, holds on a low supply and recovers, a jam clears after its time, and a commanded Hold stays, through a jam or a lost supply too. The keg filler without beer, the line without air, the conveyors' eyes, the keg wash heater, a dead bus, and the built-in operator after a stopped PLC. The line operator at the panel: the shift's start and end, its order, a morning without beer, a day without a shift, a line started outside the shift, a Stop during the shift (with and without a reaction time), and a power cut. Against the compiled plc-packaging, ten scans per step: the shift's start again, one press being one command, a command at every scan of a step, a Stop before what waits and in its own scan, the product valve and the conveyors outside Execute and in a jam, and the shift's counts through a counter's wrap and a restart of the I/O, and a wait for beer against a lost supply |
| `test_plc_setpoints.py` | Every setpoint that FUXA may write, in the five compiled programs: each end of its range in `plant.yaml` is kept, and a value past an end comes back to it |
| `test_plc_utilities.py` | plc-utilities in the compiled program: the CIP sequence, the chemical of each step, the panel and the permit of each circuit, and everything that holds a wash (no return flow, a lost route, a transfer, a refused start, the circuit selector), whole washes in control of the utilities federate, with steam (verified), without (alarm, not verified), and aborted after the caustic (not verified), the one record of a wash that is held, paused, or loses its bus, and of one that is aborted in its hold or stands for an hour, the RO skid on its tank's level, the CO₂ shutoff latch through a trip, a refused reset, a write, a restart of the PLC, and a restart of the remote I/O, the boiler setpoint, the discharge permit, no dosing before the first poll, and a discharge valve that a small inflow does not move |
| `test_plc_cellar.py` | plc-cellar's fermentation profile in the compiled program: the recipe and the first scan, the stage a start of the PLC or of the remote I/O finds for each fermenter, a fill through fermenting, rest, and crash, an emptied fermenter, a fermenter taken off the profile, the recipe's limits, a second brew on finished beer, the spunding setpoint's hysteresis, the carbonation target, a stone that settles at the head limit, the temperature alarm of the bright tanks (warm beer that cools, a jacket or glycol that fails in the cool-down, a cold tank that warms up, a new setpoint, a level that only moves), each vessel on its own instruments, one dose of hops with interruptions, a dose into the selected fermenter and every refusal of one, the CO₂ interlock of the stones and the hop port, the CIP permit of a drained and vented vessel only (each instrument alone is not enough), the knockout inlets and the transfer permissive with each thing that shuts them, an entry permit on a full one, every output that an entry locks out and its violation, a restart with an entry open, a double-brew day, and nine hours in control of the cellar federate with the crew, from a fill to a racked fermenter |
| `test_cellar_interlocks.py` | The compiled plc-cellar and plc-utilities with their federates and the crew: a wash of a vessel with beer in it is refused, the same vessel is washed once it is drained and vented, a fermenter takes no wort while the CIP line is on it, an entry stops a transfer, a pump whose permissive relay is bridged is alarmed, and a dose reaches one beer alone |
| `test_cellar_flow.py` | Beer through the cellar: a transfer's rate and its two ends, racking's yeast and CO2, the crew's jobs and their order, a crew that is off, the ci slice, a knockout that keeps to one fermenter and goes where the batch engine reserves (two brews to a fermenter), a second brew that blends into a waiting first one, a racking that raises no bright-tank alarm, cooling and carbonation without glycol flow or CO₂ supply, wort into an uncleaned fermenter, the transfer panel's points, the pump with and without its permissive, a knockout with every inlet shut, wort into the open inlet, a dose of hops that reaches one beer, a bright tank drained for a wash, the beer line's pressure and the empty tank's switch, the fillers holding without product or without CO₂ and running again, the kegs' beer in the balance, and the transfer pump without power |
| `test_life_safety.py` | The life-safety and equipment-safety points: the CO₂ supply shutoff at tier 3, CO₂ detection beyond the cellar, a dead detection panel, the panel's battery through a transfer to the genset and until it is empty, a dead battery (its trouble signal, the next loss of EP-1, its replacement, with a failed panel, and the shutoff latch without a PLC), a supply leak that empties the header and the tank, the chiller's refrigerant detector and charge record, the BESS cell temperature and off-gas detector, and the boiler's safety valve |
| `test_utility_outage.py` | SCORCH's utility-outage run, with the steps and pauses of `scenario-full.yml`, on the whole plant with the compiled plc-utilities, plc-power, and plc-packaging: afterwards the CO₂ supply is open, the feeders are closed, and the line fills bottles, without a reset. Its detection-battery run, with the validators of the run: the outage latches the CO₂ supply shut, a reset in the first minute is refused, and a later one opens it |
| `test_relief.py` | The vessels' pressure-relief valves, the autopilot's carbonation under them, and the per-vessel truth outputs |
| `test_groundtruth.py` | The writer against a stand-in OpenSearch (template first, documents kept through an outage and a temporary error, each stored once, rejected documents logged), boolean and float values whoever wrote the command, and the event API's `starting`, `ok`, `stalled`, and `degraded` health |
| `test_helics.py` | Federates as processes under a real HELICS broker (skipped without the `helics` package): the first values a subscriber reads, the end time, `systemctl stop`'s SIGTERM during a run and while the federation still forms, a lost federate and a lost broker in `/health`, and what a federate that comes back does to the others |
| `test_saved.py` | A federate that is saved and loaded in the middle of its day goes on like one that never stopped, for every federate; a fresh start; a saved state that no longer fits |
| `test_federation.py` | `cm-federation` with a real HELICS broker (skipped without the `helics` package): a killed federate, a stopped one, a lost broker, coordinator, and host; and the coordinator alone: the pauses between restarts, their limit, a restart by hand, and a federate that the experiment leaves out |

## A PLC in the offline federation

`plcloop.py` closes the loop for one PLC in `LocalFederation` (`plcs=[PlcLink(...)]`):
each step it reads the PLC's input tags from the federation's values, runs one
scan of an engine, and writes the PLC's output tags to the federate, with the
scaling and direction of every tag taken from `topology/plant/generated/<variant>/tags.json`.
An engine is anything with `set`, `get`, and `scan`. The tests use two for
plc-power (`tests/plc_power_model.py`, a Python transcription of the program, and
`tests/st_engine.py`, the program's strucpp C++ built with g++ and run through
`ctypes`, so what runs is the program as OpenPLC would compile it):

```shell
plc/common/build_zip.sh plc-power --variant full    # once: clones and builds the pinned strucpp (needs Node 22+)
python -m pytest tests/test_plc_power.py tests/test_plant.py
```

The compiled runs skip, with the reason, where Node, a built strucpp checkout
(`~/.cache/cherrymountain/strucpp-c66424cdcd08`, or `$STRUCPP`), or `g++` is
missing; the model runs always, and `test_compiled_st_agrees_with_the_model` ties
the two where both exist. `tests/brewhouse_sil.py` does the same for plc-brewhouse
and also runs the FUXA batch engine (`topology/fuxa/tests/engine_runner.mjs`, under Node)
against the PLC's registers once a second, as FUXA's OPC UA driver would hold them.
What neither covers is the OpenPLC runtime: the
image-table binding, the Modbus master's polling and its torn reads, and scan
jitter. The loop scans once per federation step, not every 100 ms;
`tests/test_plc_packaging.py` and `tests/brewhouse_sil.py` add the other nine scans.

## Simplifications and tuned values

- The level of the glycol reservoir is a constant 85 %. Its low-level alarm comes
  on only when somebody writes the value.
- Mash enzyme constants and the brewhouse extract yield are tuned, not fitted.
  The grain's yield constant (0.673 kg/kg) is 84 % of the 0.80 that malt yields in
  the laboratory; the well-mixed lauter leaves another 13 % in the bed. So 73 %
  reaches the kettle (the recipe counts on 75 %): 2,050 L at 14.4 °P before the
  boil and about 1,840 L at 16 °P after it. Two brews fill a fermenter to about 97 %.
- A liter of wort counts as a kilogram in the balances. The vorlauf's
  recirculation has no field point, so the phase is a wait and the runoff valve
  stays shut.
- The live kettle IBU keeps isomerizing through the whirlpool and knockout, so
  it ends above the recipe's stand-only 68 IBU estimate: about 44 at the end of
  the boil, 74 after the whirlpool, and 93 when the last wort leaves.
- The chiller's OEM staging runs in the utilities federate, because the
  chiller's points expose stage status, not stage commands.
- CO₂ is a bulk tank with a regulator; there is no recovery plant.
- Glycol uses a constant c_p (CoolProp is not required).
- EPW weather files are not committed; without one the weather is synthetic.
