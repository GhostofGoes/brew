---
description: Everything that's planned or considered and not done - starting with what the first run on a phenix host has to show - and what was decided against.
tags:
  - role:developer
  - role:range-builder
---

# Roadmap

Everything that's planned or considered for the range and isn't done is on this page. The
other pages describe the range as it's built. Where one mentions something that's still to do,
it points here.

**Start with the first section.** Nothing has run on a phenix host yet, and that run will
change this list more than anything else will.

A limit that's part of the design (something left out of the model on purpose) isn't here. It's
on the page of the thing it limits, and in [Risks](../range/risks.md).

## The first run on a phenix host

Nothing has run on a phenix host ([Status](../known-limits.md)). This is the list of
what that first run has to show. The user guide's
[Known limits](../known-limits.md) says what to look at on the first
start.

**Network** ([§10.3](../range/network.md#the-conduit-matrix))

- VyOS accepts the rendered rulesets, and every conduit passes and every
  blocked path fails under SoH. `netcheck` checks the rules phenix renders, not
  what VyOS does with them.
- The post-boot script `cm-vyos-config.sh` on VyOS. It was rewritten after a
  review showed that its first form never reached VyOS (the commands are shell
  aliases), and the new form has only run against a stand-in: that
  `my_set`, `my_delete`, and `my_commit` in `/opt/vyatta/sbin/` (or `vy_set`,
  `vy_delete`, and `vy_commit` in `/usr/libexec/vyos/vyconf/bin/` with the
  vyconf backend) take the paths and tell a failure, the syslog target,
  `default-log`, the IPsec match on the utility's DNP3 rule, and whether
  fw-ot's first commit finishes inside the 10 minute wait on 1 vCPU.
- The IPsec tunnel with the suite of the range's phenix (IKEv2, AES-256, SHA-256, and
  Diffie-Hellman group 19), and ot-sim DNP3 across it. The spike ran SHA-1 and group 2,
  and used a link-status stub.
- The MGMT nftables hook finds the guest's device on every MGMT member, and
  noble's `nft` takes `-D`.
- `cm-bbmd` under systemd on ot-svc and bas-bbmd, foreign-device registration,
  and bas-fuxa reading the BAS controllers by the directed broadcast
  `10.30.10.255` ([§8.1](../range/building.md)).

**PLCs** ([§12.1](../range/control.md))

- The full and lite programs against their field devices. In Docker all five
  full programs load and run
  ([§12.1](../range/control.md)); plc-brewhouse ran
  without the OPC UA config that the app adds.
- A VM reboot: the program starting by itself, and the retained values, which
  are on the VM's disk. A container restart keeps both.
- That a stop zeroes the outputs at the real devices, as it does in Docker
  ([§9.6](../archive/simulation-validation.md)).
- The autopilot hand-off: a running PLC writes its outputs every cycle, so no
  PLC heartbeat tag is used ([§9.6](../archive/simulation-validation.md)).
- How often a busy host stalls a PLC VM for the 1 s that trips the runtime's
  watchdog, and whether `cm-openplc-watch.service` then starts the program again
  ([§12.1](../range/control.md)).
- The line operator's path through rio-packaging's Modbus server.

**FUXA and the HMI stations** ([§12.2](../range/control.md))

- The batch engine with the program of plc-brewhouse over OPC UA, and whether the
  phase timeouts outlast the real phases. In Docker a FUXA server wrote each of the
  engine's tags to that program ([§12.2](../range/control.md)), but no
  batch ran there.
- FUXA reading the BAS controllers through the BBMDs, and the null value the
  BACnet module sends on a relinquish.
- The trends with FUXA's InfluxDB store: the first hour of a trend
  ([topology/fuxa/README.md](https://github.com/GhostofGoes/brew/blob/main/topology/fuxa/README.md#the-process-graphics)).
- The kiosk script on a kiosk VM.
- The historian's panels and records task with FUXA writing: the queries now
  filter on `name`, the tag key FUXA's store writes (checked against FUXA's
  source and an InfluxDB 2.9.1 with points written by FUXA's own module). The
  panels have run in Grafana 13.3.4, and the task's query by hand, with points of
  the same shape but not with FUXA writing, and the task's daily schedule has not
  fired
  ([§12.4](../range/control.md)).
- `fuxa.service` with `XDG_CONFIG_HOME` under systemd: FUXA's OPC UA client then
  keeps its certificates in FUXA's data directory (checked in an emulation of the
  unit's sandbox).

**ot-sim** ([§12.3](../range/control.md))

- ot-sim and the BACnet module under `ot-sim.service` in a VM image.
- An offline image build: pre-seed the caches of the Go modules and of pip.

**ferrofire** ([The ferrofire variant](../range/ferrofire.md#what-has-run))

- `ferrofire.service` under its hardening in a VM image: the dynamic user, port 502, the HELICS
  library that it loads at run time, and the member process of `cm-federation` in front of it.
- plc-cellar and scada-fuxa against the device, with the values and the writes that `ci` shows,
  and what they do while its port is closed and while it reads 0.
- The table of the differences on the wire, measured again on the VMs of both variants.

**SOC and remote access** ([§13](../range/vendor-access.md),
[§14](../range/monitoring.md))

- A real `cm-malcolm` VM with the mirror app's feed, its units under systemd, and
  Logstash, NetBox, and Strelka, which no run has started. Its memory with the
  full stack in 48 GB: live Zeek, live Suricata, OpenSearch, and Arkime are
  measured, the rest is estimated
  ([§11](../reference/nodes/index.md)).
- The Wazuh rules on live traffic. The Suricata rules (all 40 of that time) and the
  Zeek notices (all 16 that need no TLS session) fired in Malcolm's own 26.10.0
  containers, Suricata 8.0.7 with `cm-suricata.yaml`, on re-tagged test traffic replayed into a stand-in
  for the mirror port. What was changed since then, the pickup of open sessions
  included, ran on pcap files with 26.12.1's Suricata and Zeek.
- What the mirror delivers: one VLAN tag per direction of a routed flow
  (`tcpdump -e -nn -i phenix vlan`). The stand-in was a veth pair, not Open
  vSwitch's port.
- Arkime's first files after a start: a pcap file that is closed while Malcolm is
  still starting can be handed over before Arkime is ready, and is then not
  indexed (seen in the container run, where Arkime's start was slow).
- Whether the mirror NIC coalesces segments (GRO) before Open vSwitch hands them
  to the capture port. Malcolm's interface tweak turns offloading off on the
  capture port only; if large merged segments show up in the pcap, turn GRO off on
  the mirror NIC in `cm-malcolm-capture`.
- The Wazuh fixes that came from reading the 4.14.10 source and that logtest does
  not show: the password tool under the unit's capabilities, and `filebeat test
  output` in `cm-wazuh-health`.
- The Wazuh first-boot setup under systemd with the corrected system-call filter
  (`runuser` and the dashboard's Node tool ran under an emulation of it), the
  dashboard's sign-in after the password tool, and the agents with their journald
  reader removed: each event once, from the files.
- The agents and syslog into Wazuh, `cm-wazuh-provision`'s second run, and the
  admin password that `wazuh-passwords-tool.sh` sets.
- The retention settings: Malcolm's prune limits on 26.12.1, the Wazuh archive
  volume under a scan (the disk is 32 GB now), and ground truth's growth over a
  week.
- Guacamole under systemd, and the vendor's path end to end with a real tunnel
  and a recorded RDP session. The stack itself ran on the four pinned images with
  the unmodified start script: first boot, the schema and both SQL files,
  password and TOTP sign-in through nginx, the branding, and a second boot that
  changed nothing. The scripted session (`cm_vendor_session.py`) held an RDP
  session on noble's xrdp in a container, without Xfce and without a recording,
  and failed when that session was ended early.
- SCORCH run 0 from start to end, with its `analyst-review` pause ended in the
  UI ([§15.6](../range/phenix.md#scorch-pipelines)).

**phenix, images, and operations** ([§15](../range/phenix.md))

- Every image built on a phenix host (the Images workflow builds them on a
  GitHub runner), and the first boot of each: watch it for a wait on the network
  ([§19](../range/risks.md)).
- The hardened systemd units: `DynamicUser` with `StateDirectory` (the federate
  units), `ProtectSystem=strict` with `ReadWritePaths` (`fuxa.service`,
  `cm-load-images`, `cm-malcolm-capture.service`, the Wazuh provisioning unit),
  and `MemoryDenyWriteExecute` (`cm-load-images`, `cm-malcolm-capture.service`).
- `cm-federation` between VMs: end a federate, an I/O module, the broker, the
  coordinator, and a whole VM, and see the plant go on. The unit runs the broker in its
  own sandbox from the second federation on, and has to find the one that the `helics`
  app started ([§15.9](../range/operations.md)).
- The three forks with the range's own VMs
  ([§16](software.md)): a port forward after the restart of
  its VM and of `phenix ui`, the mirror's port with `df_default=false` on each cluster
  host, and `miniccc` after a lost connection.
- The outage and CO₂ scenarios, SCORCH runs 1 to 5, a canceled run (its captures, its
  impairment, and the breaker have to be undone within four minutes), and an e2e run.
- The boot times of each layer, which are estimates.
- The brand on the desktops and on xrdp as it looks on the screen. It was
  checked offline ([§15.11](brand.md)).
- Once the `cherrymountain` app has run on a VM, drop the static simulation,
  OpenPLC, and FUXA injects from `topology-ci.yml`.

## Checks that need no VM

- **A 24 h soak in real time.** The seven federates ran a day under HELICS
  without pacing, in 100 minutes ([§9.6](../archive/simulation-validation.md)).
  Not covered: the real-time mode with its forced grants, and the twelve ot-sim
  I/O modules in the same federation. It needs a machine for a day, and no VM.
- **A 10-minute memory soak of FUXA** ([§12.2](../range/control.md)).
- **Tests that CI does not run:** the Docker tests of the ci slice (about 10
  minutes for its images alone) and of the program ZIPs in OpenPLC, and the test of the
  ferrofire device in a federation, which needs a pinned ferrofire binary
  ([§17](testing.md)).
- **Brewtarget** as a second check of the IBU model, which is compared with
  the published Tinseth formula only.

## Control and safety

- **A heartbeat from each remote I/O.** OpenPLC's Modbus master keeps the last
  value of an input when a RIO is unreachable, so an interlock input holds its
  last state. A counter that the RIO increments and the PLC watches would let
  each PLC fail its interlocks safe on a stale count
  ([§6.7](../range/co2-life-safety.md),
  [§19](../range/risks.md)).
- **The brewhouse in the CIP route interlock.** CIP circuit 1 is not
  interlocked to the brewhouse entry permits, because plc-brewhouse serves OPC
  UA only. It needs a peer path (a Modbus server on plc-brewhouse, or the
  permit bits mirrored by FUXA) or a hardwired route interlock
  ([§6.8](../range/confined-space.md)).
- **An acid step only when it is due.** Breweries run it now and then, for
  example weekly, and `plc-utilities` runs it in every wash. An operator tag
  that makes step 3 go on to step 6 would do it. A CIP circuit for the transfer
  lines (an eighth panel switch) is not modeled either
  ([§6.3](../range/process.md#brewhouse)).
- **An alarm for a 52-M that a command opened.** The breaker's alarm is for the
  relay's overcurrent trip only. An opening of less than about 10 s, or one that
  comes again and again, raises no alarm, although plc-power may shed the feeders
  for it ([§7.3](../range/power.md)). It needs a bit of plc-power,
  after the last one of the `DMD` unit.
- **An alarm "locked, but not empty or not vented"** per cellar vessel, Medium.
  The entry lockout takes a permit for a full or pressurized vessel, as it should.
  The Cellar view shows both lamps, the lockout and *empty and vented*
  (`CEL.VSL.XSnn.EMPTY`), and nothing alarms when they disagree. Put the bits
  after the last unit of the cellar
  ([§6.8](../range/confined-space.md)).
- **Device logic in ot-sim `logic` blocks:** chiller staging, the BAS
  controllers' local interlocks, the PV limit, and the main relay's
  overcurrent trip. All four run in the federates today
  ([§12.3](../range/control.md)).
- **The lauter as a control loop.** plc-brewhouse holds the runoff valve at
  60 % and opens the sparge on the tun's level, so a packed bed slows the
  runoff only by itself. Cut the runoff valve (`BH.MLT.FV01.OUT`) in proportion
  as the bed's differential pressure (`BH.MLT.PDT01.PV`) rises above about
  1 psi, and set the sparge valve (`FV02.OUT`) from the runoff flow (`FT01.PV`);
  prove it on the compiled program with a compacted bed
  ([§6.3](../range/process.md#brewhouse)).
- **PLC programs closer to their targets:** PID loops in plc-brewhouse (it
  uses proportional valves), a transfer sequence in plc-cellar, and the
  Beckhoff PackML port in plc-packaging ([§12.1](../range/control.md)).
- **A line speed that follows accumulation** in plc-packaging: slow the
  machines before a conveyor whose accumulation eye is made, and bring them back
  when it clears. Every machine runs at the one line setpoint today, and
  starves or blocks ([§6.3](../range/process.md#brewhouse)).
- **plc-power:** set the brew-day flag (`PWR.DMD.XS03.BREWDAY`) from the
  batch schedule, because only the operator sets it today; shed loads within
  EP-1 on the generator ([§7.3](../range/power.md)).
- **Alarm rationalization.** The 106 alarms are not yet at the 5/15/80 priority
  split, because only the important ones are rationalized
  ([§6.5](../range/process.md#alarms)). The ci slice's hand-written
  plc-cellar program has on-delays only.
- **The security practices for the PLC programs** are under
  [Evaluated, not scheduled](#plc-programs-that-follow-the-top-20-secure-plc-coding-practices).

## Operator tools

- **A daily production report** from scada-fuxa (a PDF with the barrels
  packaged), which is also the TTB record of record
  ([§12.2](../range/control.md), [§12.4](../range/control.md)).
  FUXA 1.3.6 makes scheduled PDF reports from a section of the project, which the
  builder can write. Open are the barrels, which need a calculated tag, and whether
  a report can read the InfluxDB store.
- **A PackTags and OEE publisher** that sends MQTT to the historian's
  Mosquitto. Telegraf already subscribes, to the topics under `cherrymountain/` and the
  site's name (the app's `historian.mqttTopicRoot`), so the publisher has to use the same root.
- **Alarm shelving** (ISA-18.2) with a FUXA server script: a timed shelve,
  logged to the historian ([§15.9](../range/operations.md)).
- **Stale values marked on the HMI:** FUXA tags that show the age of their
  last update. Nothing marks a value as stale today. A server script can read the
  time of each device's last poll (`$getDevice(name, true).lastReadTimestamp()`) and
  write its age to a tag of FUXA's own server device for the views; that is an age
  per device, not per value. It does not show an OPC UA server that went silent: FUXA
  keeps the last values until the session times out, 40 to 60 s later. A counter that
  plc-brewhouse increments every second would show that at once, to the views and to
  the batch engine.
- **Grafana dashboards** for energy (kWh/bbl), the month's demand cost, and
  glycol health. Only the starter `cm-plant` dashboard exists.
- **The Batch view shows `NaN`** in its numbers for about 9 s after FUXA
  starts, until the engine's first pass.

## Simulation

- **Brewer data.** Compare the ale's attenuation, the hop-creep rate, and the
  altitude derating with it ([§9.3](../reference/models.md)).
- **A dry hop in every brew.** The recipe asks for one on day 5, and only the
  operator orders it. The profile in plc-cellar, and the built-in operator, could
  dose each fermenter when its extract nears the end
  ([§9.6](../archive/simulation-validation.md)).
- **A `genset-fault` event** (the set does not start, or stops). Without it the
  alarm for a dark EP-1 (`PWR.DMD.XS11.EP1DEAD`) comes only when an outage runs
  the tank dry, after about 32 h ([§7.3](../range/power.md)).
- **An `msb-fault` event** (a current above 800 A). Without it 52-M's overcurrent
  trip never acts ([§7.3](../range/power.md)).
- **A grid-forming battery.** PV and the battery do not serve EP-1 in an
  outage ([§7.3](../range/power.md)).
- **Fermentation curves as CSV** in the Fermentrack/iSpindel schema
  ([§9.5](../range/simulation.md#the-event-api)).
- **Weather files.** The EPW files are not committed; confirm their
  redistribution terms first ([§20](../range/licensing.md)). Without one the
  weather federate synthesizes Denver weather.

## Network and the range's own security

- **Syslog from the hosts that have no Wazuh agent.** The relay on ot-svc and
  its conduit are there (what it receives goes to Wazuh and not into ot-svc's own
  log files), and nothing forwards to it: the PLC and ot-sim images
  have no rsyslog, and the others send through their agent
  ([§14](../range/monitoring.md)).
- **Scoped InfluxDB tokens.** One all-access operator token serves both FUXA
  servers, Telegraf, and Grafana, and Grafana's anonymous viewer can send any
  Flux, writes included: the Grafana conduit from the HMI zone is not
  read-only, and bas-fuxa holds full control of the historian. Since Grafana 13.1
  that viewer could also run SQL expressions, which were a way to run code on the
  host (CVE-2026-142621, fixed in 13.3.4); the images turn that feature off. Have
  `cm-historian-provision` create a read token for Grafana and write tokens per
  bucket, or accept it as a weakness of the range and say so in
  [§13](../range/vendor-access.md).
- **Agent enrollment that cannot displace a connected agent.** Any host that holds
  the enrollment password (all 11 agent hosts) can enroll under another agent's
  name and replace it at once, which the manager's `<force>` block allows so that
  a redeployed VM enrolls without a wait. `disconnected_time enabled="yes"` would
  close it, at the price of about 15 minutes before a redeployed agent is taken.
- **Early syslog over TCP.** The relay on ot-svc forwards over UDP, so what it
  relays before Wazuh listens is lost. TCP 514 on the conduit, the relay, and
  Wazuh's listener would hold it in the relay's queue.
- **Fixed HELICS ports,** so the MGMT policy can name exact ports instead of
  23407 to 23999. A core needs both `--localport=<port>` and
  `--brokerport=23404` in its init string: with the first alone, HELICS 3.6.1
  no longer finds the broker. Three parts: plantgen gives each federate a port
  in `helics.json`, distinct on a host that runs several; `cherrymountain_sim`
  puts both options into the string; and the ot-sim `io` module gets them too,
  for which the phenix `ot-sim` app renders no setting
  ([§19](../range/risks.md)).
- **Authentication on the ground truth:** OpenSearch security, and a token for
  the event API ([§15.9](../range/operations.md)).
- **Autotunnel forwards bound to `127.0.0.1`.** They listen on every interface
  of the host today. The range's minimega takes a listen address in `cc tunnel`, and
  phenix has to use it ([§15.9](../range/operations.md)). In a cluster, `phenix ui`
  connects to the port on the VM's own host, so the address has to be a setting.
- **A named OPC UA account for FUXA** in place of the anonymous operator
  session, if the range should not have that weakness.
- **A move to Wazuh 5.** It is a new deployment
  ([§14](../range/monitoring.md)): rewrite the decoders and rules in 5.0's
  format, and the frequency rules 100104 and 100106 as Alerting monitors; take the
  syslog of VyOS and ot-svc with rsyslog and an agent on the manager's host; and
  rewrite `cm-wazuh-provision` and the enrollment for its new paths, the indexer
  without Filebeat, and token enrollment on port 1517. A 4.14 agent sends a 5.0
  manager no file integrity events, so the agent of every image that has one
  ([list](https://github.com/GhostofGoes/brew/blob/main/images/README.md#wazuh-agent)) moves too.
- **Detections around the DER gateway** ([§7.5](../range/power.md)): a
  rule for a DNP3 restart (functions 13 and 14), which no rule names, and one for a
  Modbus write from rtu-der to relay-main, which 9000110 lets pass because rtu-der
  writes to the inverter and the battery.
- **Wazuh:** the analysisd events-per-second limit on the manager, and
  detection of a PLC program change from the EWS that does not go through
  `cm_plc_tool` (an auditd `execve` rule, or a rule on OpenPLC's REST paths).

## Exercise support

- **The Builder package** `builder/cherrymountain.package.yaml`, with the zone
  groups, notes, and icons ([§15.8](roadmap.md)).
- **A packet-capture SoH scenario** `scenario-soh-capture.yml`, about 7 more
  VMs and 7 GB ([§15.4](../range/phenix.md#state-of-health)), and a FUXA BACnet
  live-value check on scada-fuxa, the one check that would exercise BBMD
  discovery.
- **SCORCH:** randomized event times and magnitudes (`loop`, `replace`),
  vmstats and hoststats, and a collector stage that takes OEE from InfluxDB
  ([§15.6](../range/phenix.md#scorch-pipelines)).
- **A `cm-reset` run** that clears the evidence stores without a restart
  ([§15.9](../range/operations.md)).
- **Ground truth against Malcolm:** a script that reports each event as
  detected, late, or missed.
- **Attack injects as SCORCH steps:** a rogue Modbus write from the DMZ, a
  rewrite of a BBMD's table, a DNP3 trip of the main breaker, and a PLC program
  change through the vendor path. rtu-der refuses the DNP3 trip, so that inject is
  a probe for the SOC and moves nothing. An inject that opens 52-M needs a write to
  relay-main from FIELD-PWR. plc-power writes its own trip commands four times a second
  and rides through a short opening, so an inject that takes the feeders off has to hold
  the trip for more than 3 s, or to open 52-M three times with less than 60 s between
  ([§7.5](../range/power.md)). The range deploys no adversary
  tooling ([§2](../range/goals.md)); Caldera with caldera-ot and business IT
  (ERP, LIMS, a directory, mail) have their attach points and are not planned.

## The white cell's 3D view

From [§15.10](../range/cm-viz.md):

- **The run in the range:** the view through a real cc tunnel, the frame age,
  and what the snapshot's subscriptions do to the federation's timing over an hour.
- **The operator-view relay:** a relay on the phenix host that reads the
  historian's `scada` bucket and fills the operator layer.
- **Replay** from the ground-truth OpenSearch, and **a brewhouse scene.**

## Upstream

The range runs on the branch `brew` of its forks of phenix, the phenix apps, and
minimega, and [§16](software.md) says what each branch adds.
Bring those changes upstream, and go back to the official release when it has them all.
These are open too:

- **ot-sim: the BACnet module.** A version for upstream is on the fork branch
  `feat-bacnet-module`; the phenix `ot-sim` app's support for it is on
  `feat-otsim-bacnet` of the phenix-apps fork.
- **phenix `ot-sim` app:** render the `telnet` module, which the
  `cherrymountain` app injects today, and let a FEP serve a choice of its upstream
  registers. Today it serves all, and the `cherrymountain` app takes out the ones
  that are not the utility's. Also let a point name its Modbus register and its DNP3
  index. The app counts them in the order of the keys, which phenix sorts, and the
  `cherrymountain` app corrects the numbers ([§12.3](../range/control.md)).
- **HELICS: a federate that comes back.** Release 3.6.1 lets nobody join a
  federation that executes, so one lost federate or I/O module costs a new federation
  of all of them. `cm-federation` forms it by itself, with a pause of about half a minute
  for the whole plant. Two more faults ([§15.9](../range/operations.md)) are in
  3.6.1 and in 3.7.1, and are fixed on HELICS's main branch: a refused joiner makes the
  broker drop the core that registered first
  ([issue 2887](https://github.com/GMLC-TDC/HELICS/issues/2887)), and a killed core makes
  it stop all traffic once 1000 messages wait for that core
  ([issue 2877](https://github.com/GMLC-TDC/HELICS/issues/2877)). The phenix
  `helics` app, and at a site of the fleet `55-cm-helics-broker.sh`, already pass
  `--disconnect_on_lost_connection` to a broker that has the option, which 3.6.1 does
  not. When a release has it, run
  `sim/tests/test_helics.py` with it, and test both faults again. HELICS pull
  request 2912, merged on 2026-12-17 and in no release yet, lets a federate take its
  place again. ot-sim has the settings for it at the pinned commit (`reentrant` and
  `reconnectable`, off here); then take the note about the running federation out of
  the patch in `images/cm-otsim.yml`, and see what of `cm-federation` is still of use.
- **ferrofire: a release to pin.** The `cm-ferrofire` image builds a commit of the nightly from
  source, because the archives of a nightly are replaced every week. When a dated release has the
  commit, take its `linux-gnu` archive by SHA-256 and drop the Rust build
  ([The ferrofire variant](../range/ferrofire.md#the-ferrofire-version)). Worth asking for upstream:
  a size limit for its Modbus log, the age of the last HELICS grant in its status, an exit status
  of its own for a refused joiner, a goodbye to the federation at SIGTERM, and a device that keeps its values and its port through a new
  federation.
- **ferrofire: more devices.** A signed register type would let plantgen put `bess-pcs` on it.
  `relay-main` also needs telnet, and the building controllers need more of the BACnet server
  ([What ferrofire can't do here](../range/ferrofire.md#what-ferrofire-cant-do-here)).
- **A federate that hangs.** `cm-federation` sees a process that ended and a host that is
  gone, not a federate that stands still in a process that lives. The weather federate
  knows which ones are silent (`/api/v1/health`), and the coordinator could ask it.
- **phenix `vrouter` app:** rule logging, a syslog target, filtering of router-local
  traffic, fractional netem loss, and an IPsec policy match. The fork's branch
  `feat-vrouter-config-list` lets a scenario add its own VyOS commands, which could
  replace `cm-vyos-config.sh`. Run the `vyos-ipsec` spike with the branch `brew`, to see
  its SHA-256 suite on two routers.
- **The `autotunnel` spike with the branch `brew`.** It tests a VM restart, a guest
  reboot, a late VM, and a start from the CLI, and it has not run with the present loop.
- **phenix serial app (PR 130):** reconnect the host's `socat` when a VM is
  redeployed, and run the redeploy again: the range's minimega has `7b0d0d4`, the
  likely fix of the C2 client that did not come back
  ([§16](software.md)).
- **OpenPLC runtime:** a release with commit `5ff252e`, which bounds Snap7's reply
  to a read request, and a fix of the two write requests that crash it
  ([§19](../range/risks.md)). When a release also counts the size of
  an S7 request in elements, the patch in `images/cm-openplc.yml` goes
  ([§12.1](../range/control.md)). When one has pymodbus 3.16.2 or
  later, its Modbus server answers two requests that arrive together, and `socketReuse` in
  `topology/fuxa/build_project.py` goes ([§12.2](../range/control.md)).
- **FUXA: a scaled value that lands one count low.** The Modbus driver cuts the scaled
  value to an integer instead of rounding it, so 20.4 written with a divisor of 100
  becomes 20.39. Reported on 2026-12-25
  ([issue 2877](https://github.com/frangoteam/FUXA/issues/2877)).
- **OpenDSS: a crash on a call from a second thread.** The library reads the environment
  array that the C library has freed since. `sim/cherrymountain_sim/power.py` pins the
  array (`_pin_environment`). Reported on 2026-12-25 to
  [dss_capi](https://github.com/dss-extensions/dss_capi/issues/138), and to
  [Free Pascal](https://gitlab.com/freepascal.org/fpc/source/-/work_items/42286), whose
  runtime has the fault. Take the pin out when a release of OpenDSSDirect.py has a fix.
- **SoH probes** for Modbus, BACnet, and OPC UA as first-class checks (a
  proposal).
- **The e2e harness** entry for the ci slice, in the phenix fork's tests with VMs
  (`src/go/e2e` and `.github/e2e/shards.json`).
- **Images:** `cm-otsim`, `cm-openplc`, and `cm-fuxa` are candidates for
  sceptre-phenix-images ([§15.7](../reference/images.md)).

## Images and builds

- **FUXA's memory before sign-in.** FUXA reads the body of a request before it checks
  the sign-in. The image lowers the limit from 100 MB to 10 MB for each request, but
  each host that reaches port 1881 can open many of them, and `scada-fuxa` has 4 GB.
  This is not one of the range's intended weaknesses. A reverse proxy with a limit on
  connections, or a limit in FUXA, would close it.
- **The first boot of an upgraded image.** `INSTALL_UPDATES` ran in a chroot on the
  package set of `cm-wireguard`, and left one kernel (6.8.0-163) with its initramfs. No
  finished image has booted with the upgrade yet. Boot one image of the first build on
  the phenix host before you replace the others: a push to `main` publishes the new
  images as `latest`.
- **Guacamole's Java.** The 1.6.0 image, the newest release, carries Temurin 21.0.7 and
  Tomcat 9.0.106 of June 2025. That Java has CVE-2026-114938 (remote code execution),
  which needs a CPU with AVX-512 VBMI. phenix's default CPU model, Broadwell, has none,
  and the compose file turns AVX-512 off for this Java (`CATALINA_OPTS`). Move to 1.6.1
  when it is released, and drop the setting when its Java has the fix.
- **Releases in their waiting time.** OpenPLC runtime v4.4.1 (2026-12-10) is old
  enough on 2026-12-31. It makes an address wait 5 s to 5 minutes after a wrong
  password, so test `cm-openplc-provision.sh`, `cm-openplc-watch.sh`, and
  `cm_plc_tool.py` with it first. It does not have the Snap7 fixes
  ([Upstream](#upstream)). Wazuh 4.14.12 (2026-12-21) is old enough on 2027-01-11. Its
  notes call no fix a high or critical one.
- **containerd 2.4.4.** It fixes GHSA-mg9q-2m7w-vv47 (high), and Docker's APT
  repository did not have it on 2026-12-25. Move the pin in `cm-guacamole` and
  `cm-malcolm` when it does.
- **Ubuntu 26.04.** The phenix image builder can build `resolute`, but Wazuh 4.14
  does not list it as supported, Malcolm's documents name only 24.04, and ot-sim has not
  been compiled with its GCC 15 and CMake 4 or run on its Python 3.14. Look at it again
  with the move to Wazuh 5. noble has standard support until 2029.
- **Suricata 8.0.9 in Malcolm.** Malcolm 26.12.1, the newest release on 2026-12-25,
  holds Suricata 8.0.8. Suricata 8.0.9 (2026-12-15) closes ways to crash the sensor
  and to hide a session from it, and corrects its DNP3 parser. Take the first Malcolm release that
  has it: Malcolm has no waiting time.
- **FUXA's npm packages.** They resolve as of a fixed date (`NPM_BEFORE` in
  `cm-fuxa.yml`, and `WS_BEFORE` for `ws`), so the image does not float, but the drivers' own dependencies
  have no integrity hashes in the repository.
- **FUXA's next release.** Move the pin when a tag after v1.3.6 is out
  ([§12.2](../range/control.md)). It brings the OPC UA driver that
  monitors failed tags again and a lockfile that `npm ci` accepts, so the image can use
  `npm ci` for the server. Then drop the two `npm update` lines of `cm-fuxa.yml` if the new
  lockfile holds at least those versions. Its BACnet driver also writes multi-state objects: test a
  write of the occupancy mode, then add the type to `FUXA_BACNET_WRITABLE` in
  `plantgen/render.py`. Move Node.js at the same time, before its 22 line ends on
  2027-04-30; FUXA 1.3.6 with the four drivers also ran on Node 24.22.3.
- **HELICS 3.7.** Its Python wheel is not out (3.6.1 is the newest on PyPI). Test
  it when it is: 3.7.1 limits the symbols that its bundled ZeroMQ exports, which
  may end the source build of pyzmq in `cm-otsim`. ot-sim's `setup.py` has to
  allow the version too (it asks for `helics~=3.6.1`).
- **SSH host keys and machine ids of the images.** They are made at build time,
  so all VMs of one image share them, and the published images show them
  ([§13](../range/vendor-access.md)). A fix removes the host keys at the
  end of each build and runs `ssh-keygen -A` on the first boot, in a unit that
  `ssh.service` requires and that is ordered before it. Do not order that unit
  before `ssh.socket` too: it makes an ordering cycle, and systemd then drops
  `sockets.target`. For the machine id, empty `/etc/machine-id` (never delete
  it) and remove `/var/lib/dbus/machine-id`, from which systemd would take the
  old value back. It needs a booted VM to prove: a host key that is missing
  leaves `ssh.service` dead.

## Sources still to read

[§18A](../range/standards.md) rests on other sources for
these, and says so in the row: NFPA 855, most of NFPA 110 and of ASHRAE 62.1, ASHRAE 15
and 90.1 (the 2021 mechanical and energy codes were read in their place), CGA G-6.1 (bulk CO₂
systems over 1,000 lb), and ASME Section VIII U-1(c)(2) (whether the 15 psig unitanks
are in its scope; the Brewers Association reads it as over 15 psi). Also open there:
the rules for a well, the 2026 NEC (the code notes are from the 2023 edition, and the
size of the main breaker from that of 2017), and the CIRCIA final rule, which was under
review at the White House in October 2026 and was not in the Federal Register on
2026-12-25. Of NIST's draft of SP 800-82 Rev. 4 (September 2026) only §2.5 was read,
and the range has not been checked against it. The ST programs and FUXA screens of rsb-lab
([§21.6](../reference/sources.md#prior-art-ics-ranges-and-testbeds)) have not been reviewed for
reuse.

For these values of the simulation, sources were looked for and none was found, so they
are assumptions or tuned: the flow of the hop port's purge (50 standard L/min), the share
of its CO₂ that a racked beer keeps (80 %), the hot water a keg takes from the washer's
tank (4 L), the rate of hop creep, and how much more CO₂ the low sensors of the cellar
read than its mean (25 %). A brewery's own measurements would replace them.

## A fleet of four breweries and a head office

The `fleet` variant puts four breweries in one experiment. A site-to-site VPN joins
them to a head office over a mock internet of five BGP networks. The four are not
copies: a flagship with the head office, a newer production brewery, a brewery that the
company bought, and a brewpub, each with the network that such a site has in practice.
[multisite/PLANS.md](../multisite/PLANS.md) has the plan, its 25 decisions, and where the
VMs run on a cluster of minimega nodes. The choice is its Plan C (2026-11-29): the
fleet first, then a second hub and a wider internet. The work has begun, and its stages
are in [PLANS.md §8](../multisite/PLANS.md#8-stages).

What exists, all of it checked offline:

- The files of the four sites, generated from `topology/plant/sites.yaml`: the
  topology, the workflow, the scenario with its firewall rules, the FUXA projects, and
  each site's copies of the injected files
  ([plantgen](https://github.com/GhostofGoes/brew/blob/main/topology/tools/plantgen/README.md#sites),
  [netcheck](https://github.com/GhostofGoes/brew/blob/main/tools/netcheck/README.md#a-site-of-the-fleet)). The `cherrymountain`
  app takes a site and starts its HELICS broker.
- The WAN as a variant of its own, `wan`, generated from `topology/wan/wan.yaml`
  ([wangen](https://github.com/GhostofGoes/brew/blob/main/tools/wangen/README.md)).
- The image `cm-sensor` and its first-boot files, for a network sensor at each site
  that has no SOC ([images/README.md](https://github.com/GhostofGoes/brew/blob/main/images/README.md#cm-sensor)).

Five spikes back it ([summary](https://github.com/GhostofGoes/brew/blob/main/spikes/README.md#multi-site-spikes)):

- A [lab of the WAN](https://github.com/GhostofGoes/brew/blob/main/spikes/wan-bgp/README.md) in network namespaces. The site on a
  failed ISP lost about one second of traffic.
- [The core of that WAN on four VyOS routers](https://github.com/GhostofGoes/brew/blob/main/spikes/wan-bgp/README.md#the-same-wan-on-vyos-routers)
  in CI. The routers took their configuration from phenix through a patch to its
  `vrouter` app. The site lost two to three seconds, with WireGuard and with
  route-based IPsec.
- A [stamp of the plant](https://github.com/GhostofGoes/brew/blob/main/spikes/multisite-stamp/README.md) as four sites, and
  [four sites that differ](https://github.com/GhostofGoes/brew/blob/main/spikes/site-profiles/README.md) in size and in the
  division of their networks.
- [A HELICS broker for each site](https://github.com/GhostofGoes/brew/blob/main/spikes/site-brokers/README.md), with the same
  federate and topic names at all four.

What is left:

- The first start of anything: the `wan` variant, one site alone, a sensor with its
  first-boot files. A site depends on
  [the first run of the single site](#the-first-run-on-a-phenix-host).
- A phenix that has the `bgp` block and the `config` list of the `vrouter` app. They are
  a draft pull request
  ([GhostofGoes/sceptre-phenix#27](https://github.com/GhostofGoes/sceptre-phenix/pull/27)),
  which merges onto the branch `brew` with no conflict. With an image that has both, add
  the sites and `wan` to the variants that the Dry run workflow starts.
- The check of the cluster: a full-size packet between two nodes.
- The values that differ between the sites in the simulation. All four have the
  elevation, the weather file, and the tariff of Front Range today, and
  [multisite/REGIONS.md](../multisite/REGIONS.md) has the values of each place.
- The `fleet` workflow, the services of the head office, and the conduits between sites
  other than those of the sensors. With them come the vendor's tunnel at `fr`, the
  mirror for each sensor, the State of Health checks that need these two and the Wazuh
  agents of the other sites, and the detections that need the four sites at once, such
  as the BACnet alert for `fc`.
- A role at Malcolm for the account of the sensors, which can sign in to the web pages
  too. Malcolm's basic authentication has no roles.
- Two decisions. How the company is licensed (D20) decides what `fc` is in law. How the
  head node of the cluster gets VMs (D13) is open again, because the scheduler of the plan
  gives it none
  ([PLANS.md §4.8](../multisite/PLANS.md#the-head-node-gets-no-vm-from-the-scheduler)).
- Then the two additions of Plan C: a second hub at `ep`, and a wider internet with an
  exchange point and an RPKI validator.

## Evaluated, not scheduled

These items have been looked into, and nobody has decided to do them.

### PLC programs that follow the Top 20 Secure PLC Coding Practices

The five
PLC programs were reviewed against the [Top 20 Secure PLC Coding
Practices](https://plc-security.com/content/Top_20_Secure_PLC_Coding_Practices_V1.0.pdf)
(version 1.0): [docs/plc-secure-coding-review.md](../range/plc-security.md)
rates each practice for each program and gives the evidence. The programs are
sound as control programs (one generated alarm block, range-limited setpoints,
a defined start) and have no security layer on top: no practice is met by all
of them. The plain defects the review found are fixed; what is left is the
practices themselves, in the review's order of importance:
- **State that survives a restart and an outside write** (practices 10, 15,
  20). plc-brewhouse's entry permits and violation latches are plain coils: a
  restart clears them, and one OPC UA write that ends a permit clears its latch
  with it (the latch itself is read-only over OPC UA). Keep each in an
  internal, retained variable and publish a copy, as plc-cellar, plc-utilities,
  and plc-power do ([§12.1](../range/control.md)). A
  permit in the cellar outlives a restart, but it is the operator's own coil, so
  one Modbus write still ends it (detected, not prevented).
- **Timeouts and permissives in the PLC, not the HMI** (practices 3, 12). A
  brewhouse phase that waits on a process value has no PLC timeout, and the
  knockout's destination check is in the batch engine.
- **Plausibility of inputs** (practices 7, 11, 12): a command against its
  feedback, a level switch against its transmitter, a stuck or out-of-range
  value, a maximum dose time.
- **Process limits on what an operator may write** (practices 6, 8),
  generated from `plant.yaml`, with a counter for refused writes.
- **Alarms that cannot be missed or forged** (practice 20): an off-delay on
  every alarm, a latch on the critical ones, and a check of each alarm bit
  against what the block computed.
- **The PLC's own health on the HMI** (practices 2, 5, 16 to 19): a scan
  counter, the time since start, a restart count, and the loaded program's
  hash, trended and alarmed.
- **Structure** (practices 1, 4, 10): function blocks for the hand-written
  logic, error counters, and writable registers apart from computed ones.

Not all of it should be done on this range. Some weaknesses are its attack
surface by decision (the anonymous OPC UA operator role, a PLC image that any
client on its port may write); the review's section 3 lists them.

### A conduit for soc-purple's active tools

soc-purple ([§14](../range/monitoring.md)) has PEAT, which pulls
configuration and logic from OT devices, and parseus, which analyzes Modbus
registers that PEAT or its own ingestors collect. Both need to reach a device,
and the SOC has no conduit into OPS, CTRL, or the field: it watches a mirror
and reads logs. Giving soc-purple Modbus TCP to the PLCs would make them useful
against the live plant, and it would also put a host in the SOC that can write
to every PLC, because a port filter cannot tell a Modbus read from a write. The
choices, none taken: leave it as it is (analysis of what Malcolm captured); add
the conduit and a Suricata rule for a write from soc-purple; or move the
polling to a host that already has the conduit (the EWS runs `peat pull` and
the results are carried to soc-purple). Open with it: whether PEAT has a module
that the range's OpenPLC and ot-sim devices answer, parseus's memory on less
than its stated 16 GB, and the first build and boot of the image, none of which
has run.

Its parseus brings Elastic's Elasticsearch, Kibana, and Logstash images, which
are under the Elastic License 2.0 and not an OSI license
([§20](../range/licensing.md)). If the range must stay OSI-only, the node goes,
or parseus is pointed at an OpenSearch.

### SOC case management with DFIR-IRIS

The SOC can triage alerts in Wazuh
and Malcolm, but no tool covers the response side: who owns an alert,
grouping alerts into an incident, playbook tasks, and a timeline the white
cell can score against ground truth. The
[case-management spike](https://github.com/GhostofGoes/brew/blob/main/spikes/thehive/README.md) rejected TheHive 5/6,
because it is closed source and its Community licence is non-commercial and
capped at 2 users ([§2](../range/goals.md), [§20](../range/licensing.md)). It
recommends **DFIR-IRIS 2.4** (LGPL-3.0) instead:
- It would run on one optional VM, `soc-ir` (2 vCPU, 3 GB RAM, 16 GB disk,
  on the SOC VLAN), in the `full` variant only. `ci` and `lite` would not
  change.
- A custom Wazuh integration would file CherryMountain alerts of level 7
  and up as IRIS alerts, with severity mapping, deduplication and a case
  template picked from the rule group.
- Malcolm's alerts would reach IRIS through Wazuh.
- ICS playbooks, such as a PLC program change or the CO₂ life-safety event,
  would become IRIS case templates.

The spike proved the integration in Docker against a real Wazuh 4.14.1
manager. Its plan takes 8–12 days in five phases, with a go/no-go after the
image phase: stop if the VM needs more than 3 GB or can't boot offline. The
spike also lists SOC gaps that apply with or without a case tool. Examples
are that Malcolm's detections don't reach Wazuh and that FUXA process alarms
have no Wazuh rules.

### One simulation federation for the whole fleet

In the fleet, each site has its own HELICS federation, with its own broker on
its own `sim-ctl` (decided on 2026-11-29, D8 in
[multisite/PLANS.md](../multisite/PLANS.md#9-decisions-needed)). Nothing in the
simulation joins one site to another. The other choice was one federation for
all four sites. Nobody built it or tested it. It is here for the scenarios
that need it.

What it is for:

- **A weather event that all four sites share.** The sites are within about 130
  miles of each other, so a front, a heat wave, or a hard freeze reaches each
  of them, at different times. Each site has its own weather federate.
- **A grid disruption.** A fault on the grid, a voltage sag, or a request of a
  utility to shed load can reach more than one site at once. `fr` and `ep`
  have a power area, and the two respond with their own generation.
- **A link between the plants themselves:** beer that the production brewery ships
  to the pub, a CO₂ supplier that serves all sites, or a peak hour that sets the bill
  of more than one site.
- **One clock and one event timeline** for an exercise that crosses sites.

What exists without it: the event API of each site's `sim-ctl` takes a
`weather-step` and a `utility-breaker` event
([sim/README.md](https://github.com/GhostofGoes/brew/blob/main/sim/README.md#event-api-sim-ctl)). A person or a script
can send the same event to each site, and `utility-breaker` to each site
that has a power area (a site without one answers 400). The sites then show the
same event, and they do not act on each other. Try this first. It needs no change to
the simulation, and only a scenario where one site's state changes another site's needs more.

What one federation costs, from the plan and the broker spike
([multisite/PLANS.md 4.7](../multisite/PLANS.md#47-simulation) and
[7.6](../multisite/PLANS.md#76-site-brokers-a-broker-for-each-site)):

- **A prefix on each name.** Each site has the same federate and topic names
  today. One federation needs a site in each name, which changes about 50
  topic strings in the federates, and plantgen, the `cherrymountain` app, the
  `ot-sim` configuration of each device, and their tests.
- **One broker for all.** A restart of the broker stops the simulation at all
  four sites. With a broker for each, one site restarts alone, and the others miss no
  step.
- **A path from each site's MGMT network to the one broker.** That path joins the
  sites beneath the VPN. Today the sites' MGMT networks must stay apart,
  because a device that reaches the broker of another site joins that
  federation with no error.
- **A size that nobody measured:** four plants and their field devices in one
  federation, with federates on three cluster nodes.

Before anyone builds it, compare two smaller designs with it:

- **A broker for each site under one root broker.** HELICS has broker
  hierarchies. The names are still those of one federation, so the prefixes
  stay necessary. A site's traffic stays at its own broker.
- **A fifth, small federation for the region.** It holds the shared weather and
  the grid, and a bridge at each `sim-ctl` copies its values into the site's
  federation as inputs. The four site federations stay as they are, and the
  sites still do not exchange state with each other.

Nobody tested either design. The evaluation is done when one of the scenarios
above runs at two sites from one event, and a record shows what a restart of
one site does to the other.

## Decided against

These were considered and are not planned. They are here so that nobody plans
them twice.

- **A per-session approval record and time-boxed enablement of the vendor's
  WireGuard peer.** Excluded by the range owner; the approved windows stay
  time-of-day rules ([§13](../range/vendor-access.md)).
- **TheHive** for case management: closed source, and its Community licence
  does not fit ([above](#soc-case-management-with-dfir-iris)).
- **A shared `cm-lib.sh`** for the boot scripts. Look again if a fourth copy
  of a helper appears ([§15.9](../range/operations.md)).
- **Alternatives kept in reserve and not built:** pandapower in place of
  OpenDSS, the BAS BBMD inside `bas-vent`'s BACnet module (it would drop the
  `bas-bbmd` VM), BOPTEST for the office, and BACnet/SC, which BACpypes3 can speak
  since 0.2.0
  ([§8.3](../range/building.md), [§19](../range/risks.md)).
