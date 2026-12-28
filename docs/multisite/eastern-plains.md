---
description: The Eastern Plains site of the fleet - two firewalls, a control network for each PLC, and a jump host for the company's own staff. Its network and weak spots.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
  - component:vyos
  - component:guacamole
  - component:malcolm
  - zone:ctrl
  - zone:ops
  - zone:dmz
  - zone:derlink
  - protocol:modbus
  - protocol:rdp
---

# Eastern Plains (ep)

Eastern Plains is a production brewery with no taproom. The company built it new, to the standard
of [Front Range](front-range.md) and one step past it: each PLC has a control network to itself.

**One PLC can't reach another here without a rule on the firewall, and there's one such rule.** So
it's the site for an exercise about what a cut-up network costs an attacker, and about what it
hides from a defender: a packet that a firewall drops never reaches a network sensor.

Two things to know before you plan an exercise here:

- The red team has to start in the DMZ or in the plant, for example on `ep-dmz-jump`, which may
  open a remote desktop on `ep-ews`. No rule today leads there from an ISP or from the office.
- The blue team has `ep-sensor` and nothing else. It's idle in a site alone, and the mirror that
  would feed it is planned ([Who's watching](#whos-watching)).

Like the other three, it hasn't started on VMs ([What hasn't run](sites.md#what-hasnt-run)).

| | At `ep` |
|---|---|
| ISPs | Tumbleweed Fiber first, then ShadeCast Cable. No BGP with either |
| Public addresses | One from each ISP: `198.18.101.10` and `203.0.113.18` |
| Tunnels | Two, `ep-a` over Tumbleweed and `ep-b` over ShadeCast. AS 65030 inside them |
| Firewalls | `ep-fw-edge` and `ep-fw-ot`, with the DMZ between them |
| The plant | 5 PLCs, 588 tags, 106 alarms |
| Who watches it | `ep-sensor`, for the SOC at `fr`. It's idle until the two are in one experiment |

## The network

A box is a network, and the number before each host is the last octet of its address. The names
leave out the prefix `ep-`. A six-sided box is a firewall, and a rounded one is a link to an
ISP. A host that's in two boxes has a foot in both networks: that's the PLCs and `ep-rtu-der`. A
box with double sides isn't routed.

--8<-- "network-site-ep.md"

The picture is drawn from the topology file when these pages are built. It leaves out `EP-MGMT`,
the network of the simulation, which is
[out of bounds in an exercise](architecture.md#the-simulation-behind-it).

- Each PLC is alone with the firewall in its control network, and its own field network is the
  only thing behind it.
- `EP-FIELD-PWR` has two ways in: `ep-plc-power`, and `ep-rtu-der` from `EP-DERLINK`.
- Everything meets at `ep-fw-ot`. It has a leg in eleven networks, and `fr-fw-ot` has one in
  seven.
- `ep-sensor` is behind both firewalls, alone in its zone. At `cs` and `fc`, the sensor is on the
  same network as the PLCs.

## What's different here

The plant is the same as at `fr`: the same areas, PLC programs, tags, and alarms. What differs is
around it.

- **The control network is in five parts**, `10.22.41.0/24` to `10.22.44.0/24` and
  `10.22.46.0/24`. `ep-plc-utilities` reads the cellar's interlocks through `ep-fw-ot`, and a rule
  allows exactly that. At the other sites, the same read never leaves the PLCs' network.
- It has no SOC and no way in for the vendor. It has a sensor, and a jump host for the company's
  own staff.
- The rooftop unit that cools the taproom at `fr` cools the offices and a tasting room here. Its
  controller is still named `ep-bas-rtu-taproom`.

### The staff accounts

`ep-dmz-jump` runs the same Guacamole as [the vendor's jump host](../range/vendor-access.md) at
`fr`, with the company's accounts and none of the vendor's. There are two, each a role and not a
person:

| Account | Who |
|---|---|
| `corp-controls` | The controls engineer of the head office |
| `ep-maint` | The maintenance lead of the site |

Each one gets what a vendor's technician gets at `fr`: a Guacamole user with a TOTP key, private
copies of the RDP and SSH connections to `ep-ews` with the sessions recorded, and a local account
on that workstation. The local accounts are in the group `cm-engineers`, which may read the PLCs'
engineering credential.

- The app makes new passwords and keys for each experiment and keeps them in
  `cherrymountain/staff.json` in the experiment directory. The committed ones are placeholders.
- The Wazuh rules for the vendor match the prefix `ridgeline-`, so a staff login doesn't set them
  off. No staff account may start with it.
- **Nobody can reach this host over the network yet.** The jump host may open RDP and SSH to
  `ep-ews`, and no rule lets anyone reach the jump host itself. That comes with the engineering
  conduit from the head office, which is planned.

To add an account, add it to `staff` in `sites.yaml` and generate the files again
([part C of Run the parts of the fleet](run.md#c-the-four-sites-as-phenix-topology-files)).

## Weak spots

netcheck finds nothing open here that the Front Range blocks. It counts 17 pairs of hosts that
share a zone network with no firewall in between, the fewest of the four sites: 10 in the
building's network, 6 in `EP-OPS`, and the two HMIs. The field networks aren't in that count, and
have no firewall either. This is what's left:

- **`ep-ews` reaches every PLC.** It may open the programming API, Modbus, OPC UA, and S7 on all
  five, the building's SCADA, and the building's controllers. So what separates the PLCs ends at
  this machine.

    *What limits it:* the one way to sign in to it from another zone is from `ep-dmz-jump`, with a
    named account and a one-time code.

- **`EP-OPS` is one network.** The SCADA host, the historian, and `ep-ot-svc` are neighbors of
  `ep-ews`. Every zone behind `ep-fw-ot`, and the DMZ, may ask `ep-ot-svc` for time and names.

    *What limits it:* from another zone, a rule opens one port of one host. That's FUXA and Grafana
    for the HMIs, the historian for the building's SCADA, BACnet for the building's controllers,
    RDP and SSH on `ep-ews` for the jump host, and the services of `ep-ot-svc`.

- **One PLC may reach another.** `ep-plc-utilities` reads `ep-plc-cellar` on 502/tcp, and a Modbus
  write takes the same port. The entry permits of the cellar's vessels are among
  [what a write can change](../range/confined-space.md).

    *What limits it:* it's one pair, in one direction. Outside its field network, each of the other
    four reaches only `ep-ot-svc`.

- **Everything goes through `ep-fw-ot`.** While the router is down, `ep-plc-utilities` reads 0 for the
  cellar's permits.

    *What limits it:* a permit that reads 0 stops a CIP wash in the cellar, which is the safe side.

- **The rules don't cover `ep-fw-ot` itself.** They filter what it forwards,
  [not what's addressed to it](../range/network.md#the-conduit-matrix). So a host in any of its
  zones reaches the router's own address, and the range leaves VyOS
  [its default login](../reference/passwords.md#console-logins).

    *What limits it:* no file of the site turns on SSH, so the router's login is for the console.

- **The building's network is flat.** BACnet asks nobody who's writing, so each of the five hosts can
  write to the three controllers.

    *What limits it:* from another zone, only `ep-scada-fuxa`, `ep-ews`, `ep-ot-svc`, and the HMIs
    have a rule into it. The relays of the gas detection
    [are hardwired](../range/co2-life-safety.md#the-idea-relays-not-networks), and no write
    reaches them.

- **`EP-FIELD-PWR` has a second way in.** `ep-rtu-der` reaches the main relay, the inverter, and the
  battery without going through `ep-plc-power`.

    *What limits it:* no rule lets anyone into `EP-DERLINK` today, because no utility is connected.
    When one is, [the DNP3 map](../range/power.md#the-utility-der-link) leaves out the trips of
    the breakers.

The PLC programs are the single brewery's, so [what they don't
check](../range/plc-security.md#whats-still-open) is the same here.

## Who's watching

`ep-sensor` is all that watches this site, and [it's idle in a site alone](sites.md#the-sensor).
There's no Wazuh agent. At `fr`, the agents tell the SOC of a sign-in on the engineering
workstation, a program upload from it, or a deleted recording on the jump host. Here no log does.

The mirror that would feed the sensor is planned. With one like the mirror at `fr`:

- The sensor gets each packet once, at the host that receives it. A SCADA poll goes out in one VLAN
  and its answer comes back in another. The Suricata settings of the sensor
  [allow for that](../range/monitoring.md#what-the-range-changes-in-malcolm).
- **It doesn't see a blocked attempt.** At the other sites, the PLCs share a network, so one that
  tries another would put a packet on the mirror. Here `ep-fw-ot` drops it before a host receives
  it. The firewall logs the drop and sends it to `fr-wazuh`, and no rule lets that log through
  yet.
- It has Malcolm's stock detections only. The range's own rules would alert on a write from the
  wrong host, and they name the hosts at `fr`.

Whoever takes the sensor reaches little of this site. It may send to `fr-malcolm` and use the
services of `ep-ot-svc`, and only `fr-malcolm` may open a connection to it. What its password is
worth at the other end is [a weak spot of the hub](front-range.md#from-being-the-hub).
[How the SOC sees four plants](architecture.md#how-the-soc-sees-four-plants) has the whole path.

## What's missing

- **A way to the jump host**, which is planned with the engineering conduit from the head office.
- The utility. The site is to have the same utility as `fr`, over a tunnel of its own. Until then,
  `ep-rtu-der` waits for a DNP3 master that isn't there.
- The mirror, and a way for the site's logs to reach `fr-wazuh`. Both are planned.

[What a site alone doesn't do](sites.md#what-a-site-alone-doesnt-do) and
[What hasn't run](sites.md#what-hasnt-run) are true for all four sites.

## The nodes

| | At `ep` |
|---|---|
| Workflow | `topology/phenix-site-ep.yml` |
| Size | 35 VMs, 47 vCPUs, 82 GB |
| VLAN IDs | 304 to 324, and 504 and 505 for the links to the ISPs |
| The simulation's network | `EP-MGMT`, `172.18.0.0/16` |

Each link goes to the page of the same node in the single brewery. The image and the size that it
has there for `full` are right for this site, and the addresses aren't. `ep-sensor` has no page,
because the single brewery has no sensor: [The sensor](sites.md#the-sensor) has its image and its
size.

--8<-- "node-index-site-ep.md"

## The networks

--8<-- "networks-site-ep.md"
