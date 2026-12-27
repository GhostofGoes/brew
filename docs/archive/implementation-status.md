---
description: The phase-by-phase status table, the scope and exit criteria of each phase, and the spike results, from the original design document of 2026-12-27.
---

# Implementation status and phases (original)

Taken from the original design document as it was on 2026-12-27, in its original words. The current state is in [Known limits](../known-limits.md) and [the roadmap](../development/roadmap.md).

## Status

This section is the authoritative status of the range. The README and the
user guide point here; when they disagree with it, this section is right.

This document describes one site, in the variants `full`, `lite`, and `ci`. A
multi-site variant, with four breweries and a head office, is in progress. Its plan,
its decisions, and its state are in [multisite/PLANS.md](../multisite/PLANS.md), and
[§15.3](../range/phenix.md#variants) says where its files are.

**Nothing has run on a phenix host or in a VM yet.** Every part is built, and
tested as far as it can be without one. The `ci` variant (the cellar slice,
five VMs) is the furthest along: its integration test runs ot-sim, the OpenPLC
v4 runtime, and FUXA together in Docker. Every image has a config
([images/README.md](https://github.com/GhostofGoes/brew/blob/main/images/README.md)). The Images workflow builds them with
phenix on a GitHub runner and publishes them; none has been built on a phenix
host, and no variant has been started with `phenix workflow apply`.

One report goes further. Its only source is commit `674cb51` (2026-11-30), which
added `tools/arm64`, with its pull request (number 12), which says the same. The
message says that the four images of the ci variant were built for arm64 and that the
variant "came up healthy on them under burger (20 checks ok)"; the text that it added
to [images/README.md](https://github.com/GhostofGoes/brew/blob/main/images/README.md) named an Apple Silicon machine. Nothing
says what burger is, or that phenix started the variant, so it does not count here as
a run on a phenix host. There is no log, no list of the 20 checks, no topology for
arm64, and no second run in this repository, and the four image configs have changed
since.

| Phase | Status | Left to do |
|---|---|---|
| 0: Spikes | **Done.** Ten spikes are go; the TheHive case-management spike is a no, with DFIR-IRIS deferred to [future work](../development/roadmap.md#soc-case-management-with-dfir-iris) | Nothing. What each spike left untested is in its row of [§18](../development/roadmap.md) |
| 1: Network | **Built, checked statically.** The topology modules, the firewall rulesets, the services on ot-svc, both BBMDs, the post-boot VyOS script, and the SoH probes. `netcheck` compares all of it with the conduit matrix | The VM run: every conduit and every blocked path under SoH, and the VyOS script on VyOS |
| 2: Simulation | **Built, run offline.** `plant.yaml`, plantgen, the seven federates, ground truth, and the offline harness ([§9.6](simulation-validation.md)). A simulated brewer, cellar crew, and line operator do the hand work, so beer moves from the brewhouse to the filler over days. The whole plant ran offline for 54 simulated hours, and the seven federates ran 24 h under HELICS without real-time pacing | The ot-sim `logic` blocks, and a 24 h soak under HELICS in real time, with the ot-sim I/O modules |
| 3: Control | **Built, run offline.** All five PLC programs and their full and lite ZIPs, with the alarm logic generated from `alarms.json`, the hardwired CO₂ interlock ([§6.7](../range/co2-life-safety.md)), the peer reads, the fermentation profile, and the packaging line's operator panel. All five run in the tests as compiled programs against the federates. The scada-fuxa and bas-fuxa projects are generated, with a process graphic for each area, each run in a real FUXA server against a stand-in plant ([topology/fuxa/README.md](https://github.com/GhostofGoes/brew/blob/main/topology/fuxa/README.md#the-process-graphics)); the batch engine brews a double-brew day unattended in the offline federation and ran in a real FUXA server against a stand-in PLC, with the operator sign-in and the kiosk's automatic sign-in. The `cherrymountain` app provisions the PLCs, FUXA, the historian, and the kiosks | The full and lite programs against their field devices (in Docker the five full ones load and run, [§12.1](../range/control.md)), and FUXA writing to plc-brewhouse over OPC UA |
| 4: Power and BAS | **Built, run offline.** The power and building federates. `plc-power` does load shed, staged restoration, and BESS dispatch, and schedules the on-peak shift, the recharge, the monthly demand reset, and the weekly genset exercise from the ATS controller's clock ([§12.1](../range/control.md)). The BAS controllers serve BACnet through the ot-sim BACnet module in this repository ([§16](../development/software.md)), tested against BACpypes3 and BAC0 clients | The outage and CO₂ scenarios on a VM, and FUXA reading the controllers through the BBMDs |
| 5: SOC and remote access | **Built, run in part outside a VM.** Images and boot provisioning for Malcolm, Wazuh, WireGuard, Guacamole, and the desktops; the Suricata rules (checked on Suricata 7.0.3 and Malcolm 26.12.1's 8.0.8), the Zeek script (checked in Malcolm's Zeek image), and the Wazuh rules (checked in Wazuh 4.14.11 logtest), each with tests; per-experiment vendor and WireGuard secrets. Later reviews of both configurations against the source and documentation of Malcolm 26.10.0 and Wazuh 4.14.10 changed them ([§14](../range/monitoring.md)). Malcolm's provisioning and its capture containers then ran for real outside a VM (all 40 Suricata rules of that time on 8.0.7, all 16 Zeek notices, and Arkime's sessions from the rotated pcap, on a stand-in for the mirror port), and so did the Guacamole stack; the Wazuh rules ran in logtest, and the first-boot changes in an emulation of the unit's sandbox | Everything on a VM and under systemd: the mirror's feed into Malcolm, with Logstash, NetBox, and Strelka, which no run started; the Wazuh first-boot setup, the agents, and syslog; and the vendor's path end to end |
| 6: Polish | **Started.** `cm-viz`, the white cell's 3D view, built and tested offline ([§15.10](../range/cm-viz.md)); `plantevent` and the five plant-driving SCORCH runs ([§15.6](../range/phenix.md#scorch-pipelines)); the operations runbook ([§15.9](../range/operations.md)); the brand on every screen ([§15.11](../development/brand.md)); every test suite in prek and CI | The Builder package, an e2e run on a VM, cm-viz in the range with its operator-view relay, and the upstream pull requests (the ot-sim BACnet module and the `ot-sim` app's support for it are on fork branches) |

[§18](../development/roadmap.md) has each phase's scope and exit criteria and
the spike results. [§19](../range/risks.md) lists the risks and the
decisions taken. Everything that is left to do, in every phase, is in
[FUTURE_WORK.md](../development/roadmap.md), which starts with what
[the first run on a phenix host](../development/roadmap.md#the-first-run-on-a-phenix-host)
has to show; the user guide's [Known limits](../known-limits.md)
says what to check on the first start.

## Implementation roadmap

The phases, with what each covers and when it is done. What is built and what
is left in each phase is in [Status](../known-limits.md), at the top of this document.

| Phase | Scope | Exit criteria |
|---|---|---|
| 0: Spikes | The feasibility spikes: see the results below | Each spike has a written go/no-go decision |
| 1: Network | Core topology, VyOS conduits and static routes, ot-svc, SoH reachability | All §10.3 conduits pass; blocked paths fail |
| 2: Simulation | HELICS federation, all ot-sim devices, ground truth | Federates in sync for 24 h; ground truth in OpenSearch |
| 3: Control | PLC programs, FUXA projects, HMIs, historian | Full brew-day batch runs unattended; alarms rationalized |
| 4: Power + BAS | OpenDSS, tariff logic, BESS/ATS, BACnet devices | Outage and CO₂ scenarios behave as in §6.6 |
| 5: SOC + remote access | Malcolm, Wazuh, WireGuard, Guacamole | Baseline detections fire on the vendor-maintenance run |
| 6: Polish | SCORCH runs, Builder package, README, e2e CI, upstream PRs, the white-cell 3D view | Fresh `phenix workflow apply` → green SoH, with no manual steps |

**Phase 0 spike results.** The kits and their evidence are in
[spikes/README.md](https://github.com/GhostofGoes/brew/blob/main/spikes/README.md). "Round 2" is the second spike round,
which closed the gaps the first left (real FUXA through the BBMDs, the Malcolm
upload pipeline, a CLI-started autotunnel, and ot-sim's own Modbus RTU). The
TheHive case-management spike, a no, is in
[FUTURE_WORK.md](../development/roadmap.md#soc-case-management-with-dfir-iris).

| Spike | Decision | What changed in this design | Still untested |
|---|---|---|---|
| OpenPLC v4 | Go (v4). Docker only | ZIP contents, headless build, plugin configs, memory ([§12.1](../range/control.md)); the v4 Modbus map ([§12.5](../range/control.md#addressing-conventions)) | VM reboot, and VM RAM (in Docker the full programs peak at 360 MiB) |
| FUXA | Go, with changes | Drivers are separate npm packages installed at image build, project replace semantics, secure flow ([§12.2](../range/control.md)) | A 10-minute soak |
| ot-sim on noble | Go: noble for every node, DNP3 included | Build recipe pins ([§12.3](../range/control.md)); focal fallback retired | ot-sim under systemd, a VM image |
| BACnet | Go: the module scope holds | FUXA connect needs a Who-Is ([§8.1](../range/building.md)) | The ot-sim BACnet module on a VM (it is tested offline, COV included, [§16](../development/software.md)) |
| BBMD | Go, with more ACL rules than assumed. Round 2: a real FUXA 1.3.5 reads device 3003 through the BBMDs behind the stateful ACL, on VyOS and on a Linux router | BBMD nodes and rules ([§10.3](../range/network.md#the-conduit-matrix), [§10.4](../range/network.md), [§11](../reference/nodes/index.md)); rule 3 is optional; the `broadcastAddress` alternative ([§8.1](../range/building.md)) | BBMD on `ot-svc` itself under systemd, foreign-device registration, FUXA on the BAS side |
| Malcolm | Go. Capture works with two fixes. Round 2: a pcap in `pcap/upload` reaches OpenSearch as Zeek logs and Suricata alerts in 142 s with four setup steps | Capture requirements and the upload setup ([§14](../range/monitoring.md)), sizing with both profiles ([§11](../reference/nodes/index.md)) | A real `cm-malcolm` VM with live capture, NetBox, Strelka |
| IPsec + DNP3 through VyOS | Go, using phenix as is. The build is VyOS rolling | Image and conduit notes ([§10.3](../range/network.md#the-conduit-matrix), [§15.7](../reference/images.md)) | ot-sim DNP3 across the tunnel (a link-status stub was used), and the SHA-256 suite of the range's phenix |
| Autotunnel | Go, with the fork's loop of November 2026. The range's phenix has a newer one ([§15.3](../range/phenix.md#variants)). Host ports are random. Round 2: with that loop, a CLI-started experiment gets its tunnels, which survive a `phenix ui` restart | Annotations, port lookup with `cc tunnel list` ([§15.3](../range/phenix.md#variants), [§15.6](../range/phenix.md#scorch-pipelines)) | `vm restart` through the UI, and the newer loop |
| Serial (stretch) | Go. Round 2: ot-sim's own Modbus RTU runs over the current serial app (0 errors in about 680 polls). PR #130's app works until a VM is redeployed | `serial` app row ([§15.2](../range/phenix.md#apps)), ot-sim serial note ([§12.3](../range/control.md)) | PR #130 after a reconnect fix; the missing C2 client after a redeploy |
| 3D view (viz3d) | Go, locally: three.js renders with no GPU (SwiftShader, llvmpipe) when Chromium opts in, and the federates drive it through a WebSocket bridge. Built as `cm-viz` | The snapshot endpoint, the PSV model, vessel truth outputs, real KPIs, `cm-viz` and its autotunnel ([§9.5](../range/simulation.md#the-event-api), [§15.10](../range/cm-viz.md)) | The phenix run: a real cc tunnel, frame age, and federation timing with the new subscriptions |

What the spikes left untested is carried, with everything else the first VM
run has to show, in
[FUTURE_WORK.md](../development/roadmap.md#the-first-run-on-a-phenix-host).

**Running the spike kits.** The netns BBMD runner needs the `conntrack` tool: it
flushes connection tracking between stages, and a missing binary must not pass
silently.

#### Future work

All future work is documented in [FUTURE_WORK.md](../development/roadmap.md), and only
there: what the first run on a phenix host has to show, the open work by
subject (control and safety, operator tools, simulation, network, exercise
support, the 3D view, upstream changes, the fleet), what has been evaluated and not
scheduled, and what was decided against. Where this document says that
something is not built, not verified, or open, it links to the item there.
