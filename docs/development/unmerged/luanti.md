---
description: The Luanti world - a block-game copy of the brewery that follows the simulation, which the white cell and guests join from their own computers.
tags:
  - role:range-builder
  - component:luanti
  - component:cm-viz
---

# The Luanti world

[cm-viz](../../range/cm-viz.md) is the white cell's 3D view in a browser. The Luanti world is
the same idea in a game: a copy of the brewery, made of blocks, that changes as the
simulation changes. You walk through the cellar and watch the CO₂ layer rise.

[Luanti](https://www.luanti.org/) is a free, open-source game that used to be called
Minetest. It looks like Minecraft, needs no account, and costs nothing.

[PR 5](https://github.com/GhostofGoes/brew/pull/5) adds it.

**Don't give the join password to trainees.** The world shows ground truth: what's really
happening in the plant, not what the operators' screens say. It's for the white cell and for
guests.

## How it connects

```text
  sim-ctl VM (cm-viz, event API)
          |  phenix tunnels
  phenix host: Luanti server (Docker), UDP port 30000
          |  your network
  computers of the players: Luanti client
```

The server runs in Docker on the phenix host, beside phenix. It reads the plant from cm-viz
on `sim-ctl` twice a second, and it follows a `sim-ctl` restart by itself.

## What's in it

- **One command starts it:** `luanti/cm-luanti.sh up` finds the running experiment, starts
  the container, and prints a join card with the address, the port, and a random password.
- **A console in the world:** buttons that send events to [the event API](../../exercises/events.md):
  the purge fans, a CO₂ release, a stuck spunding valve, the utility breaker. Each press is
  logged with the player's name.
- **Two views:** ground truth, and an operator view that shows only what the HMI shows. The
  switch changes the view for everybody in the world.
- **A topology city:** the network of `full`, as a place you can walk around. It doesn't show
  live state.
- **Two new events** in the simulation: `purge-fans` and `spunding-fault`.

## Access

Luanti gives every new player name the join password until its player changes it, so a name
alone proves nothing. The branch works around that: an admin gets a separate password, the
console can be locked behind a word, and the world can't be dug up or built on.

The guide on the branch (`luanti/GUIDE.md`) walks an operator through the setup and a player
through installing a client on Windows, macOS, Linux, and Android. It's written for people
who've never touched Luanti or Minecraft.

## Before you try it

**The world has met only a test harness so far, not a running experiment.** It needs `lite` or
`full`, because `ci` has no cm-viz and no event API. The guide is written for after the merge,
so until then there are three things that it doesn't say:

- **The image of the branch.** `latest` gets published when the branch merges, so start it with
  `luanti/cm-luanti.sh up --image ghcr.io/ghostofgoes/brew/cm-luanti:feat-luanti-world`.
- **The `cm-sim` image.** Build it from the branch. The published one is built from `main`,
  where the event API refuses everything that the console sends: it doesn't know the two new
  events, or the player's name that comes with each press.
- **The console's port.** The branch looks for the event API on port 8080 of `sim-ctl`, and the
  range serves it on 8081. So the world follows the plant, but the buttons that send an event
  don't work on a real range.
