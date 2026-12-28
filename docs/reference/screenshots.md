---
description: Every screenshot of the range - SCADA, BAS, the HMI stations, the 3D view, and the scenarios - with where each one's values came from and what's staged.
tags:
  - role:operator
  - role:blue-team
  - component:fuxa
  - component:cm-viz
---

# Screenshots

**Every picture on this site is real software showing the range's real files, taken offline in
a container.** Nothing has booted on a phenix host yet, so none of them is a photo of a running
range.

FUXA is the pinned 1.3.6 server running the generated projects. The HMI pictures come from the
range's own `cm-kiosk` script. cm-viz is this repository's page. What's staged is the *data*,
and each caption below says where its values came from. The parts that couldn't run are in
[Not captured yet](#not-captured-yet).

The scripts that take the pictures, and the rules for the staged values, are in
[`tools/capture`](https://github.com/GhostofGoes/brew/blob/main/tools/capture/README.md#where-the-values-come-from).

The captions below are from the original README, word for word. Click a picture to enlarge it.

## SCADA (scada-fuxa)

Every picture here shows the plant at 11:00 on its first Wednesday (simulated time)
with nothing injected, unless the caption says otherwise. To read a screen (gray is
normal, color is a medium or an alarm, blue is on, a flag is an alarm), see [How to read
a screen](../get-started/index.md). A trend holds only what FUXA
stored since it started, a few minutes at most, because the capture opens the view
moments after it starts FUXA, and the stand-in plant serves one moment, so the lines
are flat.
Where a caption says a value reads 0 because the PLC computes it, no PLC ran, and the
capture [stages what it can](https://github.com/GhostofGoes/brew/blob/main/tools/capture/README.md#where-the-values-come-from).

![The Overview screen](../examples/fuxa-scada-overview.png)

The **Overview**, which scada-fuxa opens on. Product moves from left to right: the
brewhouse vessels, the four fermenters and two bright tanks, and the bottling line;
below are the utilities on scales, the power one-line, the cellar's CO₂ sensors, and
two trends. The values come from the offline simulation. Wort runs from the
mash tun to the kettle, but the card reads "No phase" and "Idle", because the phase and
the state are PLC state, which reads 0. The bottling line is Stopped: the shift's order,
4,800 bottles and 27 kegs, was filled at about 08:53, and the crew stopped the line with
beer left in BBT-202 (66.6 %). The line state, the shift's counts
("Bottles this shift" 4800, "Rejected" 42), and the OEE are staged from the machines by
the rules of `plc-packaging`. The OEE dial reads 0 with an empty arc, because it follows
the filler's speed. The band above the 15-minute demand (20.2 kW) goes up to the demand
target of 180 kW.

![The Brewhouse screen](../examples/fuxa-scada-brewhouse.png)

The **Brewhouse** screen while the offline brewhouse runs wort off to the kettle (7.4
gal/min). The phase bar reads "No phase" and "Idle" with the batch number at 0, because
the phase, state, and batch number are PLC state. Vessel levels and temperatures come
from the offline brewhouse (hot liquor 167.9 °F at 92.8 %, mash tun 167.2 °F with its
setpoint at 152.0 °F, kettle 194.0 °F, which boils at 202.8 °F by plc-brewhouse's
formula for the air pressure), and steam is 12.7 psig; the valve into the cold
liquor tank is labelled "RO in". The pipe after the wort cooler goes "to no fermenter",
because no knockout inlet is open in the cellar. The
"Mash deviation alarm enabled" lamp is dark, which is PLC state too. The "Cold liquor
high level" and "Hot liquor covers the steam jacket" lamps are lit; the second is the
tank's low-level switch, which is made while the liquor is above the jacket. The Batch
view and a brew in progress are under [Scenarios](#scenarios).

![The Cellar screen](../examples/fuxa-scada-cellar.png)

The **Cellar** screen. Each fermenter has its side and cone temperatures with setpoint
boxes, a head-pressure scale, the spunding setpoint, its extract, and the
fermentation profile: the stage lamps show FV-101 fermenting, FV-102 and FV-103
crashing, and FV-104 empty, and the "Profile on" and "By hand" buttons. The bright
tanks show level, temperature, pressure, and CO₂ volumes. Temperatures, pressures, and
extract come from the offline cellar. The temperature setpoints are staged by the
profile's rule, which leads the beer by 1 °F: FV-101 (64.2 °F, fermenting) is at 65.2
°F, under its stage's 66 °F; FV-104 (41.0 °F, empty) is 1 °F above its beer; and the
two crashing fermenters are staged at 1.5 °F under their beer, which approximates the
PLC's crash curve (see [the capture notes](https://github.com/GhostofGoes/brew/blob/main/tools/capture/README.md#where-the-values-come-from)).
The setpoint boxes round to one decimal (65.2, 44.1, 38.3, and 42 °F); the Cellar points
table below has two. No flag is up.

The two cards below show plc-cellar's interlocks, a lamp for each vessel and what is
selected. The CIP line is off all six vessels, the four fermenters are cleaned, and
FV-104 is empty and vented. Wort may go into two of them: the empty FV-104 and FV-101,
which is still in the profile's first stage. No knockout inlet is open and no hose is on
the transfer panel, so the card on the right reads "no fermenter selected", "no hose
connected", and "no dose requested". "CIP permitted (no transfer)" is lit, because the
transfer pump is off. The capture stages the lamps "Empty and vented", "May take wort",
"CIP permitted", and "Carbonation inhibited" and the three texts by plc-cellar's rules. No
entry permit is set, so the "Locked for entry" lamps are dark. The other lamps come from
the offline simulation.

![The Packaging screen](../examples/fuxa-scada-packaging.png)

The **Packaging** screen at 08:00, with the line running (served over S7 from the
packaging federate). The line is Execute, and the OEE dial reads 99 and its arc is nearly
full: the filler runs at 30.0 of 30 bottles/min, and the shift's counts are 3,321
bottles and 32 rejected (the filler's 20 and the labeler's 12). Each machine shows its
state, speed, made and rejected counts, stop reason, and jam lamp. The backed-up and jam
eyes of all four conveyors are dark. The keg line has filled the 27 kegs of the shift's
order and is Suspended with stop reason 30 (starved: it gets no more kegs). Its wash
water is at 169.3 °F with the heater off. The line's state, shift counts, stop reason
(0), OEE, and the conveyor commands are staged from the machines with the program's
rules. The heater's state is the simulation's, because the water is between 165 °F,
where the heater turns on, and 175 °F, where it turns off. The line's counts are the
filler's made count and the machines' rejects, which equal the shift's here because the
offline line has run only this shift.

![The Utilities screen](../examples/fuxa-scada-utilities.png)

The **Utilities** screen: glycol, steam, compressed air, CO₂ supply, water, wastewater
neutralization, and the CIP skid, from the utilities federate. The CIP skid reads Idle
at circuit 0, because its step and circuit are PLC state. "Cellar permits CIP (no
transfer)" is lit, which the capture stages from the cellar's transfer pump being off.
"Held: return flow or route lost" is dark: the capture stages it at 0, because no wash
is running. The chiller draws 10.4 kW on its first stage and holds the glycol supply at
its setpoint, 28.0 °F. The CO₂ supply card shows the tank at 58.9 % and 300.0 psig, the header at
59.9 psig, the valve open, the shutoff relay healthy, and "Supply shut off (latched)"
dark.

![The Power screen](../examples/fuxa-scada-power.png)

The **Power** screen in normal running, values from the power federate (OpenDSS): 70.7
kW from the PV, 14.2 kW import, and the battery idle (0.0 kW) at 63.9 % charge. The
plant uses more power than the PV makes, so none is left over to charge the battery.
The 15-minute demand is 20.2 kW. The band above its bar goes up to the operator's target,
180 kW, which plc-power starts with. That is also the design value, where the tick is.
The generator is stopped, and the transfer switch's "utility service healthy" lamp is
lit. The boiler, packaging, and RTU-1 feeders are drawn closed with their "trip command"
lamps dark (a 1 opens the breaker). What the power PLC computes reads 0: the month's
peak demand, and the on-peak, brew day, exercise, clock-ok, battery held-off, and EP-1
no-power lamps are not staged, so the lamps are dark. The load shed lamp is dark because
the utility is there.

![The Cellar CO2 screen](../examples/fuxa-scada-cellar-co2.png)

The **Cellar CO2** screen: the sensors, the tiers, and the building's own relay are read
over BACnet/IP from the building federate's `bas-vent` point values, and the supply and
the two PLC-side relays over Modbus TCP from plc-utilities and plc-cellar. It reads from
where the CO₂ comes from to what the detection did, and it operates nothing. The **CO2
supply** card has the bulk tank (58.9 %, 300.0 psig), the header at 59.9 psig, and the
shutoff valve open, with "Shut off (latched)" dark. The **cellar plan** has the CO₂
header along the wall, the four fermenters and two bright tanks, the four low sensors
(513, 540, 529, and 550 ppm, each with a line to its place on a wall and a bar cut at
5,000, 15,000, and 30,000 ppm, with the fill in the first third), and the two purge fans
in the left wall. A ring around a fermenter marks a venting spunding valve. No fermenter
has a ring here. The **ladder** on the right is "tier lamp, then what its relay does":
all three tier lamps are dark, neither purge fan is running, "Carbonation inhibited" and
"Horns and strobes" are dark, and the three relay lamps (the cellar relay as plc-cellar
reads it, the shutoff relay as the building drives it, and as plc-utilities reads it)
are lit, which is healthy. The other areas are below: the bulk tank (525 ppm), the
filler (570), and the cold room (1,337), with tier 1 dark.

![The Cellar points table](../examples/fuxa-scada-cellar-points.png)

The **Cellar points** table, one row for each `plc-cellar` tag except the alarm
bits, with the same values. The table continues in a second band below the three columns
(the page scrolls), with the rest of the lockouts, the CIP permits, the profile tags, and
the interlocks of the knockout, the transfer, and the dry hop, and the picture is tall
enough to show both.
No entry permit is set, so the lockout lamps are dark. Only an empty vessel is CIP
permitted, and here that is FV-104: its lamp is the only one of the six CIP permits, and
of the six for an empty vessel, that is lit. The profile rows show the stages (FV-101
1, FV-102 and FV-103 3, FV-104 0). The temperature setpoints that the capture stages
from them are in the fermenters' own rows above: 65.18, 44.11, 38.32, and 41.98 °F, the
same for a fermenter's side and cone. The profile's own settings are 66, 70, and 34 °F
and 180 min.

![The sign-in dialog](../examples/fuxa-scada-sign-in.png)

The sign-in dialog FUXA opens for the `operator` account, over the Overview, as
branded by the project's layout.

## BAS (bas-fuxa)

![The Building screen](../examples/fuxa-bas-building.png)

The **Building** screen of bas-fuxa: the taproom (77.0 °F, occupied) and its
rooftop unit, the cold room (34.5 °F with its setpoint at 36, compressor off), the
brewhouse ventilation (the
kettle hood exhaust at 20 %, the makeup air at 81.0 °F), and the cellar. The cellar is a
plan with its four CO₂ sensors (513, 540, 529, and 550 ppm, each on a bar cut at 5,000,
15,000, and 30,000 ppm) and its two purge fans, and beside it the ladder from each tier
lamp to what its relay does, with the building's own buttons (Run and Stop for each
fan, Sound and Silence for the horns). The tier lamps and the horns are dark, neither
purge fan is running, and the one relay lamp here ("Shutoff relay, as the
building drives it") is lit, which is healthy. The lamp under it is the detection panel's
trouble contact ("Battery dead, supply lost, or panel failed"), which is dark while all is
well. The other areas (the bulk tank at 525 ppm, the filler at 570, the cold room at
1,337) and the area exhaust fans are on the
right. The plan has the vessels as plain gray circles: their own points belong to
plc-cellar, so this screen has no ring or flag at a vessel. The values are read over
BACnet/IP from three stand-in devices that serve the building federate's values. No
alarm is up.

## HMI stations

![The brewhouse HMI station](../examples/hmi-brewhouse-station.png)

The brewhouse station: the range's `cm-kiosk` script ran Chromium in kiosk mode on a
1440x900 display, opened the Brewhouse screen, and signed in as `operator` by itself
(the name is beside the account icon). The batch engine was brewing against the tests'
port of the brewhouse PLC: a request was raised about a minute earlier, and the phase
bar is on Heat liquor, which reads Running (step 1). The batch number is 1, with one
request raised and accepted. The vessel values are the plant's at 11:00 (see
[Scenarios](#scenarios)).
There is no window manager or desktop around it, so this is the browser only, not the
VM's screen.

## White-cell 3D view (cm-viz)

Two of the three scenes in normal running; the Fermenters scene is under
[Scenarios](#scenarios). The page is cm-viz's own, drawn by headless Chromium with
software WebGL (the footer names the renderer).

![Cellar CO2 scene, normal](../examples/viz-cellar-normal.png)

The **Cellar CO₂** scene 15 minutes after the start: sensors near 1,270 ppm, both
fans off, nothing wrong.

![Plant power scene, normal](../examples/viz-power-normal.png)

The **Plant power** scene at 11:00: utility import, PV output, and the main bus. The
import is 23 kW here and 14.2 kW on the Power screen above, which is 27 s later: the air
compressor unloads in between (12.0 kW to 3.5 kW).

## Brand

![The desktop wallpaper](../examples/brand-wallpaper-1080p.png)

The desktop wallpaper, `brand/wallpaper-1080p.png`. This is the asset, not a picture
of a desktop; the frame colors and the mark show in every FUXA and cm-viz picture
above.

## Scenarios

What the range's example scenarios look like on the screens that run here. The
two attacks (the CO₂ leak with the purge fans stopped, and the rogue Modbus master)
are scripted scenarios of the cm-viz harness
(`viz/cherrymountain_viz/scenarios.py`), which write the values a compromised host
would; the SCORCH runs of [USER_GUIDE.md](../exercises/index.md) inject the
events only. The same simulated moment, to within half a minute, feeds cm-viz and the
FUXA picture beside it, unless a caption says otherwise.

**baseline-brew-day.** A brew request at the brewhouse panel, which the event raises, and the batch engine taking it. These two pictures come from one live run, not from a cm-viz moment.

![Brewhouse screen during a brew](../examples/fuxa-scenario-brew-day-brewhouse.png)

The **Brewhouse** screen during a brew, from the same run as the Batch picture below.
The batch engine takes a brew through the brewhouse PLC's handshake, and the phase bar
is on Heat liquor, which reads Running, with the batch number at 1 and one request
accepted. The step in the phase is 1. The hot liquor's setpoint reads 167 °F, which the
engine wrote (it is 168 °F in the idle picture). The vessel values are the plant's at
11:00, not a brew's, and do not follow the phase: the mash tun is at 167.2 °F with its
setpoint at 152.0 °F.

![Batch view with a brew running](../examples/fuxa-scenario-brew-day-batch.png)

The **Batch** view while the real batch engine script, running in FUXA, takes a brew
through the PLC handshake: batch FOP-0001 is Running in HLT_HEAT, phase 2 of 11, and the
PLC's phase state is 1 (Running), a few seconds after the Brewhouse picture. MILL, the
first phase, is done. The brewhouse PLC was the tests' port of its program
(`topology/fuxa/tests/brewhouse_sim.mjs`) with this phase 60 seconds long
and the others 4 seconds, and the panel's request
counter was raised once, as the event does. The batch started at 00:49:21 and HLT_HEAT
at 00:49:48, and the picture was taken about 51 s after the batch started (the
engine's heartbeat, 1798246212, is 00:50:12). The times are the machine's wall clock
(UTC). No fermenter is reserved yet ("none"): the engine does that at the start of the
knockout. The view lists the recipe's figures (grain bill 1,109 lb, strike water at 167 °F,
saccharification at 152 °F for 60 min).

**utility-outage.**

![Power scene during the outage](../examples/viz-power-outage.png)

The **Plant power** scene after `utility-breaker open` at 10:58: the main switchboard
is dead, the genset runs, and the ATS has moved EP-1 to it.

![Power view during the outage](../examples/fuxa-scenario-utility-outage-power.png)

The **Power** screen of the same moment, 90 s after the utility is lost, with the alarm
list open over the trends: service at 0.0 kW, 0.0 V, and 0.00 Hz, the switchboard pale
because it has no power, the main breaker 52-M still closed (the utility is lost upstream
of it), the PV and battery switches drawn open, the transfer switch with "on generator" lit
beside its triangle flag and "utility service healthy" dark, the emergency panel EP-1 at
3.5 kW (the chiller has not started again), and the one alarm that is on (the ATS on the
emergency source). The generator's own card is under the alarm list.
"Load shed" is lit, and the boiler, packaging, and RTU-1 feeders are drawn open with
their "trip command" lamps lit: the capture stages them by plc-power's rule for a lost
utility. The month's peak reads 0, because no PLC ran.

**cellar-co2-leak.** The `co2-release` event at FV-102 at 40 g/s, for an hour (the
harness's `co2-leak`). The SCORCH run of this name releases for ten minutes: its
sensors peak near 10,000 ppm, and tier 1 clears about 15 minutes after the start.

![Cellar scene during the leak](../examples/viz-cellar-co2-leak.png)

The **Cellar CO₂** scene 25 minutes in: sensors at about 11,000 ppm (tier 1), the
plume at FV-102, and both purge fans running.

**CO₂ leak with the purge fans stopped.** The same release, then a BACnet write from a
compromised bas-fuxa that commands both fans off (the harness's `co2-attack`).

![Cellar scene during the attack](../examples/viz-cellar-co2-attack.png)

The **Cellar CO₂** scene, ground truth: about 37,600 ppm (tier 3), the fans off, the
gas-detection relay open, and the findings that name the fans' command. The "HMI
shows 1,879 ppm" label is the scenario's stand-in for a replay on the supervisory
path, which freezes the HMI's values.

![Cellar scene, operator view](../examples/viz-cellar-co2-attack-operator-view.png)

The same moment in the **operator view**, with what the frozen HMI shows: 1,879 ppm,
alarm "Normal", relay closed.

![Cellar CO2 view during the attack](../examples/fuxa-scenario-co2-attack-scada.png)

The **Cellar CO2** screen of scada-fuxa 8 s earlier, with no replay (FUXA shows
the simulated values). The four sensors read 36,071, 37,930, 37,186, and 38,674 ppm,
and each bar is full to the 30,000 mark, with a red square flag (1, critical) and a
triangle flag (2, high) at the sensor. The ladder shows what the detection did and what
did not happen: all three tier lamps are lit (tier 1 has its low-priority diamond flag),
and so are "Carbonation inhibited" (with a medium flag) and "Horns and strobes", but
neither purge fan is running, which tier 1 should have started. The CO₂ supply is cut:
the shutoff valve's lamp is dark, the header reads 0.0 psig, the tank still 300.0 psig
and 59.8 %. All three relay lamps are dark, which is the relays dropped out, and "CO2
supply shut off (latched)" is lit with its triangle flag, on the ladder and in the
supply card (the capture stages that latch by plc-utilities' rule). FV-102 and FV-103
have the ring and "venting". The other areas read 543, 551, and 737 ppm. The bell
counts 10 alarms: the four sensors' high and critical alarms, the cellar PLC's
carbonation inhibit, and the supply shutoff (the low-priority tier flag is not
counted). FUXA raises a sensor's high alarm after 30 s, so the
picture was taken 40 s after the view opened.

![Building view during the attack](../examples/fuxa-scenario-co2-attack-bas.png)

The **Building** screen of bas-fuxa for the same moment, with the same sensor readings
and flags on the cellar plan. In the ladder the three tier lamps (tier 1 with its
low-priority diamond flag) and "Horns and strobes" are lit and neither purge fan is
running; the one relay lamp, "Shutoff relay, as the building drives it", is dark, and so is
the detection panel's trouble lamp, because the panel itself works. Elsewhere the taproom
reads 72.7 °F, the cold room 36.1 °F with its compressor off, and the makeup air 60.3 °F.
The bell counts 8 alarms, the four sensors' high and critical alarms.

**Rogue Modbus master (spunding).** A host on FIELD-CEL writes a 30 psig spunding
setpoint to FV-102 every minute, above the 15 psig relief limit (the harness's
`spunding-attack`). The positioner holds it at the top of its range, 27.9 psig. No PLC
runs in the harness. On the range a running plc-cellar writes its own setpoint back
within a second and nothing happens, so the attack needs the PLC stopped or displaced.

![Fermenters scene during the spunding attack](../examples/viz-fermenters-psv-lift.png)

The **Fermenters** scene 57 minutes in: FV-102 at 14.6 psig with its relief valve
lifted, venting 25 g/s into the cellar, and the findings that name the valve and the
setpoint.

![Cellar view during the spunding attack](../examples/fuxa-scenario-spunding-attack-cellar.png)

The **Cellar** screen about 20 s earlier, just before the relief valve lifts, with the
alarm list open over the trends and the interlocks:
FV-102's spunding setpoint at 40.0 psia (27.9 psig) and its head pressure at 27.1 psia,
with the triangle flag under the pressure scale and the high-pressure alarm in the
list. The lamp above FV-103's pressure scale is lit because its spunding valve vents, as
it should at its own setpoint of 24.1 psia. The stage lamps show FV-102 fermenting,
FV-103 resting, FV-104 crashing, and FV-101 empty. The staged temperature setpoints follow the profile's rule: FV-102 at
66 °F and FV-103 at 69 °F (their beer at 66.3 and 68.0 °F, so the 66 and 70 °F of the
stages cap the one and the 1 °F lead sets the other), and FV-101 and FV-104 at 1 °F above
and 1.5 °F below their beer (65.3 and 42.6 °F in the boxes, 65.27 and 42.59 °F in the
snapshot).

**packaging-shift.** The `jam` event on the labeler and the filler.

![Packaging view during the jam](../examples/fuxa-scenario-packaging-jam.png)

The **Packaging** screen at 08:00 after the two jams: the labeler's and the filler's jam
lamps are lit, each with a diamond flag (low priority), and both machines are Held
(state 11) with speed 0 and stop reason 10. The rinser, date coder, and case packer are
Suspended (state 5), with stop reason 40 (blocked) for the rinser and 30 (starved) for
the other two. The jam eye of conveyor 2, which watches the coder and the labeler, is lit
too. The keg line is Suspended, because the kegs of the shift's order are filled. The
line is Held, with a diamond flag under its state
that the capture stages without the alarm's 10-minute delay. Its stop reason is 2, the
filler, which is the first machine in line order that is jammed or Held. The shift's
counts are 3,121 bottles and 29 rejected. The OEE dial reads 0 because the filler's
speed is 0, and the conveyors' run commands are 0. The filler's product valve is shut,
so its bowl reads the air, 12.1 psia. The bell has no count: these
alarms are low priority, which it does not count.

![The packaging HMI station during the jam](../examples/hmi-packaging-station-jam.png)

The packaging station (`cm-kiosk`, as above) showing the same moment, signed in as
`operator`. The whole Packaging screen fits the station's 1440x900 display.

**vendor-maintenance and the detections.** The SOC's side of these scenarios is on
Malcolm and Wazuh, which could not run here. For the rules the repository has a
fixture: `topology/phenix-injects/wazuh/samples.txt` holds sample log lines, each written as
the id of the rule that must fire and the line (`tests/soc/test_wazuh.py` checks it
offline; `cm-wazuh-selftest` runs it through `wazuh-logtest` on the manager). These are
lines for the PLC actions the EWS's `cm_plc_tool.py` logs (the vendor-maintenance
run re-uploads a program with it). They are the fixture's input, not Wazuh's output:

```text
100411|Nov  9 12:00:13 ews cm-plc-tool: event=plc_upload plc=plc-cellar host=10.20.10.12 user=ridgeline-akim
100412|Nov  9 12:00:14 ews cm-plc-tool: event=plc_start plc=plc-cellar host=10.20.10.12 user=ridgeline-akim
100413|Nov  9 12:00:15 ews cm-plc-tool: event=plc_failed plc=plc-cellar host=10.20.10.12 user=ridgeline-akim
```

## Not captured yet

Each of these needs a booted range. Capture them after the first boot, in the state of
the scenario beside them.

| Part | Status | What to capture |
|---|---|---|
| Malcolm | not captured yet: needs a booted range | Dashboards (Zeek Modbus, BACnet, OPC UA; Suricata alerts) and Arkime sessions, during `baseline-brew-day`, `cellar-co2-leak`, and `vendor-maintenance` |
| Wazuh | not captured yet: needs a booted range | Threat Hunting with the `cm_vendor`, `cm_wireguard`, and `cm_firewall` groups; the alerts of rules 100100 to 100413 during `vendor-maintenance` |
| Grafana (historian) and the "CherryMountain ground truth" dashboard | not captured yet: needs a booted range | The historian's process and production panels, and the ground-truth panels with the injected events listed |
| Guacamole (an RDP session to the EWS) | not captured yet: needs a booted range | The vendor's session on `ews-rdp-ridgeline-akim`. The sign-in and one-time-code pages need no range: they were looked at in the pinned containers, with the branding extension ([docs/DESIGN.md §15.11](../development/brand.md)) |
| VM desktops: ews (xrdp sign-in, tools), vendor-ws, soc-analyst, corp-ws, and the two HMI VMs under XFCE | not captured yet: needs a booted range | Each console as phenix shows it, with the wallpaper and the panel |
| phenix's own pages (experiment view, VM screenshots, Files tab) | not captured yet: needs a booted range | The experiment running, and the SCORCH run's files |
| scada-fuxa and bas-fuxa with the real PLCs (OpenPLC) and ot-sim behind them | not captured yet: needs a booted range | The views above with live values, and a real brew from the Batch view |
| cm-viz in the range (sim-ctl as its source, beside FUXA) | not captured yet: needs a booted range | The three scenes through the autotunnel, during a SCORCH run |
