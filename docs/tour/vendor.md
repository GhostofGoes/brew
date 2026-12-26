---
description: Sign in as the integrator's technician through WireGuard and Guacamole with a one-time code, and reach the engineering workstation.
tags:
  - role:red-team
  - role:blue-team
  - component:wireguard
  - component:guacamole
  - zone:vendor
  - zone:dmz
  - protocol:wireguard
  - protocol:rdp
  - protocol:ssh
---

# Vendor remote access

This page applies to `full` only.

Ridgeline Process Controls is the (made up) integrator that built the brewery's control
system. Its technicians reach the plant the way a real vendor does: a WireGuard tunnel from
the internet side to `dmz-vpn`, then the Guacamole jump host `dmz-jump`, then the EWS.

```mermaid
flowchart LR
  ws["vendor-ws<br/>(internet side)"] -- WireGuard --> vpn["dmz-vpn"]
  vpn -- HTTPS --> jump["dmz-jump<br/>Guacamole + TOTP"]
  jump -- "RDP or SSH" --> ews["ews"]
  ews -- "Modbus, OPC UA, API" --> plcs["PLCs"]
```

## Sign in as the technician

1. Open the screen of `vendor-ws` from the phenix page.
2. Make sure the tunnel is up. `wg show wg0` must list a recent handshake. If it doesn't, run
   `systemctl restart wg-quick@wg0`.
3. Get the one-time code of the technician:

    ```shell
    python3 -I /usr/local/lib/cm-desktop/cm_vendor_session.py --totp
    ```

    The command prints the account and a code that's valid for a few seconds.

4. In the browser on `vendor-ws`, open `https://10.10.20.11/` and accept the certificate. Sign
   in as `ridgeline-akim` with `vendor_guac_password`
   ([Passwords](../reference/passwords.md)), then type the code.
5. Open the connection `ews-rdp-ridgeline-akim` (a desktop) or `ews-ssh-ridgeline-akim` (a
   shell). Guacamole logs in to the EWS for you.
6. Work on the EWS as [Engineering workstation](ews.md) shows. The account of the technician
   can run `cm_plc_tool.py`.

## Things worth knowing

- **Guacamole records the session.** The recordings are on `dmz-jump` in
  `/var/lib/cm-guacamole/recordings`.
- `cmadmin` (with `guacamole_password`) administers Guacamole. Its first sign-in shows a QR
  code that enrolls a one-time-code app.
- There's a second technician, `ridgeline-jdiaz`, in `vendor.json` beside `secrets.json`.
- **The SOC watches this path.** A vendor session outside 06:00 to 19:00 on weekdays (the
  local time of the plant) is a level 10 alert in Wazuh ([The SOC](soc.md)).

[Vendor remote access](../range/vendor-access.md) in The range has the design: the accounts,
the firewall rules of the path, and what each hop logs.

Next: [The SOC](soc.md).
