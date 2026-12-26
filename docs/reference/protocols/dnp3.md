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

- **Baseline:** two analog setpoints (the PV limit, analog output 1, and the battery dispatch,
  analog output 3) and two enables (PV and battery, binary outputs 4 and 5).
- **Not in the map: everything else.** The trips of the main breaker and the feeders (binary
  outputs 0 to 3), the site's own enable of the battery (binary output 6), and the setpoints of
  `plc-power` (analog outputs 0 and 2) aren't there. `rtu-der` answers a Select or a Direct
  Operate of one with status 12 (out of range), and writes no register.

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
| Suricata 9000137 | A binary control (CROB) from `utility-derms`. A DER enable is the baseline. Check the next row |
| Suricata 9000138, 9000139, Zeek `DNP3_Control_Outside_Map` | A CROB on any index but 4 and 5, **from any host, the utility included**. The gateway refuses it |
| Suricata 9000144 | A setpoint on any index but 1 and 3, from any host. Refused too |

## Traps

- **A refused command still alerts.** Nothing in the plant changes, but nobody who runs the
  DERMS as agreed sends one. So the alert means somebody tried.
- **The utility can still hurt.** It can take the PV and the battery off line, curtail the PV
  to 0 %, and order the battery to charge or discharge at its rating. A DNP3 cold restart
  (function 13) writes 0 to the four outputs, and no rule alerts on it.
- **The Suricata rules test the first point of each object of a request**, and Zeek's DNP3
  parser reads nothing more of a connection after the first analog setpoint in a request
  ([Monitoring](../../range/monitoring.md#baseline-detections)).
- **The tunnel is the only authentication.** The outstation answers anyone who reaches it, so
  whoever is inside the IPsec tunnel is the utility.
- No DNP3 command opens the main breaker any more. What can is in
  [Power](../../range/power.md#the-utility-der-link), and telling that from a real outage is
  the [utility outage exercise](../../exercises/utility-outage.md).
