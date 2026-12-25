---
description: How long each layer of the range takes to boot, and five checks that tell you the VMs, the simulation, and the provisioning are healthy.
tags:
  - role:range-builder
  - component:phenix
  - component:helics
---

# Wait, then check health

The VMs start in layers, and each layer waits for the one before it: routers, the simulation,
field devices, PLCs, then FUXA. Every start is a first boot, because phenix builds the disk of
each VM again from its image. Give the range time.

| What | Time after its VM starts |
|---|---|
| Routers (VyOS) | 2 to 3 min |
| Simulation and field devices | 2 to 4 min |
| PLCs (each compiles its program) | 3 to 8 min |
| FUXA | 2 min after its PLCs |
| Wazuh (`full`) | 5 to 10 min |
| Malcolm (`full`) | 10 to 15 min |

The commands below use the experiment name of `ci`. Swap in yours
([the names](start.md)).

## 1. Make sure the VMs run

```shell
docker exec phenix phenix vm info cherrymountain-ci
```

Or open `http://<host>:3000/experiment/cherrymountain-ci`. Each VM is a row of the table, and a
row with a live screenshot is a VM that booted.

## 2. Look at the state of health

SoH is the set of checks that phenix runs on the VMs of an experiment. Open
`http://<host>:3000/soh/cherrymountain-ci`. The checks start about 10 minutes after the last VM
starts, so the page stays empty for a while. A first pass that fails only on the PLCs or on
Malcolm is normal, because they were still starting. Run the checks again with:

```shell
docker exec phenix phenix experiment trigger cherrymountain-ci running soh
```

## 3. Make sure the simulation runs (lite and full)

Start the [tunneler](connect.md) first, then run this on your computer:

```shell
curl -s http://localhost:18080/api/v1/health
```

`"status": "ok"` with a `sim_time` that increases means every part of the simulation joined and
runs. `"starting"` means one part didn't join. `"degraded"` means a part stopped, and `silent`
names it. See [Troubleshooting](troubleshooting.md).

## 4. Read what the app of the range saw

Every five minutes, the app examines the provisioning of every VM and reads the key figures of
the plant.

```shell
docker exec phenix phenix config get experiment/cherrymountain-ci -o json | python3 -c '
import json, sys
status = json.load(sys.stdin).get("status") or {}
app = (status.get("apps") or {}).get("cherrymountain") or {}
print("provisioned:", app.get("provisioned"), app.get("error", ""))
for host, check in sorted((app.get("provisioning") or {}).items()):
    print(host, check["state"], check.get("detail", ""))'
```

The first line gives `provisioned: n/m`. The two numbers are equal when every host is ready.
Then each host has a line with `provisioned`, `pending`, `failed`, or `unreachable`. The app has
nothing to examine on a `not-checked` host, and doesn't count it.

Before the first examination, the first line says `None` and no host follows. A name after
`None`, such as `TypeError`, is an error of the app in its last examination. The app tries again
after five minutes. If the name stays, read `docker logs phenix`.

## 5. Make sure the mirror option is set (full)

This command must print `"dfDefault": "set"`:

```shell
docker exec phenix phenix config get experiment/cherrymountain-brewery -o json | grep dfDefault
```

## If a VM never checks in

If one VM never starts its control connection, every VM that waits for it stays down, and SoH
never begins. phenix has no timeout there. Open the console of that VM
([Connect](connect.md#more-about-the-tunneler-and-the-phenix-page)) and look for the cause.

Next: [Connect from your own computer](connect.md).
