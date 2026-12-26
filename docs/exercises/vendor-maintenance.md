---
description: Scripted run 0 plays an honest vendor session from the WireGuard tunnel to a PLC program upload, and the blue team reconstructs it end to end.
attack:
  - T0822
  - T0859
  - T0886
  - T0843
tags:
  - role:blue-team
  - role:red-team
  - component:wireguard
  - component:guacamole
  - component:wazuh
  - component:malcolm
  - component:openplc
  - zone:vendor
  - zone:dmz
  - zone:ops
  - protocol:wireguard
  - protocol:rdp
---

# Vendor maintenance

| | |
|---|---|
| **Goal** | Reconstruct a vendor session from the tunnel to the PLC change, and decide whether it was legitimate |
| **Roles** | White cell starts the run and ends the pause. Blue team investigates |
| **Time** | About 8 minutes of run, then as long as the analyst needs |
| **Variant** | `full` (SCORCH run 0) |
| **ATT&CK for ICS** | [T0822](https://attack.mitre.org/techniques/T0822/) External Remote Services, [T0859](https://attack.mitre.org/techniques/T0859/) Valid Accounts, [T0886](https://attack.mitre.org/techniques/T0886/) Remote Services, [T0843](https://attack.mitre.org/techniques/T0843/) Program Download |

**This session is honest.** A named technician, in working hours, uploads the program that the
PLC already runs. But it's technique for technique what the classic OT intrusion looks like:
vendor credential, jump host, engineering workstation, PLC. If the blue team can't follow the
honest one, it won't follow the other kind.

## Start it

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 0
```

## What happens

1. The run checks the state of health, and that Malcolm and Wazuh are healthy.
2. On `vendor-ws`, it restarts WireGuard and plays a scripted Guacamole session as the first
   technician (`ridgeline-akim`), with a one-time code.
3. On `ews`, it uploads the program of `plc-cellar` again with `cm_plc_tool.py`.
4. **The PLC stops for the compile**, with all its outputs at 0. Cooling and carbonation stop,
   and the filler holds without beer. The run waits 8 minutes.
5. The run makes sure `plc-cellar` says `STATUS:RUNNING` and that the new program started.
6. `cm-wazuh-expect` and `cm-malcolm-expect` check that the expected alerts are there.
7. The run pauses at `analyst-review`, without a time limit.

The operators see it too: the Cellar screen loses its control for a few minutes.

## What the blue team should see

??? success "In Wazuh, in order"

    | Rule | Level | What it says |
    |---|---:|---|
    | 100201 | 6 | The vendor's WireGuard tunnel is up (`dmz-vpn`) |
    | 100301 | 6 | Guacamole login with TOTP passed (`dmz-jump`) |
    | 100311 | 6 | Guacamole opened an RDP session to the engineering workstation |
    | 100313 | 7 | The session recording was written |
    | 100400 or 100402 | 8 | The vendor's SSH or RDP login landed on the EWS |
    | 100411 | 8 | OpenPLC program upload from the EWS to `plc-cellar`, by `ridgeline-akim` |

    Filter on `rule.groups: cm_vendor` and `cm_wireguard`. You'll also see `cm_firewall` drops
    from the health check at the start of the run. They aren't part of the session.

??? success "In Malcolm"

    | Detection | What it says |
    |---|---|
    | Suricata 9000160 | WireGuard handshake initiation to `dmz-vpn` |
    | Suricata 9000161 | The vendor tunnel address reached the Guacamole login on `dmz-jump` |
    | Suricata 9000163 | A session from `dmz-jump` to the EWS |
    | Suricata 9000151, Zeek `PLC_REST_From_EWS` | An OpenPLC API session from the EWS |
    | Zeek `PLC_Program_Upload_Suspected` | That session sent at least 50,000 bytes to port 8443 |
    | Zeek `PLC_Change_During_Vendor_Session` | The PLC session happened during, or within two hours of, a vendor session |

    The last one is the one that ties the story together.

??? question "The API session is TLS. How do you know it was an upload?"

    You don't, from the packets. You know its size (a program ZIP is about 100 KB, and a
    start or stop is small), you know its source, and the EWS logged what `cm_plc_tool.py` did
    (rule 100411 names the PLC and the technician). An upload made with `curl` instead would
    leave only the network evidence.

??? question "Was it legitimate? What would you check?"

    - The account is a named technician, not `cmadmin` (100302) and not the shared account
      (100403).
    - The time is inside the approved window. Outside it you'd have 100204/100205 and
      100305/100306 instead. (The window is in the local time of the plant, the zone that `CM_WAZUH_TZ` names.)
    - The login on the EWS came from `dmz-jump` (100400), not from elsewhere (100401).
    - There's a recording on `dmz-jump` in `/var/lib/cm-guacamole/recordings`. Watch it.
    - Nothing was dropped at `dmz-vpn` (100105, 100106): the peer didn't try to reach anything
      but the jump host.

    What you can't check from the range: whether anybody at the brewery approved the visit.
    There's no approval record, by design decision ([Vendor remote access](../range/vendor-access.md#accepted-risks)).

## Make it harder

Ideas for a white cell, none of them scripted:

- Play the session at 02:00 UTC, and see whether the level 10 alerts get a response.
- Have the "technician" stop the PLC and leave it stopped (rule 100412).
- Upload with `curl` from the EWS instead of the tool, so rule 100411 never fires.
- Rewrite the WireGuard config on `vendor-ws` to route the whole DMZ, and scan (100105, 100106).

## Reset

End the pause on the phenix page ([Ending the analyst pause](scripted-runs.md#ending-the-analyst-pause)).
The run then collects the session log and the Wazuh alerts. It changes nothing that needs a
cleanup: the tunnel and the session leave nothing behind, and the PLC finishes the upload by
itself.
