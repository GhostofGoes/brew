---
description: Where the range keeps the passwords it generates for each experiment, which key belongs to which account, and what to do when one fails.
tags:
  - role:range-builder
  - role:operator
  - role:red-team
---

# Passwords

The app of the range makes new passwords for each experiment. It keeps them in one file on the
phenix host, with mode 0600:

```shell
sudo cat /phenix/experiments/<experiment>/cherrymountain/secrets.json
```

| For | User | Key in `secrets.json` |
|---|---|---|
| FUXA, to operate from your own browser (scada-fuxa, bas-fuxa). The operator stations sign in with it automatically | `operator` | `fuxa_operator_password` |
| FUXA editor (scada-fuxa, bas-fuxa) | `admin` | `fuxa_password` |
| OpenPLC runtime on every PLC (`https://<plc>:8443`) | `admin` | `openplc_password` |
| Grafana, on the historian and on sim-ctl | `admin` | `grafana_password` |
| InfluxDB on the historian | `admin` | `influx_password` (API token: `influx_token`) |
| Guacamole administrator | `cmadmin` | `guacamole_password` |
| Vendor technician, Guacamole | `ridgeline-akim` | `vendor_guac_password`, and a one-time code from `vendor_totp_secret` |
| Vendor technician, on the EWS | `ridgeline-akim` | `vendor_ews_password` |
| Malcolm | `malcolm` | `malcolm_password` |
| Wazuh dashboard | `admin` | `wazuh_password` |

The passwords stay the same through a stop and start, and through a new `workflow apply`. When
you delete the experiment, phenix deletes them. A second technician, `ridgeline-jdiaz`, is in
`vendor.json` beside `secrets.json`.

## Console logins

Every Linux VM built from the images of the range logs in as `root` with no password on its
console (the screenshot of the VM in the phenix page). On `ews` the password of root is locked,
so its desktop logs in as `root` automatically but a text console doesn't. `soc-purple` is the
upstream Kali Purple image, and the range doesn't set its console login.

The routers keep the default login of VyOS: `vyos` with the password `vyos`
([Console logins](../get-started/connect.md#console-logins)).

## If a Malcolm or Wazuh sign-in fails

Read the password that the VM set, from the console of the VM:

- On `malcolm`: `cat /var/lib/cm-malcolm/admin-password`
- On `wazuh`: `grep 'user admin' /var/lib/cm-wazuh/passwords.txt`

!!! note "These are a practice range's passwords"

    The range has weak credentials and insecure settings on purpose in places. Those are
    features of the exercise, not bugs. [The range](../range/index.md) records each one.
