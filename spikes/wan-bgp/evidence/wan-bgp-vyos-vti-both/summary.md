### Spike wan-bgp-vyos-vti-both: PASS

- PASS: phenix rendered the bgp block of shadecast as the generator's routing commands, and then its config list, before the commit (68 commands from the block, 1 from the list; /phenix/experiments/spike-wan-bgp/vrouter/shadecast.boot)
- PASS: phenix rendered the bgp block of tumbleweed as the generator's routing commands, and then its config list, before the commit (68 commands from the block, 1 from the list; /phenix/experiments/spike-wan-bgp/vrouter/tumbleweed.boot)
- PASS: phenix rendered the bgp block of fr-fw-edge as the generator's routing commands, and then its config list, before the commit (152 commands from the block, 136 from the list; /phenix/experiments/spike-wan-bgp/vrouter/fr-fw-edge.boot)
- PASS: phenix rendered the bgp block of fc-fw-edge as the generator's routing commands, and then its config list, before the commit (108 commands from the block, 161 from the list; /phenix/experiments/spike-wan-bgp/vrouter/fc-fw-edge.boot)
- PASS: shadecast committed the rendered configuration at first boot (20
Dec 26 07:02:54 vyos commit[2545]: Successful change to active configuration by user root on unknown
Dec 26 07:02:54 vyos vyos-router[2581]: /usr/lib/live/mount/persistence/boot/vyos/rw/config/scri)
- PASS: shadecast holds every command of the generator after the commit (all 69 lines are in `show configuration commands`)
- PASS: tumbleweed committed the rendered configuration at first boot (20
Dec 26 07:02:46 vyos commit[2558]: Successful change to active configuration by user root on unknown
Dec 26 07:02:46 vyos vyos-router[2596]: /usr/lib/live/mount/persistence/boot/vyos/rw/config/scri)
- PASS: tumbleweed holds every command of the generator after the commit (all 69 lines are in `show configuration commands`)
- PASS: fr-fw-edge committed the rendered configuration at first boot (44
Dec 26 07:02:49 vyos commit[2554]: Successful change to active configuration by user root on unknown
Dec 26 07:02:49 vyos vyos-router[2590]: /usr/lib/live/mount/persistence/boot/vyos/rw/config/scri)
- PASS: fr-fw-edge holds every command of the generator after the commit (all 288 lines are in `show configuration commands`)
- PASS: fc-fw-edge committed the rendered configuration at first boot (21
Dec 26 07:02:53 vyos commit[2548]: Successful change to active configuration by user root on unknown
Dec 26 07:02:53 vyos vyos-router[2584]: /usr/lib/live/mount/persistence/boot/vyos/rw/config/scri)
- PASS: fc-fw-edge holds every command of the generator after the commit (all 269 lines are in `show configuration commands`)
- PASS: all 2 BGP sessions of shadecast are Established ({"198.18.0.18 (Tumbleweed Fiber)": "Established", "203.0.113.2 (Head office and Front Range brewery edge)": "Established"})
- PASS: all 2 BGP sessions of tumbleweed are Established ({"198.18.0.17 (ShadeCast Cable)": "Established", "198.18.101.2 (Head office and Front Range brewery edge)": "Established"})
- PASS: all 4 BGP sessions of fr-fw-edge are Established ({"10.255.0.1 (overlay fc-a)": "Established", "10.255.0.3 (overlay fc-b)": "Established", "198.18.101.1 (Tumbleweed Fiber)": "Established", "203.0.113.1 (ShadeCast Cable)": "Established"})
- PASS: all 2 BGP sessions of fc-fw-edge are Established ({"10.255.0.0 (overlay fc-a)": "Established", "10.255.0.2 (overlay fc-b)": "Established"})
- PASS: the head office installs a default route through each ISP, with its endpoint as the source (default nhid 26 proto bgp src 198.18.105.1 metric 20 nexthop via 198.18.101.1 dev eth1 weight 1 nexthop via 203.0.113.1 dev eth0 weight 1)
- PASS: the packets of fc-a leave through eth0, the uplink to shadecast (wants eth0 by the rule `from 203.0.113.10`: 198.18.105.1 from 203.0.113.10 via 203.0.113.9 dev eth0 table 101 uid 0 cache)
- PASS: the packets of fc-b leave through eth1, the uplink to tumbleweed (wants eth1 by the rule `from 198.18.101.10`: 198.18.105.1 from 198.18.101.10 via 198.18.101.9 dev eth1 table 102 uid 0 cache)
- PASS: both VTIs are up, each with its IPsec SA installed (vti101@NONE UNKNOWN <NOARP,UP,LOWER_UP> vti102@NONE UNKNOWN <NOARP,UP,LOWER_UP> sas fc-a 2 sas fc-b 2)
- PASS: the site reaches the head office's block through its primary tunnel (10.20.30.11 via 10.255.0.0 dev vti101 src 10.21.10.1 uid 0 cache 10.20.0.0/16 nhid 34 via 10.255.0.0 dev vti101 proto bgp src 10.21.10.1 metric 20)
- PASS: the head office reaches the site's block through the same tunnel (10.21.0.0/16 nhid 37 via 10.255.0.1 dev vti101 proto bgp src 10.20.30.1 metric 20)
- PASS: each edge sends its own traffic into a tunnel from its LAN address (fc-fw-edge: 10.20.30.11 via 10.255.0.0 dev vti101 src 10.21.10.1 uid 0 cache; fr-fw-edge: 10.21.10.11 via 10.255.0.1 dev vti101 src 10.20.30.1 uid 0 cache)
- PASS: a 1400-byte packet with DF set crosses each tunnel, and a larger one is refused at the edge ({"fc-a": ["3 packets transmitted, 3 received, 0% packet loss, time 2003ms rtt min/avg/max/mdev = 0.992/1.129/1.236/0.101 ms", "PING 10.255.0.0 (10.255.0.0) 1373(1401) bytes of data. ping: local error:)
- PASS: a host at the site reaches a host at the head office (--- 10.20.30.11 ping statistics ---
10 packets transmitted, 10 received, 0% packet loss, time 1805ms
rtt min/avg/max/mdev = 1.733/2.237/4.352/0.717 ms)
- PASS: no edge would send an unused private address out of an uplink (16 probes; 10.0.0.0/8 is a blackhole at 2 of 2 edges)
- PASS: the head office refuses another site's network when the site announces it (fc-fw-edge offered 192.168.20.0/24 on 2 tunnels: True (0 0 i *> 10.21.0.0/16 0.0.0.0 0 0 i *> 192.168.20.0/24 0.0.0.0 0 0 i Total number of prefixes 3, total number of paths 3). The head office's list)
- PASS: the head office refuses a more-specific of the head office's own block when the site announces it (fc-fw-edge offered 10.20.99.0/24 on 2 tunnels: True (0 0 0 i *> 10.20.99.0/24 0.0.0.0 0 0 i *> 10.21.0.0/16 0.0.0.0 0 0 i Total number of prefixes 3, total number of paths 3). The head office's list o)
- PASS: the head office drops and logs a source that is not the site's when it comes out of the site's tunnel (forged source 10.12.0.99 (a block of ep-fw-edge); logged at the head office: 6 ipv4-FWD-filter-100-D]IN=vti101 6 ipv4-INP-filter-100-D]IN=vti101; from the site's own address: 3 packets transmitted, 3 )
- PASS: a host at the site reaches a public address as the address of the site's first uplink (5 packets transmitted, 5 received, 0% packet loss, time 804ms rtt min/avg/max/mdev = 1.333/1.483/1.713/0.136 ms; replies go to 203.0.113.10 (the uplink is 203.0.113.10))
- PASS: the site holds a failover default route for each uplink (default via 203.0.113.9 dev eth0 proto failover metric 10  | default via 198.18.101.9 dev eth1 proto failover metric 20 )
- PASS: a host at the head office reaches public addresses through both ISPs as the head office's NAT address (reached 6 of 6 ISP addresses; replies go to ['198.18.105.2']; uplinks used: ['eth0', 'eth1'])
- PASS: the head office sends each tunnel's packets through the ISP of the site's uplink (each tunnel returns through its own ISP: {"fc-a": "203.0.113.10 from 198.18.105.1 via 203.0.113.1 dev eth0 uid 0", "fc-b": "198.18.101.10 from 198.18.105.1 via 198.18.101.1 dev eth1 uid 0"})
- PASS: each edge refuses and logs what its ISP links must not bring, and still answers a ping (FRR listens: {"fr-fw-edge": true, "fc-fw-edge": true}; {"shadecast to 203.0.113.10 tcp 179": "dropped", "tumbleweed to 198.18.101.10 tcp 179": "dropped", "tumbleweed to 203.0.113.2 tcp 179": "dropped")
- PASS: no ISP link of an edge has an IPv6 address ({"fr-fw-edge eth0": "end", "fr-fw-edge eth1": "end", "fc-fw-edge eth0": "end", "fc-fw-edge eth1": "end"})
- PASS: each ISP can open a BGP session to the head office ({"shadecast": "open", "tumbleweed": "open"})
- PASS: the tunnels, BGP, and BFD come back through the filter after a clear (after 25 s: {"fr-fw-edge": "4 of 4 new BGP sessions, BFD 4 of 4 up; transmit intervals [1000] ms", "fc-fw-edge": "2 of 2 new BGP sessions, BFD 2 of 2 up; transmit intervals [1000] ms", "tunnels": "vti)
- PASS: the filter dropped no packet of a tunnel, and none of an ISP's BGP and BFD ({"fr-fw-edge": [], "fc-fw-edge": []})
- PASS: the site's edge answers the names of the site (9 of 42 names asked; wrong: none)
- PASS: for any other name, the site's edge gives an error at once (code2-answers0 after 1 ms)
- PASS: the site's edge gives an ISP no answer to a question for a name ({"shadecast at 203.0.113.10": "none", "tumbleweed at 198.18.101.10": "none"})
- PASS: every BFD session is up at the configured interval before the faults (fr-fw-edge: 4 of 4 up; transmit intervals [1000] ms; fc-fw-edge: 2 of 2 up; transmit intervals [1000] ms)
- PASS: the site moves to its second tunnel when its ShadeCast uplink goes silent (outage 2.6 s (13 of 300 pings lost; BFD detects in 3 s); now on vti102; --- 10.20.30.11 ping statistics --- 300 packets transmitted, 287 received, 4.33333% packet loss, time 60071ms rtt min/avg/max/md)
- PASS: the site's default route moves to its second uplink, and a new flow reaches a public address (default routes: default via 198.18.101.9 dev eth1 proto failover metric 20  | ; 5 packets transmitted, 5 received, 0% packet loss, time 804ms rtt min/avg/max/mdev = 1.463/1.546/1.743/0.100 ms)
- PASS: the site's default route returns to its first uplink after the repair (default via 203.0.113.9 dev eth0 proto failover metric 10  | default via 198.18.101.9 dev eth1 proto failover metric 20  | )
- PASS: the site returns to its primary tunnel after the repair (the fault dropped 218 packets; outage on the way back 0.0 s (0 lost); now on vti101)
- PASS: both tunnels are as configured after the site's uplink failed and came back (vti101@NONE UNKNOWN <NOARP,UP,LOWER_UP> vti102@NONE UNKNOWN <NOARP,UP,LOWER_UP> sas fc-a 4 sas fc-b 2)
- PASS: the site keeps the head office when the head office loses its ShadeCast uplink (outage 2.6 s (13 of 300 lost); the site stayed on vti101; ShadeCast's best path to the head office is '64501 64505')
- PASS: both tunnels are as configured while the head office is on one ISP (vti101@NONE UNKNOWN <NOARP,UP,LOWER_UP> vti102@NONE UNKNOWN <NOARP,UP,LOWER_UP> sas fc-a 4 sas fc-b 2)
- PASS: the repair costs nothing, and the site is on its primary tunnel (the fault dropped 472 packets; outage 0.0 s (0 lost); now on vti101)
- PASS: the head office's ShadeCast fault never ends the BGP session of the site's second tunnel (the session of fc-b stayed up in all 6 rounds)
- PASS: in 6 rounds of the head office's uplink fault, every outage is shorter than the hold time (outages [2.6, 2.8, 2.2, 2.4, 2.6, 2.6] s; 0 of 6 rounds reached 4.0 s: [])
- PASS: with its uplink's link down, a tunnel does not move to the other uplink (0 of the first tunnel's packets left through eth1 in 20 s; its route lookup now answers `RTNETLINK answers: Invalid argument` (a blackhole route answers Invalid argument); traffic on vti102)
- PASS: the tunnel returns when the link does (vti101)
- PASS: after 200 s of silence on its uplink, the first tunnel comes back by itself (on vti101 14 s after the repair (the fault dropped 794 packets). The first tunnel before the repair: fc-a: #27, CONNECTING, IKEv2, 5083477f04b4bf1b_i* 0000000000000000_r fc-a: #26, CONNECTING, IKEv2, )
- PASS: both tunnels are as configured after all the faults (vti101@NONE UNKNOWN <NOARP,UP,LOWER_UP> vti102@NONE UNKNOWN <NOARP,UP,LOWER_UP> sas fc-a 15 sas fc-b 2)
- PASS: the head office's edge comes back from a reboot with its configuration (seconds after the reboot command: {"edge answers": 59, "its BGP sessions are up": 64}; 0 of 288 config lines missing: [])
- PASS: after the head office's edge restarts, the site reaches the head office again by itself (outage 53.2 s (272 of 3000 pings lost); seconds after the reboot command: {"edge answers": 59, "its BGP sessions are up": 64, "the site routes through its primary tunnel": 70, "traffic is back": 54}; )
- PASS: both tunnels are as configured after the head office's restart (vti101@NONE UNKNOWN <NOARP,UP,LOWER_UP> vti102@NONE UNKNOWN <NOARP,UP,LOWER_UP> sas fc-a 16 sas fc-b 3)
- PASS: the head office's edge comes back from a crash with its configuration (seconds after the reboot command: {"edge answers": 55, "its BGP sessions are up": 70}; 0 of 288 config lines missing: [])
- PASS: after the head office's edge crashes, the site reaches the head office again by itself (outage 52.8 s (268 of 3000 pings lost); seconds after the reboot command: {"edge answers": 55, "its BGP sessions are up": 70, "the site routes through its primary tunnel": 76, "traffic is back": 52}; )
- PASS: both tunnels are as configured after the head office's crash (vti101@NONE UNKNOWN <NOARP,UP,LOWER_UP> vti102@NONE UNKNOWN <NOARP,UP,LOWER_UP> sas fc-a 17 sas fc-b 4)
- PASS: each ISP takes its default route back when it loses the prefix that the route depends on (both default routes before: True; none 15 s after the ISPs lost each other (the BGP hold time is 9 s): (no default route))
- PASS: both default routes and the site's primary tunnel return when the ISPs peer again (both default routes 8 s after the repair: default nhid 20 proto bgp src 198.18.105.1 metric 20 nexthop via 198.18.101.1 dev eth1 weight 1 nexthop via 203.0.113.1 dev eth0 weight 1; the site is on vti1)

Versions:
- phenix: Branch 2d2ffa1 [ghostofgoes/sceptre-phenix] (commit 2d2ffa1) Sat Dec 26 06:59:21 UTC 2026
- minimega: runnervmdxvd2: minimega 3.4.0 a3d03551550403447bfa164c2893b2bc41417b48 2026-12-26
- qemu: Copyright (c) 2003-2023 Fabrice Bellard and the QEMU Project developers
- ovs: DB Schema 8.5.1
- phenix-ref: 2d2ffa18617e73ab3800103f5c0470b45dac1477
- images-ref: 525188a54e23456bdf44e8c3d64c1b92131ecbe9
