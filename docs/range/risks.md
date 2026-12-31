---
description: The risks and open questions of the range, grouped - what's accepted on purpose, what waits for a first boot on real hardware, and what's a real gap.
tags:
  - role:range-builder
  - role:developer
  - component:openplc
  - component:fuxa
  - component:malcolm
  - component:wazuh
  - component:vyos
---

# Risks and open questions

This is the honest list. It's grouped by what kind of risk it is, because "we decided that"
and "nobody has tried that" need different things from you.

[Known limits](../known-limits.md) is the short version for somebody deciding whether to use
the range. The full register, row by row with its evidence, is in
[the archive](../archive/risk-register.md).

## Decided on purpose

These are choices. The plant is meant to be attackable, and a few of these are why.

| What | Why it stays |
|---|---|
| **FUXA writes to `plc-brewhouse` through an anonymous OPC UA session**, which has the operator role | Many plants run this way. Any host that reaches port 4840 can write the brewhouse's tags, and the [conduit matrix](network.md#the-conduit-matrix) limits who can |
| **The HMI kiosks sign in as `operator` by themselves** | It's how a real panel behaves. Anyone at an HMI console is the operator |
| **The PLC programs have no security layer.** None of the Top 20 Secure PLC Coding Practices is met by all of them. A PLC restart or one anonymous OPC UA write clears the brewhouse's entry permits, and one Modbus write ends an entry permit in the cellar | The review's findings are a work list for later, and good exercise material now. The plain defects it found are fixed |
| **The confined-space lockout lives in the PLC.** A stopped PLC, or a write straight to the remote I/O, bypasses it | A real site adds mechanical isolation. The direct path is visible to Suricata and Zeek |
| **No per-session vendor approval, and no time-boxed WireGuard peers** | Left out. TOTP is the accepted control ([Vendor access](vendor-access.md#accepted-risks)) |
| **`vendor-ws` brings its tunnel up at boot**, so one of the tunnel rules fires at every start | The tunnel stays up from boot. Expect one alert at every start: rule 100201 in the approved window, or 100204 or 100205 outside it |
| **The simulation ends after 7 days** (24 hours in `ci` and `ferrofire`). In a federation that formed again, the time counts from there | It's the length of one exercise. Stop and start the experiment for a longer run, or raise `end_time_s` in `plant.yaml` |
| **Every start is a first boot** | It's how phenix runs nodes. [Operations](operations.md#what-a-restart-resets) has the consequences |
| **The MGMT network bypasses the segmentation** | A per-device nftables policy, no default route, and exercise rules. Mirror exclusion is visibility only |
| **The S7 server of `plc-packaging` is Snap7 1.4.3**, with three published CVEs and no released fix | Accepted as weaknesses of the lab. Look for the fixes at each dependency review. From other zones, only `scada-fuxa` and the EWS reach the port |
| **`xrdp`, `mosquitto`, and `wireshark` come from Ubuntu's universe**, where most fixes are published through Ubuntu Pro alone, or not at all. Several of the open `xrdp` CVEs are reachable before sign-in | Accepted as weaknesses of the lab. The vendor path reaches `xrdp` through `dmz-jump`, so an attack there is part of what an exercise can meet. The [risk register](../archive/risk-register.md) has the versions and what would close them |
| **Wazuh stays on 4.14** while 5.0 is out | 5.0 is a new deployment, not an upgrade. 4.14 still gets fixes. Look at it at each dependency review |
| **parseus on `soc-purple` isn't pinned.** A build of the image takes the newest commit of its `main` branch | It floats on purpose, the one exception from the pins. Only `soc-purple` has it, and `full` runs without that node. A built image doesn't change, so keep a `kali-purple.qc2` that works |
| **What keeps caustic out of beer, and beer and wort out of a vessel in CIP, are the panels' contacts, the crew's key, and two instruments a vessel** | Each of them fails toward "shut", and the reason is on the Cellar view and in the alarms. The price is a vessel out of use: a CIP line left on it after a wash, or a key nobody turned, keeps wort and beer out until somebody sees to it ([Process](process.md#when-something-is-missing)) |
| **Chromium comes from a third-party PPA** | The kiosk sign-in drives Chromium over its debugging pipe, and that's the one sign-in path seen working. The cost is one extra source at image build time, and none at run time |
| **Elastic-licensed containers on `soc-purple`** | They come with the upstream Kali Purple image. Removing `soc-purple` removes them ([Licensing](licensing.md)) |

## Waiting for a first boot

**No image of this range has booted on a phenix host yet.** Each of these was checked as far as
it can be without one: in Docker, against source, or with a spike on real VMs. None is known to
be broken. (One commit message, `674cb51` of 2026-11-30, reports that the `ci` images, built
for arm64, came up healthy under burger. There's no log of that run.)

- The five PLC programs against their field devices, and the batch engine against OpenPLC. Each
  side was checked alone.
- Whether the batch engine's phase timeouts (estimates) outlast the real phases.
- FUXA reading BACnet through the BBMDs. (FUXA's writes to the range's own PLC programs were
  checked in Docker: [Control](control.md#writes-checked).)
- The forks' changes with a VM of the range: the port forwards that stay open, the IPsec suite
  (SHA-256, group 19) on a VyOS router, the `mirror` app's two fixes, a canceled SCORCH run,
  and `miniccc` ([the forks](../development/software.md#the-forks-the-range-runs-on)).
- `cm-federation` on the range's VMs. It ran with the 19 federates of `full` as processes on
  one machine ([Operations](operations.md#the-federation-forms-again-by-itself)).
- The BACnet module under `ot-sim.service`.
- [The ferrofire variant](ferrofire.md#what-has-run). Its field device and its PLC ran in VMs with
  the range's files, but without phenix and without FUXA.
- The SCORCH runs. None has run on a range.
- The VyOS post-boot script (`cm-vyos-config.sh`).
- The hardened systemd units at runtime. An offline emulation of their sandboxes found six
  units that would have died, all fixed, and it can't check everything.
- Malcolm's and Wazuh's retention behavior, and the mirror's real feed into `cm-malcolm`.
- The Wazuh admin password path, which was read from the tool's source and not run.
- OpenPLC writing 0 to every output when it stops, at the ot-sim devices. It was seen in Docker,
  and at the ferrofire device in a VM.
- [The multi-site fleet](../multisite/index.md): its sites, a sensor with its first-boot files,
  and the `wan` variant ([What hasn't run](../multisite/sites.md#what-hasnt-run)).

[How it's tested](../development/testing.md) says what each check covers, and what it can't.

## Real gaps

Things that are wrong or missing, with what would fix them.

| Gap | What would close it |
|---|---|
| **A lost remote I/O link holds the last value.** An interlock input such as the cellar CO₂ relay keeps its last state when `rio-cellar` is unreachable | A heartbeat point per remote I/O that each PLC watches |
| **The CO₂ shutoff latch may miss a trip** while `rio-utilities` is unreachable or restarts (the valve still closes in its wiring) | The same heartbeat |
| **The brewhouse CIP circuit isn't interlocked to the brewhouse entry permits** | A peer path to `plc-brewhouse`, or a hardwired route interlock |
| **The phenix `ot-sim` app gives the utility's DNP3 master every register of FIELD-PWR**, the trips of 52-M and of the feeders among them | Worked around: plantgen lists only the utility's points, and the `cherrymountain` app takes the others out ([Power](power.md#the-utility-der-link)). Tests fail when one comes back. What's open is the choice in the `ot-sim` app itself, upstream |
| **A stall of about a second stops a PLC**, and a host short of CPU could stop several | A watchdog starts the program again after about half a minute. Keep the host's load below its core count |
| **Upstream phenix opens each port forward once**, and doesn't open a lost one again. The range depends on the loop of its fork | `phenix vm forward list` shows the status and the host port of each forward. With another phenix, start with `workflow apply`, and add a lost forward with `phenix vm forward add` |
| **Upstream phenix's IPsec template is weak**: SHA-1 and Diffie-Hellman group 2 (1024-bit) | The range's phenix sets IKEv2, SHA-256, and group 19. That configuration hasn't run on a VyOS router |
| **Suricata can read a TCP session that was open before it started the wrong way round**, and then its Modbus rules see no write on it | Zeek's `Life_Safety_Write` covers the life-safety coils |
| **The 72-hour pcap target doesn't fit Malcolm's 64 GB disk** | Documented as a shortfall ([Monitoring](monitoring.md#retention)) |

## Model risks

The physics is good enough to train on, and here's where it's soft.

- **The fermentation parameters were fitted to lager.** The ale's rates are shifted 6.5 K and
  tested against the target attenuation. There's no comparison with a brewer's data.
- **Fermentation is time-compressed.** The [time-base rules](simulation.md) keep coupled
  physics honest: compressed kinetics, real-time-equivalent fluxes.
- **The hop creep rate is tuned**, and altitude derating uses activation energies from the
  literature. Both are labeled in the model docs.
- **The detection panel's battery has the 24 hours of standby and the 48 hours of charging
  that NFPA 72 asks of a fire alarm system.** No rule was found that asks them of a CO₂ panel
  that stands alone ([CO₂ life safety](co2-life-safety.md#the-detection-panels-battery)).
- **The `plc-power` schedule's times and rates are choices**, not sourced values.
- **The packaging line outruns the brewhouse.** A shift packages one tank, and two brew days
  make two tanks a week, so the line stands on the other days.
