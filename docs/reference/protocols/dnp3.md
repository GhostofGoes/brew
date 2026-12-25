---
description: DNP3 in the range - the utility's master to the site's DER gateway on TCP 20000 over IPsec, what's baseline, what isn't, and the detections.
tags:
  - role:red-team
  - role:blue-team
  - protocol:dnp3
  - protocol:ipsec
  - component:ot-sim
  - zone:derlink
  - zone:util
---

# DNP3

DNP3 is the utility's protocol. There's exactly one conversation: the utility's DERMS polls
the site's DER gateway, and sometimes tells it what to do.

## Who talks to whom

| Master | Outstation | Network | What for |
|---|---|---|---|
| `utility-derms` (192.0.2.10) | `rtu-der` (10.20.15.10), TCP 20000 | UTIL to DERLINK, in an IPsec tunnel between `util-rtr` and `fw-edge`, then through `fw-ot` | Telemetry from the PV, the battery, and the main relay, and the utility's dispatch |

The outstation address is 1024 and the master is 1. `rtu-der` is an ot-sim device: a DNP3
outstation on one side, and a Modbus client to `pv-inverter`, `bess-pcs`, and `relay-main` on
the other.

## What's normal

- **Baseline:** analog setpoints (the PV and battery limits, and a battery dispatch) and two
  enables (PV and battery, binary outputs 4 and 5).
- **Not baseline: a CROB on binary outputs 0 to 3.** Output 0 is the main breaker, and 1 to 3
  are the feeders. The utility has no business opening them.

[Power](../../range/power.md#the-utility-der-link) has what each command does to the plant.

## Try it

**The EWS has no DNP3 client**, and that's realistic: the only master is the utility's. To
see DNP3, look at the traffic. In `full`, that's the DNP3 dashboard in Malcolm
([The SOC](../../tour/soc.md)).

The point map is `topology/plant/generated/full/dnp3/rtu-der.json` in the repository.

## What the SOC sees

| Detection | Fires on |
|---|---|
| Suricata 9000130 to 9000133 | A DNP3 Select, Operate, or Direct Operate from a host other than `utility-derms` |
| Suricata 9000134 to 9000136 | An analog setpoint from `utility-derms`. This is the baseline, at a low priority |
| Suricata 9000137 | A binary control (CROB) from `utility-derms`: a DER enable, or a breaker. Check the next row |
| Suricata 9000138, 9000139, Zeek `DNP3_Breaker_Command` | A CROB on the main breaker or a feeder, **from any host, the utility included** |

## Traps

- **The map exposes the breakers to the utility.** Every FIELD-PWR point is mapped, so the
  utility's master can trip the plant. That's recorded as a real gap
  ([Risks](../../range/risks.md)), and today it's detected, not prevented.
- **The tunnel is the only authentication.** The outstation answers anyone who reaches it, so
  whoever is inside the IPsec tunnel is the utility.
- Opening the main breaker over DNP3 looks like an outage. Telling the two apart is the
  [utility outage exercise](../../exercises/utility-outage.md).
