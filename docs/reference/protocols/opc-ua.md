---
description: OPC UA in the range - SCADA to the brewhouse PLC on port 4840, a read with uaread from the EWS, the anonymous operator session, and the detections.
tags:
  - role:red-team
  - role:blue-team
  - protocol:opc-ua
  - component:openplc
  - component:fuxa
  - zone:ctrl
---

# OPC UA

One PLC speaks OPC UA: `plc-brewhouse`. It's how the FUXA batch engine starts each phase of a
brew.

## Who talks to whom

| Client | Server | Network | What for |
|---|---|---|---|
| `scada-fuxa` | `plc-brewhouse` (10.20.10.11), TCP 4840 | OPS to CTRL, through `fw-ot` | Polling, setpoints, and the batch engine's phase commands |
| `ews` | The same | OPS to CTRL, through `fw-ot` | Engineering |

The endpoint is `opc.tcp://10.20.10.11:4840/openplc/opcua`, and the nodes are named after the
tags: `ns=2;s=BH.HLT.TT01.PV`.

## Try it

On the EWS:

```shell
# Read the hot liquor tank's temperature. 1680 is 168.0 °F.
/opt/ews-venv/bin/uaread -u opc.tcp://10.20.10.11:4840/openplc/opcua -n "ns=2;s=BH.HLT.TT01.PV"
```

## What the SOC sees

| Detection | Fires on |
|---|---|
| Suricata 9000141 | An OPC UA session to `plc-brewhouse` from a host other than `scada-fuxa` or the EWS |
| Suricata 9000142 | An OPC UA WriteRequest to `plc-brewhouse` from a host other than `scada-fuxa` or the EWS |

A brew raises neither: it's all `scada-fuxa`.

## Traps

- **An anonymous session gets the operator role.** FUXA connects without a user, so anybody
  who reaches port 4840 can write the brewhouse's 10 read-write tags. That's a decision
  ([Risks](../../range/risks.md#decided-on-purpose)), and the conduit matrix is what limits
  who can reach the port.
- **`STATUS:RUNNING` doesn't mean OPC UA answers.** After a stop and start, the OPC UA server
  answered 9 to 27 seconds later than the PLC's status said `RUNNING`.
