---
description: BACnet/IP in the range - the building controllers on UDP 47808, why two BBMDs are needed, a read and a command with BAC0 from the EWS, and the detections.
tags:
  - role:red-team
  - role:blue-team
  - protocol:bacnet
  - component:bacnet-stack
  - component:ot-sim
  - component:fuxa
  - zone:bas
---

# BACnet

The building speaks BACnet/IP: the taproom's rooftop unit, the cold room, and the ventilation
controller with its CO₂ detection. **That last one makes BACnet a life-safety protocol here.**

## Who talks to whom

| Client | Server | Network | What for |
|---|---|---|---|
| `bas-fuxa` | `bas-rtu-taproom` (.20), `bas-coldroom` (.21), `bas-vent` (.22) | Inside BAS, 10.30.10.0/24 | The building's own HMI: reads and commands |
| `scada-fuxa` | `bas-vent` | OPS to BAS, through `fw-ot` and the BBMDs | Read-only: the CO₂ readings on the SCADA screens |
| `ews` | The BAS devices | OPS to BAS, through `fw-ot` | BAS engineering |

All on UDP 47808.

### Why there are two BBMDs

BACnet finds devices with a broadcast (Who-Is), and a broadcast doesn't cross a router. So a
BBMD on each side (`ot-svc` in OPS and `bas-bbmd` in BAS) carries the broadcasts across
`fw-ot`. [Building](../../range/building.md) has the details.

## Try it

From the EWS, with BAC0 (run it with `/opt/ews-venv/bin/python`):

```python
import asyncio, BAC0

async def main():
    async with BAC0.start(ip="10.20.30.12/24") as bacnet:
        print(await bacnet.read("10.30.10.22 analogInput 1 presentValue"))         # cellar CO2 sensor 1, ppm
        await bacnet._write("10.30.10.22 binaryOutput 1 presentValue active - 8")  # purge fan 1 on, priority 8
        await asyncio.sleep(15)                                                    # the command reaches the fan, and its status comes back
        print(await bacnet.read("10.30.10.22 binaryInput 1 presentValue"))         # fan 1 status: active
        await bacnet._write("10.30.10.22 binaryOutput 1 presentValue null - 8")    # give the fan back
```

`_write` is BAC0's awaitable write. Its `write` only queues the request for later.

**The last line matters.** A BACnet command holds its priority slot until somebody
relinquishes it (`null`). That's "give the fan back" in the example.

## What the SOC sees

| Detection | Fires on |
|---|---|
| Suricata 9000113, 9000114 | A WriteProperty or WritePropertyMultiple from a host other than `bas-fuxa` or the EWS |
| Suricata 9000115, 9000116 | The same, relayed in a Forwarded-NPDU |
| Zeek `BACnet_Write_Unexpected` | A write request from a host that isn't on the writer list |
| Zeek `BACnet_BBMD_Management` | A read, write, or delete of a BBMD's tables, or a foreign-device registration, from anything but the two BBMDs |
| Zeek `BACnet_Forwarded_NPDU_Unexpected` | A Forwarded-NPDU from a host that isn't one of the two BBMDs |
| Zeek `BACnet_Cross_Zone_Unexpected` | UDP 47808 between two subnets outside the BACnet rows of the conduit matrix |

## Traps

- **A write from `bas-fuxa` raises nothing**, because it's the trusted writer. That's the
  whole [purge fans exercise](../../exercises/co2-fans-stopped.md).
- **The Suricata rules match at fixed offsets**, so a routed or segmented request evades them.
  Zeek's notice parses the request and doesn't have that problem.
- **FUXA marks a BACnet device "connected" on the first I-Am from anything**, including the
  BBMD's own. Read a value before you believe it.
- A BBMD's tables can be rewritten over the network. That's what `BACnet_BBMD_Management`
  is for.
