---
description: The fleet variant - four breweries and a head office joined by a site-to-site VPN over a mock internet of five BGP networks - and the parts you can run today.
tags:
  - role:range-builder
  - role:developer
  - component:vyos
  - zone:wan
  - protocol:bgp
  - protocol:ipsec
---

# The multi-site fleet

One brewery is a plant. Four breweries and a head office are a company, with a WAN, a shared
SOC, and the kind of site-to-site trust that makes a compromise at the smallest site
everybody's problem. That's the `fleet` variant.

**It's a plan with tested parts, not a range you can start.** There's no `phenix-fleet.yml`.
[PR 11](https://github.com/GhostofGoes/brew/pull/11) adds the design and the parts that are
built and tested offline or in CI.

## The design

- **Four sites:** generated from the single-site plant model and a short description per site
  (`topology/plant/sites.yaml`). The generated topologies have 39, 35, 26, and 19 nodes, with
  their sensors.
- **A head office** on two ISPs.
- **A mock internet:** a transit carrier and four ISPs, five BGP networks in all.
- **A site-to-site VPN:** route-based IPsec tunnels from each site's edge to the head office,
  with BGP and BFD inside.
- **A Malcolm sensor per site** (`cm-sensor`).

The full design, with its spike results and decisions, is `docs/multisite/PLANS.md` on the
branch. `docs/multisite/REGIONS.md` describes the four places.

## What you can run today

| Part | What it runs | You need | Time |
|---|---|---|---|
| A | The whole WAN as network namespaces: ten routers and a host at each site | One Linux host and root. No phenix, no VMs | 10 min |
| B | The WAN's core on four VyOS routers, under phenix and minimega | GitHub Actions | 20 to 45 min |
| C | The four sites as generated phenix files, checked offline | Python | 2 min |
| D | The whole WAN as a phenix variant (`wan`): ten VyOS routers and five hosts. **Nobody has run this one** | A phenix host with the draft `vrouter` change, and two images | Not measured |

The user guide on the branch has the steps for each, under "The multi-site variant (`fleet`)".

## What's missing

- **No file puts the sites and the WAN in one experiment.**
- The `cherrymountain` app hasn't run for a site on VMs. Its tests run every stage on the four
  sites.
- The sensor hasn't booted with its first-boot files. A site alone has no Malcolm, so its
  sensor would sit idle anyway.
- The WAN needs a change to phenix's `vrouter` app (a `bgp` block and a `config` list) that's
  still a draft: [sceptre-phenix PR 27](https://github.com/GhostofGoes/sceptre-phenix/pull/27).

## What it changes outside the fleet

Not much, on purpose: the generated files of `ci`, `lite`, and `full` don't change. Malcolm's
first-boot script learns to accept sensors from other sites, and netcheck learns the sites
(`--site <code>`).
