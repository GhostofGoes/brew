# plantgen

plantgen reads the plant tag database, `topology/plant/plant.yaml`
([DESIGN.md §12.6](../../../docs/range/control.md)), validates it with
Pydantic, assigns every address, and writes the derived files for each topology
variant under `topology/plant/generated/<variant>/`. It also writes the files of each
site of the fleet under `topology/plant/generated/fleet/<code>/`, and the phenix
topology and workflow of each site ([Sites](#sites)). The outputs are committed, and
`--check` fails when they are stale.

```shell
cd topology/tools/plantgen
python -m plantgen                    # every variant in plant.yaml (ci, ferrofire, full, lite), and every site
python -m plantgen --variant full     # one variant, and no site
python -m plantgen --site fc          # one site, and no variant
python -m plantgen --check            # fail if any committed variant or site is stale
python -m pytest                      # unit and consistency tests
```

`--out DIR` writes one variant or one site somewhere else (it needs `--variant` or
`--site`, and not both). The topology and the workflow of a site go to `DIR` too. A
run deletes every file of the output directory that it does not write, so `DIR` must
be new, empty, or an earlier plantgen output; plantgen refuses any other.

## Variants

| Variant | Hosts | What it contains |
|---|---:|---|
| `ci` | 5 | The cellar fermentation cell (`CEL` units CLK and FV101..FV104), the cellar federate only. Its outputs must stay byte-identical unless a fix needs a change, because the PLC program ZIP, the FUXA project, and the integration test are built from them |
| `ferrofire` | 5 | The `ci` variant by reference (YAML anchors), with `field_device: ferrofire`: rio-cellar runs ferrofire in place of ot-sim. Every output is ci's but for the variant name, the `ferrofire/` files in place of `phenix/ot-sim.yaml`, and the host type of rio-cellar in the `cherrymountain` block |
| `full` | 44 | Every area, federate, and field device; SoH, WireGuard, and SCORCH lists |
| `lite` | 37 | `full` without the SOC (malcolm, wazuh, soc-analyst, soc-purple) and vendor remote access (vendor-ws, dmz-vpn, dmz-jump); no WireGuard |

A variant lists its areas, an optional per-area unit allow-list (`units`), its
federates and hosts, and switches for the `soh`, `wireguard`, and `scorch`
outputs. `slice: true` marks a variant that keeps only a part of the plant, as `ci`
does. `field_device` names the software of its Modbus field hosts: `ot-sim`
(the default) or `ferrofire`.

## Sites

`topology/plant/sites.yaml` describes the four breweries of the fleet
([PLANS.md §4.1](../../../docs/multisite/PLANS.md#41-what-each-site-is)). A site
is the plant of `plant.yaml` with parts left out and with its networks moved.
For each site, the file gives the areas and the hosts that the site does not
have. It also gives where the hosts of each VLAN go, the uplinks, the time
source, and the staff accounts of the site's own jump host (`staff`).
`input_defaults` gives the value of an input of the simulation whose federate the
site does not have, where the `default` of `plant.yaml` is wrong for the site.
`initial_state` gives the fields of a vessel's state at the start that differ from
those of the variant `full`.

The site's `title` starts with its short name, up to the colon. plantgen writes
the short name to `site_name` in the site's `tags.json` and `helics.json`, and the
screens of the site and its 3D view show it. `wording` gives what the site has in place of a thing that the
descriptions of `plant.yaml` name: `ep` has a tasting room and no taproom.

plantgen reads the file on each run (`plantgen/sites.py`) and stops when an
entry does not fit.

| Check | What it refuses |
|---|---|
| Names | An area, a host, a VLAN, or a PLC that `plant.yaml` does not have. A time source or a gateway that the site left out. A site code that is the name of a variant. A short name that two sites have, or with a character that FUXA's title script does not take |
| Wording | A word or a phrase that no description of the site has |
| Addresses | Two hosts with one address after two VLANs merge. The message tells you to give a move a `shift`. Two entries that go to one VLAN with different subnets or gateways |
| Gateways | A gateway that is not a router, or that has no interface on its network. A subnet that is not IPv4 |
| `initial_state` | A vessel that has no state in the variant `full`. A level or a CO2 content for a fermenter, and a value of the fermentation for a bright tank: they would change nothing. A level that is not from 0 to 100. The last two apply to the variants of `plant.yaml` too |
| `input_defaults` | A key that a federate of the site publishes, because the value would have no effect. A key that no federate of the site reads |
| Alarm texts | An alarm of the site whose cause, consequence, or action names a host that the site does not have |
| Staff accounts | An account that the site has two times. Staff accounts at a site without `dmz-jump` or `ews`, or at a site with the `remote` module, where the jump host is the vendor's |
| `topology/wan/wan.yaml` | Uplinks that are not the links of the site's edge there, in the same order and with the same addresses and prefix lengths. A routed network outside the blocks of the site. A different subnet for the LAN that `wan.yaml` puts a host on |

A test makes sure that the file equals the profiles that the
[site-profiles spike](../../../spikes/site-profiles/README.md) ran.

### The files of a site

plantgen writes the files of each site under `topology/plant/generated/fleet/<code>/`.
A site has the files that a variant has ([Outputs](#outputs)). In these
files, `variant` holds the code of the site.

| Site | Hosts | PLCs | Tags | Files | Copies of injected files |
|---|---:|---:|---:|---:|---:|
| `fr` | 39 | 5 | 588 | 29 | 10 |
| `ep` | 34 | 5 | 588 | 29 | 10 |
| `cs` | 25 | 4 | 518 | 25 | 7 |
| `fc` | 18 | 3 | 421 | 22 | 2 |

The copies are under `injects/` in the directory of the site
([The injected files of a site](#the-injected-files-of-a-site)).

Two things differ from the files of a variant:

- A site has no `phenix/helics.yaml`. The fleet has a HELICS broker for each
  site, and the `helics` app of phenix has one root broker for an experiment.
  The `cherrymountain` app starts the broker of a site. For this,
  `phenix/cherrymountain.yaml` of a site has `site`, the code of the site,
  next to `variant`.
- A site has `bacnet-writers.json`. The file lists the hosts that can write a
  BACnet object at the site, each with its address and the reason. A write
  from a different host is not expected, and the detection content gives an
  alert for it.

Who can write BACnet follows the hosts of the site, not its code:

| Site | Writers |
|---|---|
| `fr`, `ep`, `cs` | The FUXA host of the building (`bas-fuxa`) and the engineering workstation |
| `fc` | `fc-scada-fuxa`. The site has no `bas-fuxa`, so its one SCADA host operates the building and has `write: true` on those sources |

The same rule on the `full` variant gives the two addresses in the
hand-written Suricata rules and Zeek script. A test compares them.

`plantgen/fleet.py` builds a plant description of the site from `plant.yaml`
and the entry of the site. The description has one variant, and the name of
that variant is the code of the site. Then the steps of a variant run on the
description: plantgen assigns the addresses, runs the checks, and writes the
files.

| Step | What `fleet.py` does |
|---|---|
| Variant | It starts from the `full` variant. It keeps the hosts and the areas of the site, and the federates of those areas |
| References | It removes each reference to a host that the site does not have. Examples are a FUXA source, a conduit, and a Wazuh agent |
| FUXA sources | A site can leave out a FUXA host and keep the devices of that host. The one SCADA host of the site then takes those devices |
| Inputs | An input with no publisher at the site takes the value of the site's `input_defaults`, or else the `default` of `plant.yaml` |
| Clocks | The clocks follow the `time_server` of the site. The edge firewall and the office PC keep `inet-traffic` as their source, with its address in the fleet. The NTP block also lists the sensor, because the app needs every node |
| Floor | The office and each network with a PLC stay different networks. The gateway of the office network is a firewall. A site description that breaks this rule stops the run |
| Snapshot | The snapshot keeps the key patterns of the federates that the site runs |
| Zones | Each interface goes to the VLAN and the subnet that `moves` and `cells` give. A router gets a leg in each new network that it routes. A network with no host goes away |
| Names | A hostname gets the prefix of the site, and a VLAN alias gets the prefix in capitals. The `10.` blocks of the company and MGMT move by the index of the site |
| Uplinks | The edge gets one network for each uplink, with its address from `sites.yaml`. The alias and the subnet are those of `topology/wan/wan.yaml`, for example `WAN-SC-FC` |

- The steps change fields, not text. A name that is also a kind keeps its
  meaning. Examples are the role `ews`, the device type `pv-inverter`, and the
  HELICS device `bas-vent`.
- Federate names, HELICS keys, and tag names stay the same at every site. Each
  site has its own federation.
- A description (`desc`, the name of a unit, the cause of an alarm) is prose.
  This is the one place where plantgen replaces hostnames in text, and the
  words of the site's `wording`.
- `inet-traffic` is a host of the internet, not of a site. The variant of a
  site names it under `ntp.external`, and the NTP check then accepts it as a
  source.
- A source outside the site carries the address of its server. The ntp app of
  phenix (`src/go/app/ntp.go`) looks a source up by its hostname. When the
  topology has no such node, the app gives the client the default source and
  prints nothing. The office PC then asks a plant host, and the firewall drops the
  request. With an address, the app uses the address as it is.
- The address is `198.18.110.11`, the host of the internet in `topology/wan/wan.yaml`.
  It is not the `203.0.113.10` of `plant.yaml`. In the fleet, that address is
  the uplink of `fc`. At a site alone, no host answers at the new address.
- `fr` is the `full` variant with the names of the site. Only the entries of
  the hosts of the internet are absent. A test compares the two.
- `fc` has no `bas-fuxa`, and it keeps the building controllers. Thus
  `fc-scada-fuxa` reads all of their points and writes them. The source has
  `write: true`. plantgen applies this rule from the hosts of the site, not
  from its code.
- `topology/fuxa/build_project.py` builds the FUXA projects of each site from these
  files ([FUXA README](../../fuxa/README.md#the-projects-of-the-sites)).

A site does not have these parts yet. Later steps of the plan add them:

- The WireGuard block and the SCORCH capture lists. One end of the tunnel is
  `vendor-ws`, which is a host of the internet.
- The entries of the hosts of the internet in the app blocks. Examples are
  the DNP3 client `utility-derms` and each SoH flow that crosses the internet.
- The `mirror` app of a site with a sensor. At `fr`, `sync.py` takes the app from
  `scenario-full.yml`, and `fr-malcolm` gets the traffic of its site.
- The flows between sites. An example is the Wazuh agents of `ep`, which
  report to `fr-wazuh`. Only the flows of a sensor to and from `fr-malcolm` exist:
  netcheck puts their rules into the scenario of each site.
- The values that differ between sites in the simulation. Examples are the
  elevation, the weather file, and the tariff.

### The topology file of a site

plantgen writes `topology/phenix-configs/topology-site-<code>.yml` for each site
(`plantgen/topology.py`). The file has one node for each host of the site. A
site with `sensor: true` has one more node, the network sensor.

| Site | Nodes | Sensor |
|---|---:|---|
| `fr` | 39 | None. The SOC is at this site |
| `ep` | 35 | In the SOC zone, behind both firewalls |
| `cs` | 26 | In the plant network |
| `fc` | 19 | In the plant network |

The source of a node is the node of the same host in `topology-core.yml`,
`topology-soc.yml`, or `topology-remote-access.yml`. The fields that name a
host or an address follow the plant description of the site.

| Field of a node | What it becomes |
|---|---|
| `general.hostname`, `delay.c2` | The name of the host at the site. A node does not wait for a host that the site does not have |
| `general.description`, the `description` of an injection | The same text, with the prefix of the site on each hostname. Three texts are different. The one of the edge firewall names its uplinks, NAT, and the VPN, and at `cs` and `fc` that it is the only firewall. The WireGuard gateway and the script of the routers do not name the DNAT of the vendor and the IPsec of the utility, which no site has yet |
| `network.interfaces` | The interfaces of the plant description. A router names them `eth0`, `eth1`, and so on. The gateway is the address of the router of the VLAN |
| `dns` of an interface | The address of `ot-svc` at the site. At `fc`, which has no `ot-svc`, it is the gateway. The office PC asks the host of the internet, `198.18.110.11` in `topology/wan/wan.yaml`, from which it also takes its time. The edge drops the requests until the rules for the internet exist |
| `network.routes` | The edge firewall and the DMZ hosts get a route to each network behind the OT firewall. The OT firewall gets a default route through the edge. At `fr`, the jump host gets a route to the WireGuard network |
| `labels` | `zone` is the first network of the host, and a router keeps its label. `site` is the code of the site |
| `phenix/startup-autotunnel` | The port of the head node moves by 100 for each step of the index of the site. `fr` keeps 11881, and `ep` gets 12081 |
| `injections` | The injections that the site can have. The files of the vendor's access and of the SOC stay at the head office ([The injected files of a site](#the-injected-files-of-a-site)) |
| `src` of an injection | The copy of the site, when the file holds a name or an address of the plant. For each other file, no change |
| `hardware`, `type`, `commands`, the `dst` of an injection | No change |

- The uplinks of the edge are its first interfaces. They have the VLAN alias,
  the address, and the mask that `topology-wan.yml` gives the same router. A
  test compares the two files.
- The sensor has the image `cm-sensor.qc2`, 4 vCPUs, 16 GB, and host number
  60, as in the site-profiles spike. It injects the first-boot files of
  `topology/phenix-injects/sensor/`, the capture files of `malcolm` that a sensor also
  uses, and its own `cm-sensor.env`. It does not inject the
  Suricata rules and the Zeek script of `malcolm`, because they name Front
  Range hosts by address. The files go into the first partition of the image.
- `fr` gets the interfaces, the labels, and the routes that the three modules
  have today. A test compares them, apart from the WAN side of the edge.
- Across the four files, no hostname and no address occurs twice. Each VLAN
  alias has one subnet.

A topology file is not a finished site. The header of each file says so, and it
names the conduits that the site does not have yet.

- The firewall rulesets are not in the topology file. They are in
  `topology/phenix-configs/scenario-site-<code>.yml`, for the conduits inside the site
  and the conduits between two sites. netcheck computes them, and `sync.py`
  writes the scenario
  ([netcheck README](../../../tools/netcheck/README.md#a-site-of-the-fleet)).
- The topology file gives the edge no default route and no route to a
  different site. The WAN generator writes the WAN side of the edge, and
  netcheck puts it into the same scenario
  ([netcheck README](../../../tools/netcheck/README.md#the-wan-side-of-the-edge)).

### The workflow file of a site

plantgen writes `topology/phenix-site-<code>.yml` for each site, next to `phenix.yml`
(`plantgen/workflow.py`). `phenix workflow apply` takes this file. It names the
topology and the scenario of the site, and it gives an ID to each VLAN alias
of the topology file. The VLAN `MIRROR` is not in the topology file, because the
`mirror` app adds the interface of `malcolm`.

The IDs follow the plan of the fleet
([PLANS.md §3](../../../docs/multisite/PLANS.md#3-what-every-plan-shares)). A site then
keeps its IDs when the four sites become one experiment.

| VLAN | Its ID | Example |
|---|---|---|
| A zone that `phenix.yml` has | The hundred of the site, and the last two digits from `phenix.yml` | `OPS` is 106 there, and `EP-OPS` is 306 |
| A zone that `phenix.yml` does not have | The hundred of the site, and the number of the zone in the table `OWN_ZONES` (20 and up) | `EP-CTRL-BH` is 320, and `FC-PLANT` is 221 |
| An access link to an ISP | 500 and up, in the order of the links in `topology/wan/wan.yaml` | `WAN-SC-FR` is 500 |
| `MIRROR`, the network of the `mirror` app | The ID from `phenix.yml`. Only the site that has `malcolm` gets it | `MIRROR` is 118 at `fr` |

- The hundred of the first site is 100. Thus `fr` keeps the IDs of
  `phenix.yml`.
- The WAN generator pins the access links and one zone of each site too
  (`tools/wangen`). A test compares each such ID with `phenix-wan.yml`.
- Each site has its own bridge, for example `cherrymtn-fc`. phenix lets only
  one stored experiment use a bridge that is not `phenix`.
- plantgen stops when two aliases get one ID, or when an alias is not a zone
  of the site, not an access link, and not `MIRROR` at the site that has `malcolm`.
- The number of a zone in `OWN_ZONES` belongs to the name of the zone. Thus
  no ID changes when a site gets a zone or loses one. A new zone needs a new
  entry in the table.
- The plan of the IDs holds four sites. The index of a site is 0 to 3,
  because the WAN takes the IDs from 500 up.
- plantgen compares the IDs of each site with `phenix-wan.yml`. It stops when
  an ID has two aliases, or when an alias has two IDs.

### The injected files of a site

A node of a site injects the files that the node of the single site injects.
Most of these files are the same at each site. Some hold an address or a
hostname of the plant, and a site needs its own copy of them.

Some files belong to a part that only the head office has. `SCOPES` in
`plantgen/injects.py` holds a decision for each injected file, with its
reason. plantgen stops at an injection that has no decision.

| Files | Which site injects them | Why |
|---|---|---|
| `guacamole/ridgeline.env`, `guacamole/cm_vendor_sql.py`, `ews/70-ews-vendor.sh` | A site with the `remote` module: `fr` | They hold and create the accounts of the technicians of the vendor. The vendor reaches the head office and no other site |
| `wireguard/` | A site with the `remote` module | The tunnel of the vendor ends at the head office |
| `malcolm/`, `wazuh/`, the console of the analyst | A site with the `soc` module: `fr` | The fleet has one SOC |
| `inet-traffic/` | No site | They are the files of a host of the internet |
| All other files | Each site whose node injects them today | They hold no account and no part of the head office |

`ep` has its own jump host. That host runs the same Guacamole and gets no
account of the vendor. It has a named account for each entry of `staff` in
`topology/plant/sites.yaml`: `corp-controls`, the controls engineer of the head office,
and `ep-maint`, the maintenance lead of the site. The header of
`topology-site-ep.yml` names them.

The files of the staff accounts are not in the hand-written modules, so
`SCOPES` has no entry for them. plantgen adds them to the two nodes of a site
that has `staff` (`injects.staff_injections`):

| Node | File | What it does |
|---|---|---|
| `dmz-jump` | `guacamole/cm_staff_sql.py` | `cm-guacamole-start` runs it. Each account gets a Guacamole user with its own TOTP key, and its own copies of the `ews-rdp` and `ews-ssh` connections, with the recording |
| `ews` | `ews/71-ews-staff.sh` | Each account gets a local account in the group `cm-engineers` |
| Both | `fleet/<code>/guacamole/staff.env`, mode 0600 | The roster: the accounts, their passwords, and their TOTP keys |

- The vendor's script and the staff's script use one library,
  `guacamole/cm_guac_accounts.py`, which each jump host gets. Thus a person of
  the staff gets what a technician of the vendor gets.
- The passwords and the keys of the committed roster are placeholders.
  plantgen makes them from the site's code and the account's name, so they do
  not change between runs. The `cherrymountain` app makes new ones for each
  experiment (`staffAccounts` in the app block of the site).
- An account name is a role and not a person. It does not start with
  `ridgeline-`, which is the prefix that the Wazuh rules for the vendor match.

`plantgen/injects.py` also renders the copies. A copy is the hand-written file
with a small number of lines set again from the plant description of the
site. The generator finds each line by its first characters. When the
hand-written file does not have the line exactly one time, the generator
stops and names the line.

| File under `topology/phenix-injects/` | What the copy of a site sets |
|---|---|
| `vrouter/cm-vyos-config.sh` | The names of the routers of the site. The script drops the prefix of the site from the hostname. Then its steps for `fw-edge` and `fw-ot` apply. The copy does not have the step for the IPsec of the utility, and its header does not describe that step |
| `bbmd/ot-svc.env`, `bbmd/bas-bbmd.env` | The address of the BBMD, and the table with the addresses of both BBMDs |
| `ot-svc/dnsmasq-plant.conf` | The address that the name server listens on |
| `ot-svc/plant.hosts` | The whole file: each address of each node of the site, but none on MGMT, which the plant's DNS does not show |
| `ot-svc/60-ot-svc.sh` | The networks of the hosts that take their time from `ot-svc`, and the network of the sensor |
| `sensor/cm-sensor.env` | The name and the address of the sensor. The address of `malcolm` stays: the fleet has one Malcolm, at the head office. Only a site with a sensor has this copy |
| `guacamole/cm-guacamole-start`, `guacamole/nginx.conf` | The name and the address of the jump host in its certificate, and the name that its web server answers to |
| `guacamole/staff.env` | The number of staff accounts, and the lines of each account. Only a site with `staff` has this copy, which is `ep`. The hand-written file lists no account, and no node injects it |
| `malcolm/cherrymountain.rules`, `malcolm/zeek/cherrymountain.zeek` | The addresses that can write BACnet, from `bacnet-writers.json`. Only a site with the SOC injects these files, which is `fr` |

- plantgen writes a copy only when a node of the site injects the file. `fc`
  has one router and no `ot-svc`, so it has two copies: the script of the router and
  the settings of the sensor.
- The copies go to `topology/plant/generated/fleet/<code>/injects/`. `sync.py` copies
  them to `topology/phenix-injects/fleet/<code>/`, and the topology file of the site
  names them there.
- `python -m plantgen --check` fails when a copy is out of date. A script
  keeps its permission to run.
- The syslog target stays `10.40.10.11`, because the fleet has one Wazuh, at
  `fr`.
- The two steps for the IPsec of the utility belong to the WAN side of the
  edge. No scenario of a site gives its edge that IPsec yet, and the step
  fails on a router that has no such IKE group. The steps come back for `fr`
  and `ep` when those sites get the tunnel to the utility.
- At `fr`, the files of `wazuh` and of the vendor's tunnel have no copy, and in
  the two copies for `malcolm` only the BACnet writers are the site's. These files
  still hold the plain names of the single site in messages, comments, and sample
  lines. The rules of `wazuh` match a host with the prefix of its site and without
  it. A test in `tools/netcheck/tests/test_site_set.py` lists these files.
- The topology of a site gives `ews` the program ZIP of `full`
  (`openplc/full/plc-cellar.zip`), which holds the addresses of the Front Range
  remote I/O. At pre-start the `cherrymountain` app replaces it with a ZIP of the
  same program that has the plugin configuration of the PLC of the site.

## Outputs

Paths are relative to `topology/plant/generated/<variant>/`, or to
`topology/plant/generated/fleet/<code>/` for a site. Files marked *ci* exist in
every variant; the others only where the variant has such devices or switches
them on. JSON is indented with two spaces, YAML is block style (prek checks it),
and every file starts with or carries `generator` and `variant`.

| File | Kind | Consumer |
|---|---|---|
| `tags.json` | ci | Expanded tag database, alarm bits included |
| `registers.json`, `registers.csv` | ci | Every Modbus tag in all addressing conventions |
| `alarms.json` | ci | Rationalized alarms (PLC programs, FUXA alarm definitions) |
| `helics.json` | ci | Federation: broker, federates with pub/sub/endpoint lists, ot-sim I/O federates |
| `phenix/ot-sim.yaml` | ci (not with `field_device: ferrofire`) | The scenario's `ot-sim` app block |
| `ferrofire/<host>/config.xml`, `ferrofire/<host>/helics.json` | `field_device: ferrofire` | The bennu config and the HELICS config of one ferrofire field device |
| `phenix/ntp.yaml` | ci | The scenario's `ntp` app block (app mode, every host listed) |
| `phenix/cherrymountain.yaml` | ci | The scenario's `cherrymountain` app block |
| `phenix/helics.yaml` | `helics.app_block: true` (full, lite) | The scenario's `helics` app block (root broker); ci writes its own |
| `phenix/soh.yaml` | `soh: true` | The scenario's `soh` app block |
| `phenix/wireguard.yaml` | `wireguard: true` | The scenario's `wireguard` app block |
| `openplc/<plc>/modbus_master.json` | ci | OpenPLC v4 `modbus_master` plugin config |
| `openplc/<plc>/modbus_slave.json` | Modbus northbound PLCs | OpenPLC v4 `modbus_slave` plugin config |
| `openplc/<plc>/located_vars.st` | ci | Located-variable declarations for the PLC program |
| `fuxa/<host>-tags.json` | ci | FUXA devices and tags, one file per FUXA host (scada-fuxa, bas-fuxa) |
| `bacnet/<host>.json` | BACnet controllers | Object table of one ot-sim BACnet module |
| `dnp3/<fep>.json` | FEPs | DNP3 point map the FEP outstation serves: every input, and the outputs that are the FEP's to write |
| `scorch/pcap.yaml` | `scorch: true` | SCORCH `pcap` component VM lists per run |

The `phenix/*.yaml` files are complete app entries (`name`, `metadata`,
`hosts`) that `sync.py` embeds verbatim into
`topology/phenix-configs/scenario-<variant>.yml` (`soh` with the hand-written
checks added, below).

### Addressing conventions

See [DESIGN.md §12.5](../../../docs/range/control.md#addressing-conventions)
and the docstring of `plantgen/allocate.py`. In short:

- **ot-sim** has a number for each register, per space (coil 1, discrete 10001,
  input 30001, holding 40001), in host device order, then the point order of
  `plant.yaml`. The phenix `ot-sim` app counts in the order in which phenix hands it
  the points, which is alphabetical, so the `cherrymountain` app puts these numbers
  into its config. Analog points are `uint16`, or `int16` for points marked `signed`.
- **OpenPLC `modbus_master`** reads the RIO into `%IX100.0`, `%QX100.0`,
  `%IW100`, and `%QW100`, using the ot-sim literal numbers as PDU offsets. A
  holding register or a coil another host writes (`written_by`, for example the
  utility limit and the enable `rtu-der` sets on the PV inverter) is read with
  FC3 into the next `%IW` word, or with FC1 into the next `%IX` bit, so the PLC
  never overwrites it.
- **OpenPLC `modbus_slave`** (v4.3.2): holding registers are `%QW`, then
  `%MW` at `qw_count`, then `%MD` and `%ML`. The `buffer_mapping` counts are
  tight, so the runtime clamps nothing.
- **FUXA Modbus** uses `memaddress` plus a 1-based `address`.
- **BACnet** objects are numbered from 1 per object type on each controller,
  in device order then point order. FUXA addresses them as
  `<object type number>-<instance>` with `memaddress` set to the remote device
  instance.

### `helics.json`

```text
{generator, variant, site_name?,              # site_name: a site of the fleet
 broker: {host, interface, address, core_type},
 end_time_s,
 clock?: {start, speedup},                    # full and lite; start has a UTC offset
 ground_truth?: {endpoint, index_base},       # when the variant has ground truth
 federates: {<name>: {
   host, period_s, endpoint,                  # endpoint is "<name>/updates"
   accepted_updates: ["<device>.<point>", ...],
   update_ranges: {"<device>.<point>": [low, high]},   # written tags with units
   publications: [{key, type, units, tag?, unit?, device?, device_type?, zone?, point?, output?}],
   subscriptions: [{key, type, units}],
   input_defaults: {<key>: value},            # inputs whose publisher is not in the variant or at the site
   ambient_psia,
   loads?: [{name, bus, rated_kw, key, desc}],   # power only
   sim: {...}}},                              # cellar: compression, noise, seed, initial_state;
                                              # others: the variant's federate_sim entry;
                                              # brewhouse: also `beerjson`, the content of
                                              # topology/recipes/<recipe>.json
 io_federates: {<field host>: {federate_name, subscriptions, endpoint, sends: [{tag, endpoint}]}},
 federate_count}
```

Keys follow the phenix ot-sim app: `<federate>/<device>.<point>` for device
points, `<federate>/<output>` for other outputs. Loads
(`plant.yaml` `loads`) add `<federate>/load.<name>.kw` publications, matching
power subscriptions, and `power/bus.<bus>.energized` publications that each
load's federate subscribes to. `update_ranges` holds the `range` of each written
tag that has units: the federate holds a write to it, because a register takes
values that the equipment does not. A written tag without units is a code or a
counter, and has no entry. `unit_outputs` add `<federate>/<unit>.<key>`
publications (unit id in lower case, `cellar/fv101.level_pct`), and `snapshot`
adds subscriptions to the snapshot federate (below). `federate_count` counts the sim federates plus
one I/O federate per HELICS-backed field host; the `cherrymountain` app uses it
for the `helics` app's broker.

### `phenix/ot-sim.yaml`

The app's own schema, plus three things:

- **Federate endpoints.** The app's default writes endpoint is
  `<metadata.helics.federate>/updates`. A device of another federate sets
  `endpoint: updates`, which the app resolves to `<its federate>/updates`.
- **FEP and DNP3 master.** `rtu-der` is `type: fep` with `upstream`
  (relay-main, pv-inverter, bess-pcs), `downstream: dnp3`, and
  `dnp3.interface`. `utility-derms` is `type: fd-client` with
  `connected_rtus: [rtu-der]`.
- **BACnet controllers.** The phenix `ot-sim` app does not know BACnet, and
  ot-sim has no BACnet module upstream
  ([DESIGN.md §16](../../../docs/development/software.md)). The
  module is in this repository (`topology/phenix-injects/otsim/`), and plantgen emits
  this shape for it and for the app extension proposed upstream:

  ```yaml
  # host metadata
  - hostname: bas-vent
    metadata:
      type: fd-server
      bacnet:
        interface: IF0:47808      # NIC and port; the module binds the NIC
                                  # address with its prefix (see bacnet/<host>.json)
        instance: 3003            # BACnet device instance
        name: BAS-VENT-1          # device object name
        devices:
        - name: building/bas-vent # <federate>/<device>, as for modbus
          type: vent
          endpoint: updates
  # infrastructure point attributes
  infrastructures:
    brewery:
      vent:
        co2_1_ppm:
          type: analog-read
          bacnet:
            object-type: analog-input    # analog-input|-output|-value,
                                         # binary-input|-output|-value,
                                         # multi-state-value
            units: partsPerMillion       # BACnet engineering-units name
        occ_mode:
          type: analog-read-write
          bacnet:
            object-type: multi-state-value
            states: [occupied, unoccupied, standby]
            commandable: true            # a value that takes writes
        purge_fan_1:
          type: binary-read-write
          bacnet:
            object-type: binary-output
            commandable: true            # priority array (every output)
  ```

  Rules for the module: object instances are numbered from 1 per object type
  in device order, then point order; each object maps to the message-bus tag
  `<device>.<point>`, and writes go to the device's HELICS endpoint, exactly as
  for Modbus. `commandable` is set on every read-write point: an output, or a
  value object that takes writes (a setpoint, a mode). The phenix `ot-sim` app
  does not know `bacnet`, so it renders these hosts without an I/O module; the
  `cherrymountain` app adds the I/O module and the BACnet module
  (`topology/phenix-injects/otsim/`) to their config from `helics.json` and
  `bacnet/<host>.json`.

### `bacnet/<host>.json`

The resolved object table of one controller, which is what the module config
(the [DESIGN.md §16](../../../docs/development/software.md) XML sketch)
carries:

```text
{generator, variant, host,
 endpoint: {interface, address, prefix, port},
 device: {instance, name},
 objects: [{object_type, instance, name, description, tag, helics_key,
            commandable, units?, states?, range?}]}
```

`name` is the plant tag (`FAC.VENT.AT01.PV`), `tag` is the ot-sim message-bus
tag (`bas-vent.co2_1_ppm`), and `helics_key` the federate key.

### `dnp3/<fep>.json`

```text
{generator, variant, host, endpoint: {interface, address, port},
 outstation_address: 1024, master_address: 1,
 points: [{kind: ai|ao|bi|bo, index, tag, plant_tag, upstream, scaling}]}
```

The points are counted by upstream device, then in device and point order, from 0 per
kind. An output that the FEP does not write
(`written_by`) keeps its number and is not in the list, so the numbers have gaps:
it is a command of a PLC, and no DNP3 master may operate it
([DESIGN.md §7.5](../../../docs/range/power.md)). The phenix app gives
the FEP every point; the `cherrymountain` app takes the unlisted ones out of the
config of the FEP and of its master, and gives the others these numbers. ot-sim scales analog points by
`10^-scaling` on the Modbus side, so DNP3 analogs carry engineering values.

### `fuxa/<host>-tags.json`

```text
{generator, variant, notes, devices: [
  {name, type: ModbusTCP, property: {address, port, slaveid}, polling,
   tags: [{id, name, label, type, memaddress, address, access, divisor?, units?, range?}]},
  {name, type: OPCUA, property: {address: "opc.tcp://<ip>:4840/openplc/opcua"}, polling,
   tags: [{id, name, label, type, address: null, variable, plc_iec, access, divisor?, ...}]},
  {name, type: SiemensS7, property: {address, port: 102, rack: 0, slot: 1}, polling,
   tags: [... same as OPCUA ...]},
  {name: "<host>-bacnet", type: BACnet, property: {address: <own IP>, broadcastAddress}, polling,
   tags: [{id, name, label, type: Real|Bool, memaddress: <device instance>,
           address: "<type>-<instance>", access, object_type, remote_device, units?, range?}]}]}
```

- Tag IDs are `t_<uuid5(tag name)>`, stable across regenerations.
- Modbus analogs are raw registers: engineering value = raw / `divisor`.
  `Int16` marks signed registers.
- OPC UA and S7 tags leave `address` null. `topology/fuxa/build_project.py` fills it in:
  the OPC UA node id is `ns=2;s=<tag name>` (the node id the `cherrymountain`
  app gives the variable in the `opcua` plugin's config,
  [DESIGN.md §12.1](../../../docs/range/control.md)), and
  the S7 address comes from `plc_iec`. FUXA applies `divisor` to Modbus tags
  only, so the builder gives OPC UA and S7 tags the same factor as a linear
  `scale`.
- `access` is `read-write` for a PLC-memory setpoint or command (not for a RIO
  output, which the program drives every scan). A BACnet tag is `read-write`
  only on the BAS front end (`app.role: bas`), and only for an analog or
  binary object, the types FUXA's driver can write; scada-fuxa never writes
  BACnet. The builder gives every `read-write` tag an input box.
- A FUXA host polls the devices in its `fuxa` list in plant.yaml (default: all
  PLCs), filtered by tag patterns. scada-fuxa reads only bas-vent's CO₂
  objects.
- BACnet tags carry engineering values (BACnet REAL), so they have no divisor.

### `alarms.json`

One entry per alarm: `name` (the alarm bit tag `<AREA>.<UNIT>.<INSTR>.ALM_<KIND>`),
`source`, `kind` (`deviation`, `high`, `low`, `highhigh`, `lowlow`, `state`),
`limit`, `units`, `setpoint`, `delay_s`, `deadband`, `off_delay_s`, `priority`, `fuxa_severity`, `cause`,
`consequence`, `action`, `response_time_s`, `plc`, `plc_iec`, `fuxa_tag_id`,
`text` (plant.yaml `text`, default the tag's description and the kind), and when set
`suppress` (a bit that suppresses the alarm while it is 0,
for ISA-18.2 state-based suppression), `approach`, and `fill` (below). `setpoint` is the
tag that a `deviation` alarm
compares with. A PLC's `high` alarm can have one too: its limit is then the setpoint plus
`limit`, and moves with it (`setpoint` is null for a fixed limit). `deadband` is the hysteresis in
engineering units (plant.yaml `deadband`, default 1 % of the tag's range span
and at most a quarter of a deviation limit; 0 for `state`), and `off_delay_s`
holds the alarm after its condition clears (plant.yaml `off_delay`, default 0).
`plc/common/plcbuild.py` generates the PLC alarm logic from these fields. A `state` alarm is active while the
source equals `limit`. Alarms on BACnet points have no PLC bit: `plc` and
`plc_iec` are null, `evaluator` is `fuxa`, `owner` is the controller, and
`fuxa_tag_id` is the source tag's ID.

### `ferrofire/<host>/config.xml` and `helics.json`

ferrofire has no phenix app, so plantgen writes the two files of each device
as the device reads them (`plantgen/ferrofire.py`,
[The ferrofire variant](../../../docs/range/ferrofire.md)).
`sync.py` copies them to `topology/phenix-injects/ferrofire/<host>/`, and the
topology injects them into `/etc/ferrofire/`.

`config.xml` is a bennu field-device config:

- One `<external-tag>` per point, named `<device>.<point>` as the federate
  names it. Read-only points are inputs (`I0`, `I1`, ...) and writable points
  are outputs (`O0`, `O1`, ...).
- A `<modbus-server>` on the host's Modbus address, with one element per
  register at the address that the ot-sim app gives the same point. An analog
  register has `min-value` 0 and `max-value` `65535 / 10^scaling`, which makes
  the register `value * 10^scaling`, the bytes that ot-sim serves for a value
  inside that range. `<event-logging>` is `/dev/null`: the log has a line for
  each request, and no size limit.
- A `<helics>` element: `<config>` names `helics.json`, `<pace>` is
  `realtime`, `<subscribe>` maps each point to the key its federate publishes
  (`<federate>/<device>.<point>`), and one `<command>` per federate carries
  the writable points to that federate's endpoint, with
  `<format>json</format>`.

`helics.json` is the HELICS side: the federate is named after the host, the
core is ZeroMQ at the broker's address, the period is the shortest period of
the federates the host reads, and the federate runs at the wall clock with the
lag and lead that `cherrymountain_sim` uses. It lists one subscription per
point (`double` or `boolean`) and one endpoint per commanded federate, with
that federate's updates endpoint as its destination.

### `phenix/cherrymountain.yaml`

The `cherrymountain` app entry: `runPeriodically: 5m` makes phenix run the
app's `running` stage every five minutes, which keeps the provisioning states
and plant KPIs in `status.apps.cherrymountain` current (`APP_RUN_PERIOD` in
`plantgen/apps.py`; `phenix ui` schedules it for an experiment it starts,
which `phenix workflow apply` is). `metadata` is `{variant: <name>, ...}` plus
the variant's `app` block in plant.yaml (ci: `verify.timeout`; full:
`wazuh.manager` and `wazuh.agents`), and `hosts` lists every host the app provisions or checks
with its `metadata.type`, grouped in the order sim-ctl, sim-federate, rio,
ferrofire, openplc, fuxa, historian, hmi, guacamole, wazuh-manager, bbmd, ews. A host's
metadata is `hosts.<name>.app` in plant.yaml when set (bas-fuxa, the HMIs,
dmz-jump, wazuh, the BBMD hosts), else derived from its role: `sim` →
`sim-federate` (the HELICS broker host is `sim-ctl`), `rio`/`field`/`bas`/
`fep`/`dnp3-master` → `rio` (`rio`/`field` → `ferrofire` where the variant's
`field_device` is `ferrofire`), `plc` → `openplc`, `scada` → `fuxa`, `historian`
→ `historian`, `ews` → `ews`. The shapes are the app's metadata models
(`apps/cherrymountain_apps/cherrymountain/metadata.py`); the tests compare the
ci and full blocks with the app's `app-ci.yml` and `app-full.yml` fixtures, and
the lite block with the full one less `wazuh` and `dmz-jump`.

### `phenix/soh.yaml`

`startupDelay`, `c2Timeout`, `testReachability: "off"`, `skipHosts` (routers
and firewalls), `testCustomReachability`, `hostProcesses`, `hostListeners`, and
`dockerContainers`. Reachability entries are derived from the plant (each PLC
to its field devices, each FUXA to what it polls on its northbound port or with a
BACnet ReadProperty UDP probe, the FEP to its upstream devices, the DNP3 master
to the FEP) plus the conduits listed under `soh.conduits`. Flows with a host
outside the variant are dropped. Processes, listeners, and containers come
from per-role profiles and per-host additions in plant.yaml. A time server also
has its NTP daemon in `hostProcesses`. The time servers are the hosts with
`server` in the `ntp` hosts of the variant, so the check follows the
`time_server` of a site. `sync.py` adds the
checks that are written by hand (blocked paths, services, more conduits) from
`topology/plant/soh/<variant>.yaml`, and fails when that file repeats an entry of
this one.

For a site of the fleet, `sync.py` takes the hand-written checks of `full.yaml` for
the hosts that the site has. It gives them the names and the addresses of the site.

- It leaves out the network tests of `full.yaml`, because netcheck computes those of
  the site.
- It leaves out a check when the site does not have what the check needs (`SOH_NEEDS`
  in `sync.py`). Examples are the agent of Wazuh at `ep`, `cs`, and `fc`, and the
  tunnel of the vendor at `fr`. The header of the scenario lists these checks.
- The checks that only a site needs are in `topology/plant/soh/site.yaml`: the idle
  sensor, and the staff accounts on the `ews` of `ep`.

### `phenix/wireguard.yaml`

The phenix `wireguard` app's host metadata for dmz-vpn and vendor-ws
(`boot: true`, `interface`, `peers`). The keys are derived from
`wireguard.seed` in plant.yaml (`plantgen/wgkeys.py`, RFC 7748 X25519), so
`--check` can regenerate them. They are **public, range-only throwaway keys**:
anyone can recompute them, and they must not be used outside the range.
vendor-ws routes only dmz-jump (10.10.20.11/32) into the tunnel.

### `scorch/pcap.yaml`

```yaml
runs:
  <run name>:
    type: pcap
    metadata:
      vms:
      - hostname: plc-power
        interface: IF1
```

Each run's list is the SCORCH `pcap` component metadata
([DESIGN.md §15.6](../../../docs/range/phenix.md#scorch-pipelines)), filtered to the
variant's hosts.

## plant.yaml schema notes

The file's header comments describe tags, types, and scaling. Beyond the ci
slice it has:

- `networks`: VLAN subnets and gateways. The NTP check uses them: a client can
  use a source on another VLAN only when both networks are routed.
- `loads`: electrical loads and buses for the power federate.
- Units may override the area's field host (`rio`) and federate, for the
  chiller's OEM controller, each power device, and each BAS controller.
- A PLC-memory tag may name `peer: <tag>`, a bit another PLC computes (a
  `binary-read` coil in its `modbus_slave`). plantgen places it at `%IX120.0`
  up and adds that PLC as a device of the reading PLC's `modbus_master.json`
  (FC1 over CTRL, `error_handling: set-to-zero`, so a lost peer reads 0); the
  tag's `source` in `tags.json` is `peer`. plc-utilities reads plc-cellar's
  transfer and CIP-permit bits this way (DESIGN.md 6.6 #4).
- Device-type points may be `signed` (int16), `written_by` another host (read
  with FC3 or FC1), or `bacnet` objects. A device type is all BACnet or all
  Modbus.
- Host roles: `sim`, `rio`, `field` (other Modbus field devices), `bas`, `fep`,
  `dnp3-master`, `plc` (with `northbound` `modbus`, `opcua`, or `s7comm`),
  `scada` (FUXA, with a `fuxa` source list), and infrastructure roles used for
  NTP and SoH.
- A `fuxa` source may say `write: true`: that FUXA host may then write the BACnet
  objects of the device. The BAS front end (`app.role: bas`) writes all of its devices
  without this key.
- Alarms may name `suppress`, a bit in the same unit (`XS01.ACTIVE`), area
  (`LINE.XS01.RUN`), or by full name.
- A `deviation` alarm of a PLC may have an `approach`, in units of its tag: the `delay`
  starts over each time the value has come this much nearer to its setpoint, so the alarm
  waits for a tank that cools at `approach` per `delay` or faster, and for no other. With
  `fill`, a level tag in % of the same unit, the delay also starts over while the level
  goes up (DESIGN.md 6.5).
- The `range` of a setpoint that an operator writes is what its PLC holds it to. FUXA's
  input boxes take their limits from it, and `sim/tests/test_plc_setpoints.py` compares it
  with the compiled PLC programs.
- A federate input or output may say `in_slice: false`: a variant with `slice: true`
  (`ci`) does not get such a key, and every other variant and every site does.
- `unit_outputs` on a federate publish one value per unit whose `model` is
  listed, for truth no tag carries (a fermenter's fill, its relief-valve vent;
  DESIGN.md 9.5). They follow the variant's unit list.
- `snapshot` (`federate`, `keys`): the federate subscribes to every other
  federate's publication whose key matches a `keys` pattern (`fnmatch`). The
  weather federate serves those values as `GET /api/v1/state` for the white
  cell's 3D view, and the KPI keys feed `GET /api/v1/kpis` (DESIGN.md 15.10).
  plantgen fails on a `unit_outputs` model no unit uses, on a federate that
  would publish one key twice (a truth output shadowing a device point), and on
  a snapshot pattern that matches no publication.
- The ntp block may give defaults per host role (`roles`), and it may name time
  servers that are not hosts of the variant (`external`), which a client can then use
  as its source.

## Checks

`plantgen` runs these on every generation, and the tests run them on every
variant ([DESIGN.md §17](../../../docs/development/testing.md)):

- Every name that plant.yaml refers to exists in it (hosts, VLANs, areas, units,
  federates, variants, and roles), and every FUXA tag pattern matches a tag. The
  whole file counts, because a variant leaves out what it does not have.
- Unique tag names; every tag has an owner (a PLC, or the BACnet controller);
  every field point is bound to exactly one tag.
- Analog ranges fit `uint16` (or `int16` for signed points) after scaling.
- Every alarm is rationalized (priority, cause, consequence, action, response
  time), has a limit inside its range, at most one alarm per kind per tag,
  and an existing suppression bit of the same owner. An `approach` is a step inside
  the limit, and its `fill` a level of the same owner. It can clear: the limit
  less the deadband is inside the range. The limits of one tag are in order
  (lowlow, low, high, highhigh), a setpoint has the scaling and unit of its PV,
  and every `alarm_rationale` entry is used.
- No register gaps in any block; ot-sim, modbus_master, modbus_slave, and
  FUXA addresses agree, each re-derived from the rendered files; BACnet
  instances agree between the app block, the FUXA tags, and the object table. An alarm
  that FUXA evaluates has a FUXA host that reads its tag.
- In a ferrofire variant, in place of the ot-sim comparison: every host is one
  that a ferrofire device can serve as ot-sim does (no BACnet, DNP3, or telnet
  host, and no signed register), and each device's `config.xml` and
  `helics.json`, read back, serve every register at its address with an exact
  power-of-ten slope, take every point from a key that its federate publishes,
  and send every writable point as JSON to the endpoint of a federate that
  accepts it.
- Interface addresses are inside their VLAN, and unique; NTP sources are
  servers the client can reach, and a client of an `external` server needs a routed
  network; HELICS lists are closed (every subscription
  has a publisher, every field write is accepted by its federate).
