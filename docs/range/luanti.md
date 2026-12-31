---
description: The Luanti world - a block-game copy of the brewery that follows the simulation, which the white cell and guests join from their own computers.
tags:
  - role:range-builder
  - component:luanti
  - component:cm-viz
  - zone:mgmt
---

# The Luanti world

[cm-viz](cm-viz.md) is the white cell's 3D view in a browser. The Luanti world is the same idea
in a game: a copy of the brewery, made of blocks, that changes as the simulation changes. You
walk through the cellar and watch the CO₂ layer rise, and so can everyone you invite.

[Luanti](https://www.luanti.org/) is a free, open-source game that used to be called Minetest.
It looks like Minecraft, needs no account, and costs nothing.

**Don't give the join password to trainees.** The world shows ground truth: what's really
happening in the plant, not what the operators' screens say. It's for the white cell and for
guests.

It's an extra. For an exercise, cm-viz is still the view to rely on.

## Start it

You need a running `lite` or `full` (`ci` has no cm-viz and no event API), and the range's own
phenix, from [Install phenix](../get-started/install.md). On the phenix host:

```shell
/phenix/brew/luanti/cm-luanti.sh up
```

It finds the running experiment, starts the server in Docker, and prints a join card with the
address, the port, and a random password. Give the card to the people you want in.

The [guide](https://github.com/GhostofGoes/brew/blob/main/luanti/GUIDE.md) walks an operator
through the setup and a player through installing a client on Windows, macOS, Linux, and Android.
It's written for people who've never touched Luanti or Minecraft.

## How it connects

```mermaid
flowchart LR
  V["cm-viz on sim-ctl"] -- "frames, twice a second" --> S["Luanti server<br/>Docker on the phenix host"]
  S -- "events of the console" --> E["event API on sim-ctl"]
  S -- "UDP 30000" --> C["Luanti clients<br/>on the players' computers"]
```

The server asks phenix on which ports of the host the
[forwards](phenix.md#reaching-a-service-in-a-vm) of `sim-ctl` are, and asks again when the
experiment restarts. **Only the range's phenix answers that.** Upstream phenix doesn't list the
port.

When the data stops, the text in the world turns gray and says why, and
`luanti/cm-luanti.sh status` says the same.

## What's in it

- **The scenes of cm-viz:** the cellar with its CO₂ layer, the fermenters, and the plant's power.
- **A console:** buttons that send events to [the event API](../exercises/events.md). They work
  the purge fans, a CO₂ release, a stuck spunding valve, and the utility breaker. Each press is
  logged with the player's name.
- **A topology city:** the network of `full`, as a place you can walk around. Hosts that `lite`
  doesn't have say so. It doesn't show live state.
- **An operator view**, which waits for the same relay as
  [cm-viz's](cm-viz.md#the-operator-view). In the range, the world refuses to switch to it.

Everyone in the world sees the same view.

## Who can do what

Luanti gives every new player name the join password until its player changes it, so a name
alone proves nothing. The world works around that:

- **The console is open to everyone by default, which is right for a demo. For an exercise, lock
  it:**

    ```shell
    /phenix/brew/luanti/cm-luanti.sh up --admin whitecell --control privileged
    ```

    A player then needs the console word that `up` prints, for each visit. The admin gets a
    password of their own.

- Nobody can dig or build.
- A new join password doesn't lock out the names that joined before. `cm-luanti.sh reset` does.

**The console isn't the only way to the event API.** Anyone who reaches the forwards on the
phenix host can post events without it
([Operations](operations.md#the-ranges-own-security)).

## At a site of the fleet

One world shows one site of [the fleet](../multisite/index.md). Give the experiment and the
site's simulation host with `--experiment` and `--vm`. The topology city stays the one of `full`,
and a button for something the site doesn't have gets an error.

## What hasn't run

- **The world hasn't met a booted range.** It ran live through a real phenix and minimega, with
  the offline simulation in a small VM in place of `sim-ctl`: a player joined over the network,
  the console's event arrived, and the world followed two restarts of the experiment.
- The current Luanti client, and the clients for Windows, macOS, and Android. The ones that were
  tested are 5.6.1 and 5.10.0 on Linux.
- A phenix cluster, where the forward may be on another host.

[luanti/README.md](https://github.com/GhostofGoes/brew/blob/main/luanti/README.md) has the
settings, the design, and the rest of the known gaps.
