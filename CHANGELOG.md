# Changelog

What changed in CherryMountain Brewery that you'd notice, newest first.

The range has no releases yet, so the entries go by month, and `main` is the version. A change
that a user, an exercise author, or a range builder would notice gets a line here. A refactor
nobody can see doesn't.

<!-- --8<-- [start:entries] -->
## December 2026

### Added

- **A documentation site**, at <https://ghostofgoes.github.io/brew/>. Everything from the old
  README, user guide, and design document is there, rewritten and split up by what you're
  trying to do, with a page for every node, protocol, and exercise, and an offline copy to
  download. Click a picture to enlarge it, and every diagram has a button that opens it over
  the whole window.
- **The parts of a multi-site fleet**: four breweries and a head office, joined by a VPN over a
  mock internet. **It isn't a range that you can start yet**, and no site has booted.
  [The multi-site fleet](https://ghostofgoes.github.io/brew/multisite/) has the plan, what
  exists, and how to run each part
  ([PR 11](https://github.com/GhostofGoes/brew/pull/11)).
- A phenix workflow for each site of the fleet, and one for its WAN (`phenix-site-<code>.yml` and
  `phenix-wan.yml`), generated and checked offline. A site is written down as its differences
  from the plant, in `topology/plant/sites.yaml`, and the WAN in `topology/wan/wan.yaml`. The
  WAN has a scripted run for each of four faults.
- A page for each site of the fleet, with a network diagram, its weak spots, and its nodes, and
  [one with the whole architecture](https://ghostofgoes.github.io/brew/multisite/architecture/),
  where what's planned is dashed.
- A thirteenth image, `cm-sensor`: Malcolm's capture half, for a site that sends to the SOC of
  the head office. `ci`, `lite`, and `full` don't use it.
- Alarms for two things the plant could already do to you: the glycol supply losing its
  pressure, and an emergency panel without power.
- The SOC detects SSH between the hosts, and a root login.
- The `jam` event can name the keg machine and the date coder.
- The operator can hold the battery off, and reset a tripped main breaker.
- A PLC starts its program again after the watchdog stopped it, and the `full` and `lite`
  programs keep their retained values over a stop, a power loss, and an upload of the same
  program.
- CI starts `ci`, `lite`, and `full` with a phenix dry run.
- **The simulation repairs itself.** When a federate or a field device's I/O module is lost,
  `cm-federation` forms the HELICS federation again in about half a minute, and the plant goes
  on where it was. `cm-federation status` and `restart` on `sim-ctl` are the commands.
- **Port forwards that stay open.** The range's phenix opens a forward again after a VM or
  `phenix ui` restart, on the same host port, and `phenix vm forward list` shows its status.
- **A sixth scripted run, `detection-battery`**, which trains the reset of the CO₂ supply
  shutoff, with the events `gas-detection battery-fail` and `battery-restore` behind it and a
  trouble lamp on the Building screen.
- **The Luanti world**: the plant as a block game that the white cell and guests join from their
  own computers, with a console that sends events. One command starts it on the phenix host. **It
  hasn't met a booted range yet.**
  [The Luanti world](https://ghostofgoes.github.io/brew/range/luanti/) has the details
  ([PR 5](https://github.com/GhostofGoes/brew/pull/5)).
- Two events: `purge-fans` works the hand-off-auto switch of the purge fans, and `spunding-fault`
  sticks a fermenter's spunding valve at a pressure.
- The `withdraw-batch` event takes back the brews of a request that haven't started.
- `plc-cellar` interlocks the knockout, the transfers, and the dry hop: wort and beer go only
  into a vessel that's empty, cleaned, off the CIP line, and not entered. The SOC detects a
  write to those outputs from the wrong host, and a transfer pump that runs without its
  permissive.
- The demand alarm follows the operator's target, and a target that isn't the design value has
  an alarm of its own.
- `plc-power` rides through an opening of the main breaker of less than 3 seconds.
- The SOC alerts on a DNP3 command for a point the utility doesn't have.
- **You can leave a part of the plant out.** The health checks of the federation,
  `cm-federation status`, and the app's status don't count a VM that you set not to boot, or a
  federate that you took off its list, as missing. They follow the change at the next start
  ([Leave a part out](https://ghostofgoes.github.io/brew/range/operations/#leave-a-part-out)).
- The state of health looks at the time server on `sim-ctl`, and in `ci` on `scada-fuxa` too.
- A page on how to update an existing range, in
  [Install phenix](https://ghostofgoes.github.io/brew/get-started/install/#update-an-existing-range).

### Changed

- **The range runs on the `brew` branches** of the phenix, phenix-apps, and minimega forks, by
  pinned images. The install steps changed: you build one image and set two names in a `.env`
  file ([Install phenix](https://ghostofgoes.github.io/brew/get-started/install/)). **Update an existing host by those
  steps before you start a range from this version.**
- **The utility's DNP3 link reaches only the utility's own points.** The gateway refuses a
  command for a breaker or for one of the site's setpoints. The Zeek notice
  `DNP3_Breaker_Command` is now `DNP3_Control_Outside_Map`.
- The `undo` SCORCH component is gone. `qos` and `pcap` undo a run themselves, also after a
  cancel, so a canceled run needs no `--cleanup` by hand.
- A packaging shift fills an order of one bright tank (4,800 bottles and 27 kegs) and stops,
  at about 09:00. The `packaging-shift` run waits up to 20 minutes for a held line.
- **A KPI that nobody has measured is `null`, not 0.** That's every figure of
  `GET /api/v1/kpis` before the first step of the simulation, and a figure of a part that the
  plant doesn't have. If you have a script that reads them, make it accept both. The change is
  in the `cm-sim` image, so pull that again.
- The event API answers 400 to an event for a part that the plant doesn't have. It answered 202
  and dropped the event. `lite` and `full` have every part, so you only meet this at a site of
  the fleet.
- `cm-malcolm-health`, the health check of `malcolm`, counts only what `malcolm` captured
  itself, so the records of a sensor at another site can't hide that its own capture stopped.
- **The commands that write the generated files start with a new one, `wangen`.** The files of
  the fleet's sites follow `plant.yaml`, and also the topology modules, the hand-written health
  checks, and some injected files. So a change to any of those needs
  [the whole list](https://ghostofgoes.github.io/brew/development/regenerate/).
- plantgen refuses more mistakes in `plant.yaml`, for example a gateway that isn't a router. An
  error in the YAML is one line with the file, the line, and the column, and no longer a
  traceback.
- The vendor's approved window is in the plant's local time (America/Denver) by default.
- The tariff has the published rates of a real utility, and the loads were measured again: the
  plant uses about 303 MWh a year.
- Newer versions again: Malcolm 26.12.1, Node.js 22.24.0 in `cm-fuxa`, OpenPLC Editor 4.4.1,
  Docker 29.10.2, and the Kali Purple recipe `v2026.12.03`. Build or pull the images again.
- **The documents moved.** `USER_GUIDE.md`, `docs/DESIGN.md`, `docs/FUTURE_WORK.md`, and the
  PLC secure coding review are in `legacy/` now, untouched and not maintained. The site
  replaces them, and the README is short again.
- The screenshot scripts moved from `docs/examples/capture/` to `tools/capture/`.
- **Newer versions of what the range is built on**
  ([PR 15](https://github.com/GhostofGoes/brew/pull/15)): Malcolm v26.12.0, FUXA v1.3.6,
  Node.js 22.23.5 in `cm-fuxa`, pydantic 2.14.3 in the images, and newer phenix pins. If you
  built images before this, build or pull them again.
- The vendor's approved maintenance window can have a time zone.
- The on-peak window of the battery's peak shaving leaves out the tariff's holidays.

### Fixed

- **The operator's buttons on the packaging screens work.** OpenPLC's S7 server answered OK to
  FUXA's writes and stored nothing. The `cm-openplc` image patches it.
- **Every field device register has the number its PLC polls.** phenix sorts the points by
  name, and a PLC would have read one value as another.
- A write over Modbus from FUXA no longer gets lost when it arrives with a poll.
- The `packaging-shift` run says what state the line was in, and why, when the line isn't
  running. It always printed the same sentence.
- The SSH health check of `ews` asks the SSH server itself. The old one could stay red until
  somebody had connected.
- The cellar crew moves the last of the beer from BBT-201 to BBT-202 as soon as it fits, so the
  tank is free for the next fermenter sooner.
- A review of the whole project fixed 266 things, most of them in the simulation, the PLC
  programs, the images, and CI. That's too many to list, so
  [the commits](https://github.com/GhostofGoes/brew/commits/main) are the list.

## November 2026

### Added

- **The range got its own repository.** It moved here from a fork of
  `sceptre-phenix-topologies` on 2026-11-27, with its history, under the AGPL-3.0.
- **VM images you can pull.** CI builds the images and publishes them to GHCR, so a start no
  longer begins with hours of image builds
  ([PR 3](https://github.com/GhostofGoes/brew/pull/3)). They're rebuilt on the 15th of each
  month ([PR 4](https://github.com/GhostofGoes/brew/pull/4)).
- The `ci` images build for arm64 hosts, such as Apple Silicon
  ([PR 12](https://github.com/GhostofGoes/brew/pull/12), by
  [adamsrnmsu](https://github.com/adamsrnmsu)).

### Changed

- **Everything a phenix host needs is in `topology/`.** You deploy the range with a symlink
  to that folder, not a copy of the repository
  ([PR 6](https://github.com/GhostofGoes/brew/pull/6)).
- The image configs moved to `images/` at the root
  ([PR 8](https://github.com/GhostofGoes/brew/pull/8)).
- The user guide pulls the images first and builds them only as a backup, and it was rewritten
  in plain English ([PR 9](https://github.com/GhostofGoes/brew/pull/9)).
<!-- --8<-- [end:entries] -->
