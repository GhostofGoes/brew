#!/bin/vbash
source /opt/vyatta/etc/functions/script-template
configure
# ------------------------------ Interfaces -------------------------------
set interfaces ethernet eth0 address 203.0.113.10/30
set interfaces ethernet eth1 address 198.18.101.10/30
set interfaces ethernet eth2 address 10.21.10.1/24
# ---------------------------------- SNAT ---------------------------------
# ---------------------------------- DNAT ---------------------------------
# ----------------------------- Traffic-Policy ----------------------------
# -------------------------------- Firewall -------------------------------
# --------------------------------- Routes --------------------------------
# ---------------------------------- OSPF ---------------------------------
# --------------------------------- IPsec ---------------------------------
# -------------------------------- Services -------------------------------
# SSH
# NTP
delete service ntp
# SNMP
# --------------------------------- System --------------------------------
set system host-name fc-fw-edge
# ---------------------------------- BGP ----------------------------------
set protocols bfd profile WAN interval transmit 1000
set protocols bfd profile WAN interval receive 1000
set protocols bfd profile WAN interval multiplier 3
set policy prefix-list SITE-FR rule 10 action permit
set policy prefix-list SITE-FR rule 10 prefix 10.10.0.0/16
set policy prefix-list SITE-FR rule 10 le 24
set policy prefix-list SITE-FR rule 20 action permit
set policy prefix-list SITE-FR rule 20 prefix 10.20.0.0/16
set policy prefix-list SITE-FR rule 20 le 24
set policy prefix-list SITE-FR rule 30 action permit
set policy prefix-list SITE-FR rule 30 prefix 10.30.0.0/16
set policy prefix-list SITE-FR rule 30 le 24
set policy prefix-list SITE-FR rule 40 action permit
set policy prefix-list SITE-FR rule 40 prefix 10.40.0.0/16
set policy prefix-list SITE-FR rule 40 le 24
set policy prefix-list SITE-NETS rule 10 action permit
set policy prefix-list SITE-NETS rule 10 prefix 10.10.0.0/16
set policy prefix-list SITE-NETS rule 10 le 24
set policy prefix-list SITE-NETS rule 20 action permit
set policy prefix-list SITE-NETS rule 20 prefix 10.20.0.0/16
set policy prefix-list SITE-NETS rule 20 le 24
set policy prefix-list SITE-NETS rule 30 action permit
set policy prefix-list SITE-NETS rule 30 prefix 10.30.0.0/16
set policy prefix-list SITE-NETS rule 30 le 24
set policy prefix-list SITE-NETS rule 40 action permit
set policy prefix-list SITE-NETS rule 40 prefix 10.40.0.0/16
set policy prefix-list SITE-NETS rule 40 le 24
set policy prefix-list SITE-NETS rule 50 action permit
set policy prefix-list SITE-NETS rule 50 prefix 10.11.0.0/16
set policy prefix-list SITE-NETS rule 50 le 24
set policy prefix-list SITE-NETS rule 60 action permit
set policy prefix-list SITE-NETS rule 60 prefix 10.21.0.0/16
set policy prefix-list SITE-NETS rule 60 le 24
set policy prefix-list SITE-NETS rule 70 action permit
set policy prefix-list SITE-NETS rule 70 prefix 10.12.0.0/16
set policy prefix-list SITE-NETS rule 70 le 24
set policy prefix-list SITE-NETS rule 80 action permit
set policy prefix-list SITE-NETS rule 80 prefix 10.22.0.0/16
set policy prefix-list SITE-NETS rule 80 le 24
set policy prefix-list SITE-NETS rule 90 action permit
set policy prefix-list SITE-NETS rule 90 prefix 10.32.0.0/16
set policy prefix-list SITE-NETS rule 90 le 24
set policy prefix-list SITE-NETS rule 100 action permit
set policy prefix-list SITE-NETS rule 100 prefix 10.42.0.0/16
set policy prefix-list SITE-NETS rule 100 le 24
set policy prefix-list SITE-NETS rule 110 action permit
set policy prefix-list SITE-NETS rule 110 prefix 192.168.10.0/24
set policy prefix-list SITE-NETS rule 120 action permit
set policy prefix-list SITE-NETS rule 120 prefix 192.168.20.0/24
set policy prefix-list SITE-NETS rule 130 action permit
set policy prefix-list SITE-NETS rule 130 prefix 192.168.30.0/24
set policy prefix-list SITE-FC rule 10 action permit
set policy prefix-list SITE-FC rule 10 prefix 10.11.0.0/16
set policy prefix-list SITE-FC rule 10 le 24
set policy prefix-list SITE-FC rule 20 action permit
set policy prefix-list SITE-FC rule 20 prefix 10.21.0.0/16
set policy prefix-list SITE-FC rule 20 le 24
set policy prefix-list SITE-EP rule 10 action permit
set policy prefix-list SITE-EP rule 10 prefix 10.12.0.0/16
set policy prefix-list SITE-EP rule 10 le 24
set policy prefix-list SITE-EP rule 20 action permit
set policy prefix-list SITE-EP rule 20 prefix 10.22.0.0/16
set policy prefix-list SITE-EP rule 20 le 24
set policy prefix-list SITE-EP rule 30 action permit
set policy prefix-list SITE-EP rule 30 prefix 10.32.0.0/16
set policy prefix-list SITE-EP rule 30 le 24
set policy prefix-list SITE-EP rule 40 action permit
set policy prefix-list SITE-EP rule 40 prefix 10.42.0.0/16
set policy prefix-list SITE-EP rule 40 le 24
set policy prefix-list SITE-CS rule 10 action permit
set policy prefix-list SITE-CS rule 10 prefix 192.168.10.0/24
set policy prefix-list SITE-CS rule 20 action permit
set policy prefix-list SITE-CS rule 20 prefix 192.168.20.0/24
set policy prefix-list SITE-CS rule 30 action permit
set policy prefix-list SITE-CS rule 30 prefix 192.168.30.0/24
set policy route-map OVERLAY-PRIMARY rule 10 action permit
set policy route-map OVERLAY-PRIMARY rule 10 match ip address prefix-list SITE-NETS
set policy route-map OVERLAY-PRIMARY rule 10 set local-preference 200
set policy route-map OVERLAY-BACKUP rule 10 action permit
set policy route-map OVERLAY-BACKUP rule 10 match ip address prefix-list SITE-NETS
set policy route-map OVERLAY-BACKUP rule 10 set local-preference 100
set policy route-map OVERLAY-OUT rule 10 action permit
set policy route-map OVERLAY-OUT rule 10 match ip address prefix-list SITE-FC
set policy route-map SET-SOURCE rule 15 action permit
set policy route-map SET-SOURCE rule 15 match ip address prefix-list SITE-NETS
set policy route-map SET-SOURCE rule 15 set src 10.21.10.1
set policy route-map SET-SOURCE rule 20 action permit
set protocols bgp system-as 65020
set protocols bgp parameters router-id 10.255.2.1
set protocols bgp parameters log-neighbor-changes
set protocols bgp address-family ipv4-unicast network 10.11.0.0/16
set protocols bgp address-family ipv4-unicast network 10.21.0.0/16
set protocols bgp neighbor 10.255.0.0 remote-as 64505
set protocols bgp neighbor 10.255.0.0 description 'overlay fc-a'
set protocols bgp neighbor 10.255.0.0 timers keepalive 3
set protocols bgp neighbor 10.255.0.0 timers holdtime 9
set protocols bgp neighbor 10.255.0.0 timers connect 5
set protocols bgp neighbor 10.255.0.0 bfd profile WAN
set protocols bgp neighbor 10.255.0.0 address-family ipv4-unicast route-map import OVERLAY-PRIMARY
set protocols bgp neighbor 10.255.0.0 address-family ipv4-unicast route-map export OVERLAY-OUT
set protocols bgp neighbor 10.255.0.2 remote-as 64505
set protocols bgp neighbor 10.255.0.2 description 'overlay fc-b'
set protocols bgp neighbor 10.255.0.2 timers keepalive 3
set protocols bgp neighbor 10.255.0.2 timers holdtime 9
set protocols bgp neighbor 10.255.0.2 timers connect 5
set protocols bgp neighbor 10.255.0.2 bfd profile WAN
set protocols bgp neighbor 10.255.0.2 address-family ipv4-unicast route-map import OVERLAY-BACKUP
set protocols bgp neighbor 10.255.0.2 address-family ipv4-unicast route-map export OVERLAY-OUT
# ------------------------------ Extra config -----------------------------
set protocols failover route 0.0.0.0/0 next-hop 203.0.113.9 interface eth0
set protocols failover route 0.0.0.0/0 next-hop 203.0.113.9 metric 10
set protocols failover route 0.0.0.0/0 next-hop 203.0.113.9 check target 203.0.113.9 interface eth0
set protocols failover route 0.0.0.0/0 next-hop 203.0.113.9 check timeout 2
set protocols failover route 0.0.0.0/0 next-hop 198.18.101.9 interface eth1
set protocols failover route 0.0.0.0/0 next-hop 198.18.101.9 metric 20
set protocols failover route 0.0.0.0/0 next-hop 198.18.101.9 check target 198.18.101.9 interface eth1
set protocols failover route 0.0.0.0/0 next-hop 198.18.101.9 check timeout 2
set system ip protocol bgp route-map SET-SOURCE
set protocols static route 10.11.0.0/16 blackhole distance 250
set protocols static route 10.21.0.0/16 blackhole distance 250
set protocols static route 10.0.0.0/8 blackhole distance 254
set protocols static route 172.16.0.0/12 blackhole distance 254
set protocols static route 192.168.0.0/16 blackhole distance 254
set vpn ipsec options disable-route-autoinstall
set vpn ipsec ike-group WAN key-exchange ikev2
set vpn ipsec ike-group WAN lifetime 28800
set vpn ipsec ike-group WAN close-action start
set vpn ipsec ike-group WAN dead-peer-detection action restart
set vpn ipsec ike-group WAN dead-peer-detection interval 10
set vpn ipsec ike-group WAN dead-peer-detection timeout 30
set vpn ipsec ike-group WAN disable-mobike
set vpn ipsec ike-group WAN proposal 10 dh-group 14
set vpn ipsec ike-group WAN proposal 10 encryption aes256
set vpn ipsec ike-group WAN proposal 10 hash sha256
set vpn ipsec esp-group WAN lifetime 3600
set vpn ipsec esp-group WAN pfs dh-group14
set vpn ipsec esp-group WAN proposal 10 encryption aes256
set vpn ipsec esp-group WAN proposal 10 hash sha256
set vpn ipsec options retransmission attempts 3
set vpn ipsec options retransmission timeout 2
set vpn ipsec options retransmission base 1.8
set interfaces vti vti101 description 'fc-a over ShadeCast Cable'
set interfaces vti vti101 address 10.255.0.1/31
set interfaces vti vti101 mtu 1400
set interfaces vti vti101 ip adjust-mss clamp-mss-to-pmtu
set vpn ipsec authentication psk fc-a id '203.0.113.10'
set vpn ipsec authentication psk fc-a id '198.18.105.1'
set vpn ipsec authentication psk fc-a secret 'REDACTED'
set vpn ipsec site-to-site peer fc-a authentication mode pre-shared-secret
set vpn ipsec site-to-site peer fc-a authentication local-id '203.0.113.10'
set vpn ipsec site-to-site peer fc-a authentication remote-id '198.18.105.1'
set vpn ipsec site-to-site peer fc-a connection-type initiate
set vpn ipsec site-to-site peer fc-a ike-group WAN
set vpn ipsec site-to-site peer fc-a default-esp-group WAN
set vpn ipsec site-to-site peer fc-a local-address 203.0.113.10
set vpn ipsec site-to-site peer fc-a remote-address 198.18.105.1
set vpn ipsec site-to-site peer fc-a vti bind vti101
set vpn ipsec site-to-site peer fc-a vti esp-group WAN
set policy local-route rule 101 source address 203.0.113.10
set policy local-route rule 101 set table 101
set protocols static table 101 route 0.0.0.0/0 next-hop 203.0.113.9
set protocols static table 101 route 0.0.0.0/0 blackhole distance 250
set policy local-route rule 151 source address 203.0.113.10
set policy local-route rule 151 set table 151
set protocols static table 151 route 0.0.0.0/0 blackhole
set interfaces vti vti102 description 'fc-b over Tumbleweed Fiber'
set interfaces vti vti102 address 10.255.0.3/31
set interfaces vti vti102 mtu 1400
set interfaces vti vti102 ip adjust-mss clamp-mss-to-pmtu
set vpn ipsec authentication psk fc-b id '198.18.101.10'
set vpn ipsec authentication psk fc-b id '198.18.105.1'
set vpn ipsec authentication psk fc-b secret 'REDACTED'
set vpn ipsec site-to-site peer fc-b authentication mode pre-shared-secret
set vpn ipsec site-to-site peer fc-b authentication local-id '198.18.101.10'
set vpn ipsec site-to-site peer fc-b authentication remote-id '198.18.105.1'
set vpn ipsec site-to-site peer fc-b connection-type initiate
set vpn ipsec site-to-site peer fc-b ike-group WAN
set vpn ipsec site-to-site peer fc-b default-esp-group WAN
set vpn ipsec site-to-site peer fc-b local-address 198.18.101.10
set vpn ipsec site-to-site peer fc-b remote-address 198.18.105.1
set vpn ipsec site-to-site peer fc-b vti bind vti102
set vpn ipsec site-to-site peer fc-b vti esp-group WAN
set policy local-route rule 102 source address 198.18.101.10
set policy local-route rule 102 set table 102
set protocols static table 102 route 0.0.0.0/0 next-hop 198.18.101.9
set protocols static table 102 route 0.0.0.0/0 blackhole distance 250
set policy local-route rule 152 source address 198.18.101.10
set policy local-route rule 152 set table 152
set protocols static table 152 route 0.0.0.0/0 blackhole
set firewall group network-group PRIVATE network 10.0.0.0/8
set firewall group network-group PRIVATE network 172.16.0.0/12
set firewall group network-group PRIVATE network 192.168.0.0/16
set nat source rule 100 outbound-interface name eth0
set nat source rule 100 source group network-group PRIVATE
set nat source rule 100 translation address masquerade
set nat source rule 110 outbound-interface name eth1
set nat source rule 110 source group network-group PRIVATE
set nat source rule 110 translation address masquerade
set firewall group interface-group ISP-LINKS interface eth0
set firewall group interface-group ISP-LINKS interface eth1
set interfaces ethernet eth0 ipv6 address no-default-link-local
set interfaces ethernet eth1 ipv6 address no-default-link-local
set firewall group network-group TUNNEL-ENDS network 198.18.105.1/32
set firewall ipv4 input filter rule 300 action accept
set firewall ipv4 input filter rule 300 inbound-interface group ISP-LINKS
set firewall ipv4 input filter rule 300 state established
set firewall ipv4 input filter rule 300 state related
set firewall ipv4 input filter rule 301 action accept
set firewall ipv4 input filter rule 301 inbound-interface group ISP-LINKS
set firewall ipv4 input filter rule 301 protocol icmp
set firewall ipv4 input filter rule 302 action accept
set firewall ipv4 input filter rule 302 inbound-interface group ISP-LINKS
set firewall ipv4 input filter rule 302 source group network-group TUNNEL-ENDS
set firewall ipv4 input filter rule 302 protocol udp
set firewall ipv4 input filter rule 302 destination port 500,4500
set firewall ipv4 input filter rule 303 action accept
set firewall ipv4 input filter rule 303 inbound-interface group ISP-LINKS
set firewall ipv4 input filter rule 303 source group network-group TUNNEL-ENDS
set firewall ipv4 input filter rule 303 protocol esp
set firewall ipv4 input filter rule 399 action drop
set firewall ipv4 input filter rule 399 inbound-interface group ISP-LINKS
set firewall ipv4 input filter rule 399 log
set service dns forwarding listen-address 10.21.10.1
set service dns forwarding allow-from 10.21.10.0/24
set service dns forwarding recursion-exclude-address 0.0.0.0/0
set service dns forwarding recursion-exclude-address ::/0
set system static-host-mapping host-name fc-fw-edge.cherrymountain.test inet 203.0.113.10
set system static-host-mapping host-name fc-fw-edge.cherrymountain.test alias fc-fw-edge
set system static-host-mapping host-name fc-fw-edge-eth1.cherrymountain.test inet 198.18.102.2
set system static-host-mapping host-name fc-fw-edge-eth1.cherrymountain.test alias fc-fw-edge-eth1
set system static-host-mapping host-name fc-fw-edge-eth2.cherrymountain.test inet 10.11.10.1
set system static-host-mapping host-name fc-fw-edge-eth2.cherrymountain.test alias fc-fw-edge-eth2
set system static-host-mapping host-name fc-fw-edge-eth3.cherrymountain.test inet 10.21.10.1
set system static-host-mapping host-name fc-fw-edge-eth3.cherrymountain.test alias fc-fw-edge-eth3
set system static-host-mapping host-name fc-rio-brewhouse.cherrymountain.test inet 10.21.11.10
set system static-host-mapping host-name fc-rio-brewhouse.cherrymountain.test alias fc-rio-brewhouse
set system static-host-mapping host-name fc-rio-cellar.cherrymountain.test inet 10.21.12.10
set system static-host-mapping host-name fc-rio-cellar.cherrymountain.test alias fc-rio-cellar
set system static-host-mapping host-name fc-rio-utilities.cherrymountain.test inet 10.21.14.10
set system static-host-mapping host-name fc-rio-utilities.cherrymountain.test alias fc-rio-utilities
set system static-host-mapping host-name fc-glycol-chiller.cherrymountain.test inet 10.21.14.11
set system static-host-mapping host-name fc-glycol-chiller.cherrymountain.test alias fc-glycol-chiller
set system static-host-mapping host-name fc-bas-rtu-taproom.cherrymountain.test inet 10.21.10.50
set system static-host-mapping host-name fc-bas-rtu-taproom.cherrymountain.test alias fc-bas-rtu-taproom
set system static-host-mapping host-name fc-bas-coldroom.cherrymountain.test inet 10.21.10.51
set system static-host-mapping host-name fc-bas-coldroom.cherrymountain.test alias fc-bas-coldroom
set system static-host-mapping host-name fc-bas-vent.cherrymountain.test inet 10.21.10.52
set system static-host-mapping host-name fc-bas-vent.cherrymountain.test alias fc-bas-vent
set system static-host-mapping host-name fc-plc-brewhouse.cherrymountain.test inet 10.21.10.11
set system static-host-mapping host-name fc-plc-brewhouse.cherrymountain.test alias fc-plc-brewhouse
set system static-host-mapping host-name fc-plc-brewhouse-if1.cherrymountain.test inet 10.21.11.1
set system static-host-mapping host-name fc-plc-brewhouse-if1.cherrymountain.test alias fc-plc-brewhouse-if1
set system static-host-mapping host-name fc-plc-cellar.cherrymountain.test inet 10.21.10.12
set system static-host-mapping host-name fc-plc-cellar.cherrymountain.test alias fc-plc-cellar
set system static-host-mapping host-name fc-plc-cellar-if1.cherrymountain.test inet 10.21.12.1
set system static-host-mapping host-name fc-plc-cellar-if1.cherrymountain.test alias fc-plc-cellar-if1
set system static-host-mapping host-name fc-plc-utilities.cherrymountain.test inet 10.21.10.14
set system static-host-mapping host-name fc-plc-utilities.cherrymountain.test alias fc-plc-utilities
set system static-host-mapping host-name fc-plc-utilities-if1.cherrymountain.test inet 10.21.14.1
set system static-host-mapping host-name fc-plc-utilities-if1.cherrymountain.test alias fc-plc-utilities-if1
set system static-host-mapping host-name fc-scada-fuxa.cherrymountain.test inet 10.21.10.40
set system static-host-mapping host-name fc-scada-fuxa.cherrymountain.test alias fc-scada-fuxa
set system static-host-mapping host-name fc-historian.cherrymountain.test inet 10.21.10.41
set system static-host-mapping host-name fc-historian.cherrymountain.test alias fc-historian
set system static-host-mapping host-name fc-hmi-brewhouse.cherrymountain.test inet 10.21.10.30
set system static-host-mapping host-name fc-hmi-brewhouse.cherrymountain.test alias fc-hmi-brewhouse
set system static-host-mapping host-name fc-corp-ws.cherrymountain.test inet 10.11.10.10
set system static-host-mapping host-name fc-corp-ws.cherrymountain.test alias fc-corp-ws
set system static-host-mapping host-name fc-sensor.cherrymountain.test inet 10.21.10.60
set system static-host-mapping host-name fc-sensor.cherrymountain.test alias fc-sensor
commit
save
exit
