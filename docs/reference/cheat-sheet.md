---
description: One printable page for a running range - start and stop, the tunneler's ports, where the passwords are, the events, the scripted runs, and the addresses.
tags:
  - role:range-builder
  - role:operator
  - role:red-team
  - role:blue-team
---

# Cheat sheet

One page to print and keep beside the keyboard. It prints without the navigation, so
Ctrl+P is all it takes.

**Every command runs on the phenix host**, unless it says "your computer".

## Experiment names

| Variant | Experiment | Config |
|---|---|---|
| `ci` | `cherrymountain-ci` | `-b cherrymountain-ci -c phenix-ci.yml` |
| `ferrofire` | `cherrymountain-ferrofire` | `-b cherrymountain-ferrofire -c phenix-ferrofire.yml` |
| `lite` | `cherrymountain-lite` | `-b cherrymountain-lite -c phenix-lite.yml` |
| `full` | `cherrymountain-brewery` | (the default) |

## Start, stop, remove

```shell
T=cherrymountain-brewery
docker exec phenix phenix workflow apply -n -b cherrymountain-ci -c phenix-ci.yml $T   # dry run
docker exec phenix phenix workflow apply    -b cherrymountain-ci -c phenix-ci.yml $T   # ci
docker exec phenix phenix workflow apply -b cherrymountain-lite -c phenix-lite.yml $T  # lite
docker exec phenix phenix workflow apply $T                                            # full

docker exec phenix phenix experiment stop   <experiment>   # exports the history first
docker exec phenix phenix experiment delete <experiment>   # passwords included
```

**A stop and start gives you a fresh plant.** Add `-f` to apply over a running experiment.

## Is it healthy?

```shell
docker exec phenix phenix vm info <experiment>
docker exec phenix phenix experiment trigger <experiment> running soh
curl -s http://localhost:18080/api/v1/health      # your computer, lite and full
```

The phenix page is `http://<host>:3000`, and the state of health is at
`http://<host>:3000/soh/<experiment>`. Give the PLCs 3 to 8 minutes, Wazuh 5 to 10, and Malcolm
10 to 15.

## Connect (your computer)

```shell
./phenix-tunneler-linux-amd64 serve http://<host>:3000
```

| Address | What | Variant | Sign in |
|---|---|---|---|
| `http://localhost:11881` | scada-fuxa | all | `operator` to operate, `admin` to edit |
| `http://localhost:11882` | bas-fuxa | lite, full | The same |
| `http://localhost:13000` | Historian (Grafana) | lite, full | `admin` to edit |
| `http://localhost:18090` | cm-viz, the 3D view | lite, full | None |
| `http://localhost:18080/api/v1/health` | Event API | lite, full | None |
| `http://localhost:13001` | Ground-truth Grafana | lite, full | `admin` to edit |
| `http://localhost:19200` | Ground-truth OpenSearch | lite, full | None |
| `https://localhost:18443` | Malcolm | full | `malcolm` |
| `https://localhost:18444` | Wazuh | full | `admin` |

## Passwords

```shell
sudo cat /phenix/experiments/<experiment>/cherrymountain/secrets.json
```

| Account | Key |
|---|---|
| FUXA `operator` / `admin` | `fuxa_operator_password` / `fuxa_password` |
| OpenPLC `admin` | `openplc_password` |
| Grafana `admin` | `grafana_password` |
| Guacamole `cmadmin` | `guacamole_password` |
| Vendor `ridgeline-akim` | `vendor_guac_password`, `vendor_totp_secret`, `vendor_ews_password` |
| Malcolm `malcolm` | `malcolm_password` |
| Wazuh `admin` | `wazuh_password` |

Linux consoles log in as `root` with no password, and the routers as `vyos` with the password
`vyos`. `ews` and `soc-purple` [are different](../get-started/connect.md#console-logins).

## Events (your computer, lite and full)

```shell
api=http://localhost:18080/api/v1
curl -s -X POST -d '{"event":"start-batch","brews":1}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"open"}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"close"}' $api/events
curl -s -X POST -d '{"event":"co2-release","fv":"FV-102","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"co2-leak","zone":"tank","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"jam","machine":"labeler","duration":300}' $api/events
curl -s -X POST -d '{"event":"chiller-fault","action":"fail","compressor":1}' $api/events
curl -s $api/kpis
```

[Events](../exercises/events.md) has every parameter.

## Scripted runs (full)

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 2
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 2 --cleanup
```

| Run | Name | Waits |
|---|---|---|
| 0 | `vendor-maintenance` | 8 min, then the analyst |
| 1 | `baseline-brew-day` | 30 min |
| 2 | `utility-outage` | 20 min |
| 3 | `cellar-co2-leak` | 8 min |
| 4 | `packaging-shift` | 45 min |
| 5 | `detection-battery` | 20 min |

## Addresses worth knowing

| Host | Address | Speaks |
|---|---|---|
| `plc-brewhouse` | 10.20.10.11 | OPC UA, TCP 4840 |
| `plc-cellar` | 10.20.10.12 | Modbus, TCP 502 |
| `plc-packaging` | 10.20.10.13 | S7, TCP 102 |
| `plc-utilities` | 10.20.10.14 | Modbus, TCP 502 |
| `plc-power` | 10.20.10.15 | Modbus, TCP 502 |
| `ews` | 10.20.30.12 | The engineering workstation |
| `rtu-der` | 10.20.15.10 | DNP3, TCP 20000 |
| `bas-vent` | 10.30.10.22 | BACnet, UDP 47808 |

Every other host is in [Nodes](nodes/index.md), and every network in
[Networks](networks.md).

## From the EWS

```shell
mbpoll -m tcp -a 1 -0 -1 -t 3 -r 101 10.20.10.12     # fermenter 101 temperature: 6600 is 66.00 °F
/opt/ews-venv/bin/uaread -u opc.tcp://10.20.10.11:4840/openplc/opcua -n "ns=2;s=BH.HLT.TT01.PV"
```

[Protocols](protocols/index.md) has a read for each one.

## When it goes wrong

[Troubleshooting](../get-started/troubleshooting.md), then
[Known limits](../known-limits.md).
