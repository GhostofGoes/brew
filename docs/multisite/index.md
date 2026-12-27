---
description: The multi-site fleet - four breweries and a head office joined by a site-to-site VPN over a mock internet of five BGP networks - and what exists of it today.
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

**It's a plan with tested parts, not a range you can start.** There's no `phenix-fleet.yml`,
and no site has started on VMs. [Run the parts of the fleet](run.md) has what you can run
today, and [the plan](PLANS.md) has the design, the decisions, and the stages.
