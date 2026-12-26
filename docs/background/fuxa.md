---
description: What FUXA is, how the range's two servers are generated instead of drawn, who may do what on them, and the API call that replaces a whole project.
tags:
  - role:operator
  - role:range-builder
  - role:red-team
  - component:fuxa
  - protocol:modbus
  - protocol:opc-ua
  - protocol:s7
  - protocol:bacnet
---

# FUXA

[FUXA](https://github.com/frangoteam/FUXA) is a web-based SCADA and HMI: a Node.js server that
polls devices, evaluates alarms, logs history, and serves screens to any browser. Normally you
draw those screens in its editor.

## What it does here

There are two servers, both on the 1.3.6 release.

- **`scada-fuxa`** is the process SCADA. It reads the five PLCs over Modbus, OPC UA, and S7,
  and reads the CO₂ objects of one building controller over BACnet.
- **`bas-fuxa`** is the building front end, reading three BACnet controllers.

The two operator stations (`hmi-brewhouse` and `hmi-packaging`) are browsers in kiosk mode
pointed at `scada-fuxa`.

**Nobody drew the screens.** Both projects are generated from `plant.yaml` by
`topology/fuxa/build_project.py`: the devices, the tags, the alarms, and every graphic. So
don't edit a project in FUXA's editor and expect it to last. Change the model and regenerate
([Regenerate and test](../development/regenerate.md)).

`scada-fuxa` also runs **the batch engine**, a server script that sequences the brewhouse's
ISA-88 phases from the recipe ([Tour: brew a batch](../tour/brew.md)).

## Who may do what

| Who | Can |
|---|---|
| A guest (any client with no session) | See every view and alarm. Write nothing |
| `operator` | Write tags from a view, and acknowledge alarms |
| `admin` | Open the editor and use the project, users, and settings APIs |

[Passwords](../reference/passwords.md) says where the passwords are.

## Behaviors that matter

- **`POST /api/project` replaces the whole project.** It clears everything first.
- **The HMI kiosks are signed in as `operator`, always.** Anyone at an HMI console is the
  operator.
- **"Connected" means less than you'd think for BACnet.** FUXA reports a BACnet device as
  connected on the first I-Am from anything, so health checks read a tag value.
- **FUXA keeps the last value of a tag whose device stopped answering.**
- **The alarms FUXA evaluates itself have no deadband**, so near the limit they chatter. That's
  the 18 alarms on building-controller values.

## Learn more

- [Tour: operate the plant](../tour/operate.md) for how to read a screen
- [Control system](../range/control.md#fuxa) for the design
- [frangoteam/FUXA](https://github.com/frangoteam/FUXA)
