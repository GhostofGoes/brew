---
description: What has and hasn't been tested on real hardware, what to check first on a real range, and the rough edges you should expect.
tags:
  - role:range-builder
  - role:operator
---

# Known limits

Here's the honest state of things. Be ready for these, and please tell me what you find.
[Risks and open questions](range/risks.md) has the full list.

## It hasn't run on VMs under phenix yet

I haven't booted any variant on a real phenix host. The first boot of each image is the first
real test of its provisioning scripts.

Some parts did run for real, outside a VM:

- The batch engine, its view, and the operator sign-in, in a FUXA server.
- The BACnet controllers, against BACnet clients.
- Every PLC program, through the compiler, and the five full ones in the PLC runtime (in
  Docker, without the real field devices).
- The first-boot setup of Malcolm and its capture containers, on a stand-in for the mirror.
- The Guacamole stack.

## On a real range, look at these first

- FUXA can write to the brewhouse PLC over OPC UA.
- Wazuh takes the `admin` password from `secrets.json`.
- The drops of the firewalls reach Wazuh. The script that turns the logging of the routers on
  never ran on VyOS. Run `cat /tmp/cm-vyos-config.done` on the console of a router
  ([the login](get-started/connect.md#console-logins)):
    - An empty file means VyOS took and committed every step.
    - A file with text lists the steps that failed.
    - No file means the commit failed, or the script didn't run.

## Rough edges

- **The packaging line doesn't run every day.** A shift packages one tank of beer, and two
  brew days make two tanks a week. On a morning without beer the line stays stopped. When
  BBT-202 runs dry during a shift, the filler and the keg filler hold and start again when the
  crew refills it. The Packaging screen then shows **Waiting for beer**, and there's no alarm.
  A **Bowl low** alarm means BBT-202 has beer that doesn't reach the filler.
- **The time limits of the batch engine are estimates.** If a healthy phase is held for "phase
  timed out", press **Restart**, and [tell me](https://github.com/GhostofGoes/brew/issues) which
  phase.
- **OpenPLC has no web page in this version.** It only has an API at `https://<plc>:8443/api`.
- **The PackTags panel of the historian stays empty** until the MQTT publisher of FUXA is
  built.
- **Only one variant runs at a time**, since the variants share VLAN numbers.
- **The simulation ends after 7 days** (24 hours in `ci` and `ferrofire`). Stop and start the experiment for a
  longer exercise.

## The multi-site parts

[The multi-site fleet](multisite/index.md) isn't something you can start yet. What hasn't run is
on its own pages: [for the sites](multisite/sites.md#what-hasnt-run) and
[for the WAN](multisite/wan.md#what-isnt-proven-on-vms). One limit stays when they do run:

- **The account `sensor` can sign in to Malcolm's web pages.** The sensors of the sites use it
  to send their records, and the basic authentication of Malcolm has no roles.
