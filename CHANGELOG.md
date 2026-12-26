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
- Alarms for two things the plant could already do to you: the glycol supply losing its
  pressure, and an emergency panel without power.
- The SOC detects SSH between the hosts, and a root login.
- The `jam` event can name the keg machine and the date coder.
- The operator can hold the battery off, and reset a tripped main breaker.
- A PLC starts its program again after the watchdog stopped it, and the `full` and `lite`
  programs keep their retained values over a stop, a power loss, and an upload of the same
  program.
- CI starts every variant with a phenix dry run.

### Changed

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
