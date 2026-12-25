---
description: A guided walk through every part of a running range, from the SCADA screens to the SOC, with what to click and what you should see.
tags:
  - role:operator
  - role:blue-team
  - role:red-team
---

# Tour

The range is running and the [tunneler](../get-started/connect.md) is up. Now what?

This section walks through each part of the range, in the order a plant visitor would see
them: the control room first, then the engineering side, then the people watching the
network. Each page stands alone, so jump to the one for your seat.

| Page | What you'll do | Variant |
|---|---|---|
| [Operate the plant](operate.md) | Read the SCADA screens, change a setpoint, acknowledge an alarm | all |
| [Brew a batch](brew.md) | Take the brewhouse through a brew with the batch engine | lite, full |
| [Building automation](building.md) | Watch the taproom, the cold room, and the cellar's CO₂ sensors | lite, full |
| [Operator stations](stations.md) | Use the two HMI panels on the plant floor | lite, full |
| [Engineering workstation](ews.md) | Talk to PLCs and field devices with the engineer's tools | lite, full |
| [Historian](historian.md) | Look at trends in Grafana | lite, full |
| [Vendor remote access](vendor.md) | Come in from the internet side as the integrator does | full |
| [The SOC](soc.md) | Find the range's traffic and alerts in Malcolm and Wazuh | full |
| [The white cell](white-cell.md) | See what really happens in the plant, and drive it | lite, full |

If brewing is new to you, [Brewing in ten minutes](../background/brewing.md) explains what the
vessels on the screens are for. If one of the tools is new to you,
[Background](../background/index.md) has a page for each.

!!! tip "Passwords"

    Every sign-in on this tour uses a password from one file on the phenix host.
    [Passwords](../reference/passwords.md) has the table.
