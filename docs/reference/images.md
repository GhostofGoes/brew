---
description: Every VM image of the range - what it's built from, its disk size, which nodes boot it, and what's installed in it.
tags:
  - role:range-builder
  - role:developer
  - component:phenix
---

# Images

The range boots 12 images of its own (`cm-*`), plus VyOS and Kali Purple, which come from the
phenix images repository. [Pull the VM images](../get-started/images.md) is how you get them.

Two more aren't in `ci`, `lite`, or `full`. **Neither has booted with the range's files yet.**

- `cm-ferrofire` is the field device of [the ferrofire variant](../range/ferrofire.md).
- `cm-sensor` is the network sensor of a site of [the fleet](../multisite/sites.md#the-sensor).

--8<-- "images.md"

**You don't build these to run the range.** The Images workflow builds them on GitHub and
publishes them to GHCR, and a host pulls them with `oras`.

The rest of this page is the images' own README, shown here as it is in the repository
([`images/README.md`](https://github.com/GhostofGoes/brew/blob/main/images/README.md)). It has
one section per image: what's installed, what runs at boot, and why. "The commands above" in a
section are those of
[the README's part on building an image](https://github.com/GhostofGoes/brew/blob/main/images/README.md#get-an-image),
which isn't shown here.

--8<-- "readme-images.md"
