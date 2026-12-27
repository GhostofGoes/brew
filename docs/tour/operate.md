---
description: Read the scada-fuxa screens, sign in as the operator, change setpoints, acknowledge alarms, and learn the clock the plant runs on.
tags:
  - role:operator
  - role:red-team
  - component:fuxa
  - zone:ops
---

# Operate the plant

Open `http://localhost:11881`. This is scada-fuxa, the process SCADA of the brewery, and it
opens on the **Overview**: the whole plant on one screen, with product moving from left to
right.

![The Overview screen of scada-fuxa, with the brewhouse, cellar, and packaging line from left to right](../examples/fuxa-scada-overview.png)

Click a panel to open its area: **Brewhouse**, **Cellar**, **Packaging**, **Utilities**,
**Power**, or **Cellar CO2**. The menu on the left has the same screens and the **Batch** view.
It also has a **points** table for each controller (**Cellar points**, for example) with every
tag of that controller.

`ci` has the Cellar screen only. To open a view directly, use
`http://localhost:11881/home?viewName=Cellar`.

## How to read a screen

The screens follow the high-performance HMI idea: **gray is normal.** A screen with no problem
has no red and no yellow on it.

- **Color shows what's in a vessel or a pipe:** brown wort, gold beer, blue water, orange hot
  liquor, teal glycol, pale gray steam, green CO₂, and purple cleaning solution. A fermenter
  changes from brown to gold while its extract falls.
- **Blue means on:** a pump or a fan that runs, a valve that's open, or a lamp whose text is
  true. A fan that runs turns, and a pipe with flow shows the flow in motion.
- **Breakers and wires:** a closed breaker is a dark square. A wire is dark while it has power
  and pale while it has none, so in an outage the switchboard is pale although its breaker is
  closed.
- **A flag is an alarm.** It sits beside the value that it belongs to. A red square with a 1 is
  critical. A triangle with a 2 is high. A yellow triangle that points down with a 3 is medium.
  A blue diamond with a 4 is low. Hold the pointer on a flag to read the text of the alarm. The
  list in the header has all the alarms.
- **A scale shows where a value is.** The shaded band is the normal range, and a line across
  the scale, at an end of the band or outside it, is an alarm limit. The black pointer is the
  value, and the hollow triangle on the left is the setpoint.
- **The band above the bar of the 15-minute demand** goes up to the demand target that is
  set. The small tick on the band is the design value of the target.
- **A CO₂ sensor has a bar** with marks at the three tiers (5,000, 15,000, and 30,000 ppm).
  Each third fills while the reading goes through it, so a bar that reaches the first mark is
  at tier 1.
- **On Cellar CO2, each tier is a lamp.** Under the lamp, the screen shows what the relay of
  the tier does and whether that happened: the purge fans, the carbonation inhibit, the horns,
  and the supply shutoff. **A lit tier above an effect that isn't lit means the safety action
  didn't happen.**
- A green ring around a fermenter on the plan of the cellar means its spunding valve vents.
- A white box is a value that you can change, and a button is a command. You can only read a
  value that has neither.
- A trend shows the last hour.

![The Cellar screen, with four fermenters and two bright tanks](../examples/fuxa-scada-cellar.png)

## What you can do

**Look.** Fermenter temperatures on the Cellar screen change in less than a minute. If the
values never change, the simulation doesn't reach the PLCs
([Troubleshooting](../get-started/troubleshooting.md#nothing-moves-in-fuxa)).

**Change a value.** Without a login, FUXA only shows values. Click the account icon at the top
right, or try to write a value, and FUXA opens its sign-in box. Sign in as `operator`
([Passwords](../reference/passwords.md)). The sign-in lasts 12 hours.

![The FUXA sign-in dialog over the Overview screen](../examples/fuxa-scada-sign-in.png)

The screens have a box or a button for the values that an operator changes most, and a points
table has a box beside every value that you can write. Type the value and press Enter. Type
engineering values (`66.0` for 66 °F). Bits take `1` or `0`. **Type the temperatures of the
brewhouse in whole degrees**, because FUXA drops the decimals that it writes to that PLC.

**Acknowledge an alarm.** Sign in as `operator`, then open the alarm list in the header. Every
alarm except those of the lowest level stays until someone acknowledges it. Without a login,
FUXA only shows the alarms.

**Edit the screens.** Only `admin` can open the editor (`/editor`).

## Operator actions

| To do this | Do this | On view |
|---|---|---|
| Change the temperature of a fermenter | Press **By hand** under that fermenter, then type in its **side** and **cone** boxes (`CEL.FV101.TT01.SP` and `TT02.SP`). **Profile on** gives it back to the fermentation profile of the PLC | Cellar |
| Change the temperature or carbonation of a bright tank | Use the **set °F** and **vol** boxes under the tank | Cellar |
| Change the fermentation profile for every fermenter | `CEL.PROFILE.TC01.SP` (fermenting, 66), `TC02.SP` (rest, 70), `TC03.SP` (crash, 34), `KC01.SP` (rest minutes, 180) | Cellar points |
| Brew | Press the **Start** button ([Brew a batch](brew.md)) | Batch |
| Run one brewhouse phase by hand, only while the Batch view says Idle | `BH.BATCH.XC01.PHASE` (1 to 10), then `BH.BATCH.XC01.CMD` (1 start, 2 hold, 3 restart, 4 abort, 5 reset) | Brewhouse points |
| Start a cleaning (CIP) circuit | Put the swing panel on the vessel with the `cip-panel` event ([Events by hand](../exercises/events.md)). Then type the circuit (1 to 7) in **Circuit**, and press **Start**. **Hold**, **Resume**, and **Abort** are beside it (`UTL.CIP.XC01.CIRCUIT` and `XC01.CMD`). See [the notes on CIP](#cleaning-cip) below | Utilities |
| Use a vessel again after a wash | Swing the panel away with the `cip-panel` event and `"circuit":"none"`. While the CIP line is on a vessel, it takes no wort, no beer, and no hops | - |
| Send a knockout into a fermenter by hand, or move one when its fermenter is lost | Type the fermenter (1 to 4) in **Knockout into fermenter** (`CEL.KO.XC01.SEL`). The inlet opens when the lamp **May take wort** is on, and the words under the box say why it doesn't. See [the notes on the knockout](#knockout-by-hand) below | Cellar |
| Dry hop a fermenter | Type the fermenter in **Dry hop into**, then press **Dose**. The PLC purges the hop port with CO₂ for 3 minutes, then doses 60 lb in 60 s. The words under the box say when it refuses, and why. Each dose needs a new selection (`CEL.DHS.XC01.SEL`, `CEL.DH.XC01.CMD`) | Cellar |
| Start or stop the packaging line outside its shift | Press **Reset**, then **Start**. Press **Stop** to stop it (`PKG.LINE.PACKML.CMD` 1, 2, 3) | Packaging |
| Keep the packaging line stopped during its shift | Press **Hold**, and **Unhold** to release it. A **Stop** lasts about two minutes, because the operator of the line starts the line again | Packaging |
| Change the speed of the line | Use the **Speed setpoint** box | Packaging |
| Mark a vessel entry permit | `CEL.ENTRY.HS01.ENTRY` to `HS06`, `BH.ENTRY.HS01.ENTRY`, `HS02`. The Cellar and Brewhouse screens show which vessels are locked. A locked cellar vessel also takes no wort and no hops, and the transfer pump doesn't run on a route over it | Cellar points, Brewhouse points |
| Reset the CO₂ supply shutoff after a gas alarm or a failure of the gas detection | Press **Reset** in the CO₂ supply panel (`UTL.CO2.XC01.RESET`). The PLC accepts it after the detection relay is healthy for 60 s | Utilities |
| Change the demand target, or mark tomorrow as a brew day | Use the **Target kW** box (50 to 600; 180, the design value, at the start and after a restart of the PLC). Use **Set** and **Clear** beside Brew day | Power |
| Take the battery off line, or bring it back | Press **Off** or **On** beside the battery. The PLC remembers it over a restart | Power |
| Close the main breaker after an overcurrent trip | Remove the cause, then press **Reset 52-M** | Power |

Some of these have fine print:

- **An entry permit doesn't mean the vessel is safe.** Locked doesn't mean that the vessel is
  empty, vented, or safe to enter: the PLC takes a permit for a full vessel too.
- **An outage needs no CO₂ reset.** The gas detection has a battery for 24 hours, and the
  supply opens again when the generator runs. If the supply is shut off after a short outage,
  the battery of the detection is dead: look at the lamp of the detection panel on the
  **Building** screen of bas-fuxa ([The building](building.md)).
- **The demand alarm follows the target.** So does the band on the bar. If the alarm
  **Demand above the target** is on, a higher target ends it after 5 minutes. While the target
  isn't 180, the low alarm **The demand target is not the design value** stands. Set the
  target back after the day. If nobody changed it on purpose, set it back at once and report
  it.

### Cleaning (CIP)

A wash takes 30 minutes and keeps its circuit until it ends. The start is refused while the
cellar vessel of the circuit isn't empty and vented (a lamp for each vessel on **Cellar**), or
is locked for entry. The cellar crew drains and vents a bright tank that is down to 6 % in ten
minutes when the panel is on it.

The wash is held with its pumps off (**Held: return flow or route lost**, an alarm) if its
return flow isn't proven in 30 s, if its panel or entry permit changes, or if beer or wort goes
into its vessel. Correct the route, then press **Hold** and **Resume**. Press **Abort** when
there's beer or wort in the vessel.

A wash that stands for more than an hour is recorded as not verified. Press **Abort**, and
start it again.

### Knockout by hand

The batch engine picks the fermenter for its own brews, so you need this only outside a batch,
or when a fermenter is lost in the middle of one.

**Select a fermenter whose lamp Empty and vented is on too.** A full fermenter in its first
days also shows **May take wort**, and the wort that finds no room goes to the drain.

In a batch, the engine accepts your selection only when its own fermenter can take no more
wort, and only of an empty one.

## The plant runs on a clock

Nobody has to push buttons for the plant to do things. It has a schedule, in simulated local
time:

- The clock starts on a **Wednesday at 04:30**.
- Brew days are Monday and Wednesday at 05:00.
- The packaging shift is 06:00 to 14:30 on weekdays. It fills 4,800 bottles and 27 kegs, one
  bright tank of beer, and then the line stops, after about three hours.
- The power PLC exercises the generator on Wednesdays at 10:00.

The cellar crew (a part of the simulation) racks finished fermenters, keeps the serving tank
filled, and cleans emptied vessels when the plant needs it.

You don't start the packaging line. Its operator, also a part of the simulation, presses Reset
and Start at the panel of the line at 06:00, or later when there's no beer yet, and Stop after
the last bottle, or at 14:30. The operator also starts the line again when it stood stopped
for two minutes before that. After the operator stopped the line, you can start it again, and
it runs as long as there's beer.

**Fermentation runs 48 times faster than real time**, so a fermentation of two weeks takes
about seven hours. Everything else runs in real time.

## The other screens

![The Brewhouse screen while wort runs off to the kettle](../examples/fuxa-scada-brewhouse.png)

![The Packaging screen with the bottling line in Execute](../examples/fuxa-scada-packaging.png)

![The Utilities screen with glycol, steam, air, CO2, water, and the CIP skid](../examples/fuxa-scada-utilities.png)

![The Power screen with the PV, the battery, the generator, and the feeders](../examples/fuxa-scada-power.png)

![The Cellar CO2 screen with the supply, the cellar plan, and the ladder of tiers](../examples/fuxa-scada-cellar-co2.png)

![The Cellar points table with one row for each tag of plc-cellar](../examples/fuxa-scada-cellar-points.png)

These pictures come from the real FUXA server running the range's generated project, against
an offline simulation and no PLC. That's why a few values that a PLC computes read 0.
[About the screenshots](../reference/screenshots.md) says what's staged in each one.

Next: [Brew a batch](brew.md).
