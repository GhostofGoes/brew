---
description: What the range is for, what it deliberately leaves out, and where the things it leaves out (adversary emulation, business IT, a real SIS) would attach later.
tags:
  - role:range-builder
  - role:developer
---

# Goals and non-goals

## What it's for

- **A realistic, internally consistent brewery OT environment.** Engineers and operators can
  run it, defenders can baseline it, and researchers can extend it.
- **Open source only**, with permissive or copyleft OSI licenses. One node is an exception, by
  its upstream image ([Licensing](licensing.md)).
- **Fully unattended.** Every VM is configured at boot from injected files. There's no manual
  GUI setup, anywhere.
- **Use as much of phenix as applies:** apps, SoH, packet capture, images, SCORCH, and the
  workflow directory layout.
- **Show how the subsystems of a plant interact:** process, utilities, building, power, and the
  utility grid. A brewery isn't five demos next to each other, and neither is this.
- **Fit one host.** `full` is sized for 32 or more cores and 512 GB of memory, of which its VMs
  take 160 GB. `lite` and `ci` scale it down ([Pick a variant](../get-started/variants.md)).

## What it isn't

Each of these has a place where it would attach later.

| Not in the range | Why | Where it would attach |
|---|---|---|
| **Adversary emulation.** No offensive Kali, no Caldera, no scripted attacks | It's a plant and a SOC first. `soc-purple` is Kali Purple, the defensive edition | The phenix `caldera` app and the SCORCH `caldera` and `art` components can attach to the DMZ, the CORP zone, or the vendor network |
| **Business IT.** No ERP, MES, LIMS, Active Directory, email, or point of sale | Out of scope, and so is PCI DSS | The CORP zone has a single workstation as the attach point |
| **A real safety instrumented system** | Safety interlocks are modeled in PLC logic and simulated hardwired relays. IEC 61511 design is out of scope | |
| **High-fidelity building energy analysis** | The building models are low-order on purpose ([Building automation](building.md)) | |
| **Regulatory paperwork.** Permits, licenses, filings, training, written programs | They're documented, not emulated ([Standards](standards.md)) | The range keeps the *records* the controls would produce, so an exercise can ask what an attacker could falsify |

"No scripted attacks" doesn't mean you can't attack it. The two
[attack walkthroughs](../exercises/index.md) are things a person does by hand, and the
detections for them are built.

## The names are made up

The company, the utility (*Summit Valley Power*), the ISP (*ShadeCast Cable*), and the
integrator (*Ridgeline Process Controls*) are fictional. Any resemblance to a real brewery is
because breweries resemble each other.
