---
description: Spike traces and test evidence behind the monitoring, network, and control designs - what was run, on what, and what it showed - as of 2026-12-27.
---

# Verification evidence (original)

Taken from the original design document as it was on 2026-12-27, in its original words. These are the records of what was tried and seen. The current pages state the conclusions: [Monitoring](../range/monitoring.md), [Network](../range/network.md), and [Control system](../range/control.md).

## Malcolm capture requirements

- **Capture requirements** (found with the `malcolm` spike, using the mirror
  app's `setupOVS`):
  1. **An OpenFlow flow in the capture VM.** The stock in-guest bridge
     (`phenix`) delivers only the first flooded frames to the capture port,
     because it learns the mirrored MACs on the `sniffer` port and then drops
     frames for them. The app's `setupOVS` script adds the flow
     `priority=1000,in_port=sniffer,actions=output:phenix` one time, at boot, and
     brings the `phenix` link up. Open vSwitch loses the flow when it restarts, so
     `cm-malcolm-capture.service` (enabled at boot by `99-zz-capture-flow.sh`) sets
     the same flow, and sets it again after each restart of Open vSwitch.
  2. **`options:df_default=false` on the host's GRE port.** The mirror's GRE
     packets carry the don't-fragment bit, so any frame that no longer fits the
     1500-byte underlay after the 42 bytes of GRE is dropped silently. With
     the option set, a 100 Mbit/s iperf3 run had 0.00% loss. Raising the MTU
     to 9000 did not help. The mirror app sets the option in the command that adds
     the port, on every cluster host, so there is no port without it.
  3. **Mirrored frames carry an 802.1Q tag.** Zeek and Malcolm handle it, but
     a pcap filter such as `icmp` or `tcp port 5201` does not match tagged
     frames without `vlan and`.
  4. **Suricata must not key a flow on its VLAN, and must take a one-sided
     stream.** A frame is mirrored at the tap of the host that receives it, with
     that host's tag, so the two directions of a routed flow (scada-fuxa to a PLC
     through fw-ot) carry different tags, and a flow whose other end is on no
     mirrored VLAN (utility-derms to rtu-der) has one direction only. Malcolm's
     Suricata keeps the VLAN in the flow key (`vlan.use-for-tracking`) and wants
     both directions before a TCP session is established, so every rule with
     `flow:established` or a Modbus or DNP3 keyword was silent on such a flow: on
     the test traffic re-tagged that way, 19 of the 40 rules fired.
     `topology/phenix-injects/malcolm/cm-suricata.yaml`, which `cm-malcolm-provision`
     puts in Malcolm's `suricata/include-configs/`, sets
     `vlan.use-for-tracking: false` and `stream.async-oneside: true`, and every rule
     fires (`tests/soc/test_detection_traffic.py`, Suricata 7.0.3). The file uses
     dotted keys, because a nested `stream:` block in an included file replaces
     the whole section Malcolm wrote. Zeek keys a connection on addresses and
     ports alone and needs neither. Malcolm's own containers confirm it: with
     the same traffic replayed into a stand-in for the mirror port (a veth pair,
     on which the kernel hands the 802.1Q tag to a capture socket as Open vSwitch
     does), `suricata-live` at 26.10.0 (Suricata 8.0.7) loaded the file and fired
     all 40 rules of that time, and `zeek-live` raised all 16 notices the test traffic can
     raise (the script's other two need a TLS session). Not yet seen on a VM:
     the tags as the mirror app delivers them
     (`tcpdump -e -nn -i phenix vlan` on a routed flow).
     The file also sets `stream.midstream: true`. Malcolm needs 10 to 15 minutes to
     come up, the pollers keep the TCP sessions they opened before that, and
     Suricata otherwise ignores a session whose handshake it did not see: a write to
     a RIO output over scada-fuxa's session raised no alert. When the first packet
     that Suricata sees of such a session comes from the server, it takes the server
     for the client, so the rules on plain TCP name the server's port and test no
     direction. **Known gap:** the Modbus rules (9000110 and 9000170 to 9000174) see
     no write on a session that was picked up that way, which is a matter of chance
     for each session. Zeek reads it the right way round, and `Life_Safety_Write`
     covers the life-safety coils.
  5. **Zeek extracts files, or the scanners see none.** Malcolm's
     `ZEEK_EXTRACTOR_MODE` is `none` by default, and file scanning (Strelka, YARA,
     ClamAV) scans only what Zeek extracts. The full profile sets `interesting`,
     the mode Malcolm recommends, and limits what the scanner keeps to 2 GB.
     Little in the plant's own traffic is a file in clear text (FUXA's pages over
     HTTP); the use is a tool or a document that an exercise moves over HTTP,
     FTP, or SMB.
  6. **One Zeek worker.** Malcolm's live Zeek starts two workers, which share no
     script state, and `cherrymountain.zeek` ties a PLC change to a vendor
     session on another connection through a global. The provisioning sets
     `ZEEK_LB_PROCS_WORKER_DEFAULT=1`.
  7. **Arkime gets its pcap from rotating files, not from its own live capture.**
     With a local OpenSearch, Malcolm captures with the `pcap-capture` container
     (netsniff-ng or tcpdump) and the `arkime` container indexes each file once it
     is closed; its configurator offers Arkime's own live capture (`arkime-live`)
     only to a sensor that forwards to another host. The reason is in the compose
     file: `arkime-live` runs on the host network, where the name `opensearch`
     does not resolve, so it waits for OpenSearch for ever, and its health check
     only asks whether that waiting script is running. The range's first
     configuration turned `ARKIME_LIVE_CAPTURE` on by hand and would have had Zeek
     logs and Suricata alerts and not one Arkime session or pcap.
     - The sensor uses tcpdump, because the tag must survive: Open vSwitch hands
       a mirrored frame's 802.1Q tag to the capture socket beside the frame,
       libpcap puts it back, and netsniff-ng writes the frame without it.
     - A file is closed every 2 minutes (`PCAP_ROTATE_MINUTES`; Malcolm's default
       is 10), so a session is in Arkime a few minutes after it happened. Zeek
       and Suricata are not delayed.
     - Run for real with the 26.10.0 containers and the stand-in port: the files
       carry the tags, `pcap-monitor` hands each closed file to Arkime, and the
       sessions are in OpenSearch with their VLAN ids. A file closed while Malcolm
       is still starting may be handed over before Arkime is ready and is then
       not indexed.
     - `cm-malcolm-health` asks for Arkime sessions of the last 15 minutes as
       well as Zeek records. It counts only what `malcolm` itself captured. The
       records of a site's sensor are in the same indexes and would hide a dead
       mirror.
  8. **Malcolm's settings come from its own configurator.** `cm-malcolm-provision`
     runs `scripts/configure --non-interactive --import-malcolm-config-file` with
     the profile's settings file (`malcolm-config-full.yaml` or `-slim.yaml`), the
     unattended installation Malcolm documents, and then sets the few things the
     range adds (heap sizes, the capture port, the rotation, one Zeek worker, the
     local networks). The configurator derives what depends on a setting: with
     live Zeek and Suricata their processing of the rotated files is off, an
     unexposed service loses its port, ICS best-guess and capture statistics are
     on, and every container gets the `unless-stopped` restart policy, so one
     that dies comes back. The sign-in is a second run of the
     configurator, which reads the web password from a settings file that the script
     deletes again (`--auth`, new in 26.12.1). The provisioning script and the
     configurator ran end to end against 26.12.1 for both profiles, outside systemd
     and with a stand-in for Docker, so no container started; the configurator ran as
     uid 1000 with `/proc` restricted as the unit restricts it.
  9. **The host settings of Malcolm's installer are in the image**
     (`/etc/sysctl.d/99-cm-malcolm.conf`): all eleven, among them
     `vm.max_map_count=524288` and `vm.overcommit_memory=1`, which valkey needs
     for its background saves.

## Malcolm pcap upload pipeline

- **The pcap upload pipeline works.** The full pipeline ran in the spike (run
  42547389340): a pcap dropped in `pcap/upload` reached OpenSearch as Zeek logs
  (modbus, dnp3, bacnet, and the rest) and Suricata alerts 142 s later, with
  nothing fed by hand. Suricata peaked at 917 MiB and one core, the containers
  at 8.4 GiB, and the host at 9.2 GiB of 16 GB ([§11](../reference/nodes/index.md)).
  It needs four setup steps, which `cm-malcolm-provision` and
  `cm-malcolm-wait-ready` do:
  1. **Create `zeek/custom/__load__.zeek`.** `local.zeek` loads `site/custom`,
     and the compose file bind-mounts the checkout's `./zeek/custom` over the
     image's copy. In a checkout that directory holds only a `.gitignore`, which
     hides the image's `__load__.zeek`. Zeek then exits with a fatal error and
     writes no logs.
  2. **Set `PCAP_PIPELINE_VERBOSITY` in `config/upload-common.env`.** The
     services read that file after the process environment, and it sets the
     variable empty, so a value anywhere else is overridden. `-vv` there makes
     every file visible in `docker logs`.
  3. **Avoid the ZeroMQ publish race.** pcap-monitor publishes each pcap once,
     on a ZeroMQ PUB socket (port 30441) with no replay, so a processor that
     subscribes later never sees it. Suricata's processor starts the slowest.
     Wait until every processor logs `subscribed to topic at 30441` before the
     first pcap (`cm-malcolm-wait-ready`), or restart pcap-monitor afterwards.
  4. **Use sids of 9000101 and up for custom Suricata rules.** Malcolm's default
     OT rules (ELITEWOLF) use 1000001 and up, and Suricata rejects a clashing
     custom rule as a `Duplicate signature`. `cm-malcolm-provision` fails when
     `cherrymountain.rules` has a sid below 9000101 or no sid at all
     (`tests/soc/test_malcolm.py`).
- **Not yet verified:** a real `cm-malcolm` VM image with the mirror app's
  feed, the units under systemd, and Logstash, NetBox, and Strelka, which the runs
  above did not start
  ([FUTURE_WORK.md](../development/roadmap.md#the-first-run-on-a-phenix-host)).

## Wazuh rules on a real manager

- **Rules checked on a real manager.** Every line of
  `topology/phenix-injects/wazuh/samples.txt`, with the short timestamp of VyOS and
  the ISO 8601 one of Ubuntu 24.04's rsyslog, fires its rule in `wazuh-logtest` on a
  Wazuh 4.14.11 manager container, and so do the two rules that count drops and the
  one that counts failed logins
  (`tests/soc/test_wazuh_manager.py`, where Docker has the image). Two things that
  an earlier run on 4.14.1 did not show:
  - Wazuh's own `iptables` decoder takes a kernel line of the form
    `[uptime] word IN=` once the uptime has five digits (after 2 h 47 min), gives
    it the firewall type, and the range's rules, which are syslog rules, never
    see it. dmz-vpn's nftables prefix was `cm-wg-drop` and a space; it is
    `[cm-wg-drop]` with no space now, like a VyOS prefix, and the samples have
    lines with a day of uptime.
  - Rule 100104 counted with `if_matched_sid 100100`, which counts only the
    drops whose last rule is 100100: a drop at fw-edge (100103) or on a
    control-system port (100101) was never counted. It counts the group
    `cm_firewall` now, once a minute. dmz-vpn's drops are not in that group:
    rule 100106 counts them.

  The offline evaluator in
  `tests/soc/test_wazuh.py` models the four manager behaviors the rules depend
  on: Wazuh's own `kernel` decoder takes every kernel line first, so the
  firewall drop decoders are its children and rule 100100 matches
  `decoded_as kernel`; `<action>` is a plain string comparison, so anchored
  patterns never match; `!` in `<srcip>` does not negate (Wazuh 4 uses
  `negate="yes"`); and the children of a rule run highest level first and stop
  at the first match, so 100302 (cmadmin from the tunnel, level 12) would hide
  the approved-window rules 100305/100306 for that login, and 100307/100308
  carry them under 100302. It gives each event an hour and a day, so the rules of the
  approved window are tested in the window, at night, and on a weekend.

## VyOS IPsec spike

**VyOS build and the IPsec conduit.** The routers run a VyOS rolling build.
Rolling images report `999.<timestamp>`, not "1.5", because vyos-build T9547
changed versioning on 2026-10-31. The `vyos-ipsec` spike ran the utility conduit
on `999.202611082315`:

- phenix's rendered IPsec config commits at first boot. The SA comes up as
  AES-256 with SHA-1 (`AES_CBC_256/HMAC_SHA1_96`) in under 15 seconds. ICMP,
  TCP 20000, and a DNP3 link-status frame cross the tunnel, and a capture on
  the host tap of the router's WAN NIC shows only ESP. (A capture inside the
  router also shows decrypted copies, so it is not evidence.)
- That SHA-1 suite, with Diffie-Hellman group 2 (VyOS's default), was the one of the
  phenix of the spike. The phenix of the range
  ([§16](../development/software.md)) sets `key-exchange ikev2`, AES-256,
  SHA-256, and group 19 in the IKE and ESP groups when both ends are VyOS routers
  of the experiment. The dry run checks that this is in the rendered configuration
  of both routers ([§17](../development/testing.md)). No VyOS router has run it yet.
- phenix up to v2026.11.12 writes the IKE proposal under `esp-group IKE-1W`
  and sets no `key-exchange`. This build commits those lines anyway, but the
  IKE group has no proposal, so the peers negotiate defaults, and it accepts
  the deprecated IKEv1. The official v2026.12.02 and later have the fix for that,
  and still use SHA-1 and group 2.
- Current rolling images name NICs in PCI slot order (vyos-1x
  `canonical_sort_key`), which matches phenix's `eth<index>`: the first
  topology interface was `eth0`.
- ACL syntax with a valueless `state established` and `state related` commits
  on this build.

## VyOS post-boot script

- **Router settings the templates cannot render.** phenix's vrouter templates
  cannot log a rule, set a syslog target, or match an IPsec policy.
  `topology/phenix-injects/vrouter/cm-vyos-config.sh` does all three after boot. A
  topology `commands` entry (a `cc exec`) runs it once per boot. It turns on
  `default-log` for every ruleset of the two firewalls, sends their logs to Wazuh,
  and requires IPsec on fw-edge's utility DNP3 rule. `--dry-run` makes the changes, prints
  `compare`, and discards them. `tools/netcheck/tests/test_vyos_config.py` runs
  the script against a stand-in VyOS shell (the commands per router, the
  run-once marker, the dry run, and the failure paths).
  - **How it talks to VyOS.** In a VyOS script `set`, `delete`, and `commit` are
    shell aliases, and `exit` is an alias that closes the session without ending
    the script. Bash expands an alias only at the start of a command as written,
    so the script's first form, which passed each change through a wrapper
    function, ran bash's own `set`: it changed nothing on any router and ended
    with status 0, and the test stand-in, which defined the commands as
    functions, could not show it. The `commit` alias hides a failure too: its
    function ends with two `unset` lines, so it returns 0 after a failed commit
    or while another session holds the lock. Changes and the commit now go to
    the programs behind the aliases (`my_set`, `my_delete`, `my_commit`), whose
    exit status tells whether VyOS took them. `cli-shell-api sessionChanged`
    tells a session with nothing to commit (isp-rtr and util-rtr, and every router after a
    reboot), which counts as done. After a failed commit the script saves
    nothing, writes no marker, and exits 1, so the next miniccc connect tries
    again. The stand-in defines aliases with the same shape. Still not run on
    a VyOS VM.
- **NTP.** Each router takes the time from its own server in the `ntp` app: fw-ot
  from ot-svc, and the other three from inet-traffic.
- **Router-local traffic is unfiltered.** The rendered rulesets filter only the
  `forward` chain, so traffic to a router's own address (IKE, SSH, the routers'
  own NTP and syslog) is not filtered. `netcheck` reports it as `local`. The
  multi-site variants differ at one place: the edge router of a site filters what
  its ISP links bring to the router itself
  ([PLANS.md 4.6](../multisite/PLANS.md#46-what-the-head-office-does)).
- **Unverified until a VM run:** that VyOS accepts the rulesets, the post-boot
  script (that the programs behind VyOS's `set`, `delete`, and `commit` take its
  paths: the syslog target, `default-log`, and the IPsec match on the utility rule),
  and the SoH probes. The script is injected into the image's persistence path, where the
  boot hook of the phenix VyOS image runs `*.script` files, and it waits for
  the boot commit before it changes anything; both were read from the vyos-1x
  and images-repository sources, not run.

## BBMD spike

**BACnet across `fw-ot`.** The BBMDs make FUXA's discovery work across the
router. The `bbmd` spike passed on a VyOS VM and on a Linux router, first with a
socket stand-in client and then with a real FUXA 1.3.5 (node-bacnet 0.2.4),
BACpypes3 BBMDs, device 3003, and a stateful default-drop ACL.

- **Nodes.** One BBMD runs on `ot-svc` (OPS) and one on `bas-bbmd` (BAS). Each
  BDT lists both. The BDT entries have no mask, so the sending BBMD unicasts to
  its peer, which rebroadcasts locally. That is the mode that crosses a router
  that does not forward directed broadcasts.
- **Why not on FUXA's host.** node-bacnet binds UDP 47808 there, so a BBMD
  cannot share the host.
- **Listening.** BACpypes3 hears broadcasts only on its subnet's directed
  broadcast address. FUXA sends to `255.255.255.255`, so the OPS BBMD starts
  with a `/0` prefix (for example `10.20.30.13/0:47808`), which makes its
  broadcast address `255.255.255.255`. The spike started both BBMDs that way.
  With a normal `/24` the Who-Is found nothing.
- **Flow.** FUXA broadcasts a Who-Is. The OPS BBMD forwards it to the BAS BBMD
  (rule 1), which rebroadcasts it on BAS. The device sends its I-Am to FUXA
  directly (rule 2), and FUXA then reads by unicast.
- **ACL.** The stateful ACL that only allows UDP 47808 between the BBMDs and
  their replies is not enough. Rules 1 and 2 above are the minimum. With real
  FUXA reading device 3003, the router counters were identical on VyOS and on
  the Linux router: rule 1 (OPS BBMD to BAS BBMD) matched 1 packet, the
  Forwarded-NPDU. Rule 2 (device to FUXA) matched 1, the device's I-Am. The
  established rule matched 18. Rule 3 (BAS BBMD to OPS BBMD) and the
  FUXA-to-device rule matched 0 (the spike numbers these rules 30, 50, 10, 40,
  and 20). The FUXA-to-device reads ride the I-Am's connection-tracking entry, so
  keep that rule for reads after the entry expires.
- **Unsolicited broadcast I-Ams.** A stand-in client bound to `0.0.0.0` heard a
  device's unsolicited broadcast I-Am through the BBMDs only with rule 3 in
  place, and rule 3 then matched (2 packets on netns, 5 on VyOS). FUXA binds its
  own address, so it never hears the rebroadcast, and rule 3 matters only for
  other clients. Rule 3 is therefore optional.
- **FUXA's own behavior** (read from its driver and shown by captures):
  - The Who-Is goes to the device's `broadcastAddress` property, which the
    design leaves unset on `scada-fuxa` so that discovery uses the BBMDs; FUXA
    reports a device "connected" on any first I-Am, so SoH reads a tag value
    ([§8.1](../range/building.md),
    [§15.4](../range/phenix.md#state-of-health)).
  - FUXA sends its Who-Is once, at connect. A device whose ACL rule appears
    later is not found until the runtime reconnects.
  - A device FUXA has not discovered is polled by broadcast, one
    ReadPropertyMultiple per second per tag group. The BBMDs forward each one
    (a run counted 157 forwarded packets in about two and a half minutes).

## OpenPLC provisioning

**Provisioning (v4).** The `openplc-v4` spike chose v4 (runtime v4.3.2, run in
Docker only; a VM reboot and VM RAM were not tested). v4.3.x is strucpp-based,
so the runtime compiles generated C++, not MatIEC output, when a ZIP is
uploaded.

1. **Build the program ZIP.** `plc/plc-cellar/build_zip.sh` builds the ci
   slice's ZIP and `plc/common/build_zip.sh` the ZIPs of all five PLCs for the
   full and lite variants (`topology/phenix-injects/openplc/<variant>/<plc>.zip`, with
   the alarm logic generated from `alarms.json` and the strucpp
   `debug_map.json` inside; [plc/common/README.md](https://github.com/GhostofGoes/brew/blob/main/plc/common/README.md)). Both
   build headless, with strucpp pinned at v0.8.1 (`c66424cd`), and the ZIPs are
   committed through Git LFS. This compiler computes `REAL` in single precision,
   as IEC 61131-3 defines it. The OpenPLC Editor (4.3.3 or later, as the runtime reports in
   `/api/capabilities`; runtime 4.4 asks for 4.3.5) stays optional. The ZIP must carry:
   - `generated.cpp`, `generated.hpp`, and `generated_debug.cpp`
   - `defines.h`, with the real `PROGRAM_MD5`
   - `strucpp_runtime/include/`
   - `conf/<plugin>.json` for each plugin
   - `retain.conf`, which turns on the runtime's store for `VAR RETAIN`
     variables (the ZIPs of all five PLCs; the ci slice's has none)

   Without `generated_debug.cpp`, `start-plc` answers `START:OK` but the
   program never loads (`undefined symbol ...debug_array_count`, and the
   status stays `STATUS:EMPTY`).
2. **Plugin configs.** A plugin with no matching `conf/<name>.json` is
   disabled, and a ZIP with no `conf/` disables all of them.
   - `plantgen` generates `modbus_master.json` and `modbus_slave.json`, with an
     explicit `buffer_mapping`
     ([§12.5](../range/control.md#addressing-conventions)).
   - The `cherrymountain` app generates the `opcua` and `s7comm` configs.
     `conf/opcua.json` needs `format_version: 2` and a per-variable `size`, and
     it addresses each variable by `arr`/`elem` from the compile's
     `debug_map.json`, not by name. The app therefore derives OPC UA configs
     from the compiled program, not from `plant.yaml` alone.
   - OPC UA must bind `0.0.0.0`. The template's `localhost` endpoint starts but
     refuses remote clients, so the endpoint is rebound to the PLC's CTRL
     address.
3. A boot script repacks the ZIP with that node's plugin configs.
4. The script creates the admin user (`POST /api/create-user`), logs in,
   uploads the ZIP (`POST /api/upload-file`, field `file`), polls
   `/api/compilation-status`, and calls `/api/start-plc`. `START:OK` does not
   prove the program loaded, so the script then polls `/api/status` for
   `STATUS:RUNNING`. The runtime sets `compilation-status` to `COMPILING`
   before it answers an accepted upload (read in the source of v4.3.2, and
   checked by `tests/integration/openplc_provision.sh`), so the state of the
   previous build cannot be taken for this one. As a guard against
   a version that changes this order, the script and `cm_plc_tool.py` accept a
   final state only after a busy state, or after a 60-second grace.
   `cm_plc_tool.py --json` prints the outcome as one JSON object for scripted
   use. **An upload stops the PLC**, and its outputs read 0 until the new
   program runs ([§9.6](simulation-validation.md)).
5. The runtime auto-starts the program on later boots (checked with a
   container restart only).

## OpenPLC stalls, crashes, and the v3 fallback

**A stall, a crash, and OPC UA after a stop.** Measured in Docker with v4.3.2, on
a loaded machine, so the times are long:

- **A stall of about 1 s stops the PLC.** The runtime's watchdog acts when one scan
  takes 10 periods of the 100 ms task. A runtime that was paused for 0.6 s went on;
  pauses of 1.5, 4, and 12 s ended, all but one, with every output at 0 and the
  state `ERROR`. (v4.4.1 restarted in a safe mode without the program after 4 s.)
  The runtime does not start the program again. `cm-openplc-watch.service` on
  each PLC does: it asks for the status every 10 s and calls `start-plc` after
  two readings of `ERROR`, because the runtime says `ERROR` for a moment too
  while its core starts. The outputs are thus 0 for about half a minute. A
  program that faults again waits 10 s, 20 s, 40 s, and up to 10 minutes for its
  next start, until it has run for 10 minutes. The unit leaves every other state
  alone. `STOPPED` is a stop by a person, an engineer or an attacker, and stays
  visible in SoH until somebody starts the program. The journal of the unit has a
  line for every start. The script was run against v4.3.2 in Docker, and the unit
  under systemd 255 in a container with a stand-in for the runtime. A phenix host
  that is short of CPU could stall several PLCs at once, so keep the host's load
  below its number of cores.
- **A crash of the runtime's core repairs itself.** The remote I/O keeps the last
  commands until the web server has started the core and the program again: 17 to
  24 s, and about 90 s after three kills in a row. The outputs can read 0 for
  about 0.3 s when the PLC comes back. After three crashes within 30 s the runtime
  starts in the safe mode (read in the source).
- **`STATUS:RUNNING` does not mean that OPC UA answers.** After a stop, port 4840
  stays open and the open sessions hang. After the next start, plc-brewhouse's
  server answered 9 to 27 s later than the status said `RUNNING`, and a connected
  client then recovered by itself. v4.4.0 fixes this.
- **The S7 server needs a patch.** Snap7 gives the `s7comm` plugin the size of a
  request in elements of the type that the client names, and the address of a bit in
  bits. The plugin of v4.3.2 takes both for bytes. A client that wrote a `WORD`, an
  `INT`, or a `REAL` got an OK and nothing was stored, one that read it got 0, and a
  bit was looked for at another address. FUXA reads the data blocks as bytes and writes
  a tag as one `WORD`, so the values of plc-packaging were right on its screens and the
  operator's buttons did nothing. The `cm-openplc` build patches the plugin
  ([images/README.md](https://github.com/GhostofGoes/brew/blob/main/images/README.md#cm-openplc)): a request that is answered OK is
  done, whatever its type, and one that goes past the end of a block is refused whole.
  The fault is in the server and every S7 client meets it, so FUXA is left as it is.
  v4.4.1 and the development branch of December 2026 have the same file, so the patch
  stays with an update; another version of the file fails the image build.

**Memory.** With all four plugins (`modbus_master`, `modbus_slave`, `opcua`,
`s7comm`) running and a program of three variables, the container used 161 MiB
at steady state. The compile sets the peak: the five full programs took 275 to
360 MiB with three compile jobs at a time (`tests/integration/plc_zips.py`), so
a PLC VM of 1 GB should have room. The runtime's `compile.sh` caps parallel jobs at the
smaller of `nproc - 1` and the RAM in GB.

**v3 fallback.** The spike found v4 can be provisioned unattended, so v3 is
retired. For reference, the pattern would have been GRFICSv3's: bake
`compile_program.sh <prog>.st` into the image, and inject `openplc.db` (with a
`Programs` row and `Start_run_mode=true`), `active_program`, `st_files/`, and
`mbconfig.cfg`. v3 is archived, has no OPC UA, and gains DNP3, so a range whose
brewhouse PLC serves OPC UA cannot fall back to it.

## FUXA spike

The script ran three times against a FUXA 1.3.5 container (import, skipped
re-run, a missing device failing) and, operator step included, against a
FUXA 1.3.6 server at the image's pin with `secureEnabled` on (a first run,
then a re-run that changed nothing). After it, the seeded password no longer works, and tokens
survive both the runtime restart and a full restart of FUXA.

- **Verified in the spike:** FUXA's own OPC UA, S7, Modbus TCP, and BACnet
  drivers read live values from the OpenPLC v4 plugins and a BACpypes3
  responder. The spike wrote nothing over S7, and so it did not find the fault of the
  S7 server ([§12.1](../range/control.md)). FUXA's process RSS was
  174 MB with four devices polling at 1 s.
  A posted project's views were seen rendered in a browser against FUXA 1.3.6 ([topology/fuxa/README.md](https://github.com/GhostofGoes/brew/blob/main/topology/fuxa/README.md#the-brand-on-fuxas-screens)).
  Not done: a 10-minute memory soak.
- **Every tag that an operator may write, checked in Docker.** A FUXA 1.3.6 server with
  the generated projects wrote each one, over S7, OPC UA, Modbus, and BACnet, and
  another client read it back at the PLC (the five full programs on OpenPLC, with the
  offline simulation as their field) or at the BACnet module. On the packaging views, in
  a browser, Reset, Start, Stop, Hold, Unhold, the mode, and the speed reached the
  simulated line. Some values change after they arrive, as meant: the program clears a
  command that it has taken, limits a setpoint to its range, and writes a fermenter's
  setpoints itself while that fermenter's profile is on. FUXA cuts a Modbus value to a
  whole register, so a setpoint can arrive 0.01 low (2.55 vol as 2.54, 4.6 as 4.59).

## ot-sim build recipe

- **Noble for every node, DNP3 included.** ot-sim's README lists Ubuntu 20.04
  as the last known-good DNP3 build, but the `otsim-noble` spike built the C++
  DNP3 module (opendnp3 3.1.2) on noble with gcc 13.3 without patches, and the
  upstream end-to-end test passed (Class 0 scan, trip and close, through a
  Modbus gateway into HELICS and OpenDSS). The spike ran in Docker, not a VM
  image, and no systemd unit was tried. No focal image is needed.
- **Build recipe pins:**
  - Build `pyzmq` from source (`pip install --no-binary pyzmq`, which needs
    `libzmq3-dev`). The default wheel bundles a libzmq that collides with the
    one HELICS bundles, and the ot-sim I/O module segfaults. The CPU module
    then restarts the dying module, and the retry fails with `duplicate
    federate name detected`, which hides the crash.
  - `pydnp3` does not build on noble, so it is not installed. The C++ DNP3
    master (`ot-sim-e2e-dnp3-master`, built with `-DBUILD_E2E=ON`) replaces
    it.
  - ot-sim's example OpenDSS federate needs `opendssdirect.py ~=0.8.4`: it
    opens terminal 0, and version 0.9 fails with `Invalid terminal index
    (0)`. The range's own power model does not do that and uses `~=0.9.4`.
  - Build only the Go modules the range runs (cpu, modbus, logic, and telnet).
    `make install` also builds sunspec, whose rule installs a tool at its latest
    version and with it a newer Go toolchain. noble's Go 1.22 builds the four;
    the image sets `GOTOOLCHAIN=local`, so a module that asks for more fails the
    build. An offline build must pre-seed the Go module cache.
  - A constraints list holds the version of every Python package, because
    ot-sim itself pins only `helics`.
  - The systemd unit puts both `/usr/local/bin` and the venv `bin`
    (`/opt/otsim-venv/bin`) on `PATH`, because the CPU module finds the other
    modules through `PATH`.
  - A root XML comment before `<ot-sim>` makes the C++ DNP3 module reject the
    config ("missing root 'ot-sim' element").
  - Import `helics` before `zmq` in one process: both ask for `libzmq.so.5`, and
    libhelics needs symbols that only its own copy exports.
  - opendnp3 reached its end of life on 2022-09-01 and gets no fixes. It stays
    because ot-sim is built on it, and its DNP3 ports are reachable only inside
    the range.
