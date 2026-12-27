---
description: How to propose a change - branch and commit names, the separate commits for generated files and docs, the changelog rule, and the companion repositories.
tags:
  - role:developer
---

# Contributing

Thanks for wanting to. This page is the short version, and
[`.github/CONTRIBUTING.md`](https://github.com/GhostofGoes/brew/blob/main/.github/CONTRIBUTING.md)
in the repository is the one GitHub shows you when you open a pull request. They say the same
thing.

## Before you start

**Open an issue first for anything big.** [The roadmap](roadmap.md) lists what's already
planned, so check there too.

**The range is a practice network.** Its hosts have weak credentials and insecure settings on
purpose, and those aren't bugs. [Risks](../range/risks.md#decided-on-purpose) records each
one. If you've found one that *isn't* recorded, that's a bug, and I want to hear about it.

## Set up

The PLC program archives (`*.zip`) are in [Git LFS](https://git-lfs.com/), so install it
first:

```shell
git lfs install
git clone https://github.com/<your-username>/brew.git
cd brew
make install-dev
```

`make install-dev` installs [prek](https://prek.j178.dev/) and registers the git hooks.

## Branches and commits

Both use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) types.

- **Branch:** `type-description`, for example `feat-add-keg-washer`. A hook rejects a name that
  isn't kebab-case, and a commit on `main`.
- **Commit:** `type(scope): subject`, for example
  `feat(sim): add the keg washer to the packaging model`. The scope is optional and names the
  part of the range: `sim`, `plantgen`, `plc-cellar`, `fuxa`, `soc`, `viz`, `images`, `docs`.

| Type | For |
|---|---|
| `feat` | A new feature |
| `fix` | A bug fix |
| `ci` | The workflows and the hooks |
| `docs` | Documentation only |
| `style` | Formatting that doesn't change meaning |
| `refactor` | Neither a fix nor a feature |
| `test` | Tests |
| `chore` | The build, generated files, and tools |

**Keep these in separate commits**, so a reviewer can read your change without the files a
tool wrote:

1. the change itself
2. the generated files (`chore: regenerate ...`), from the commands in
   [Regenerate and test](regenerate.md)
3. the documentation

## What a change must pass

Every check is a prek hook, and CI runs the same hooks ([CI](ci.md)).

```shell
make lint            # every hook on every file
make container-lint  # the same, in the dev container, as CI runs it
```

**Don't skip a hook because a tool is missing on your machine.** Run it in the dev container.

## Docs and the changelog

- **If a user would notice your change, add a line to `CHANGELOG.md`**, under the current
  month. "A user" is anybody who runs the range, attacks it, defends it, or builds on it.
- If your change makes a page of this site wrong, fix the page in the same pull request
  ([Docs site](docs.md)).

## Companion repositories

The range needs code that lives in other repositories:

| Repository | What the range takes from it |
|---|---|
| [sceptre-phenix](https://github.com/GhostofGoes/sceptre-phenix), branch `brew` | phenix itself, with the changes the range needs. `apps/Dockerfile` pins the image that the branch publishes |
| [minimega](https://github.com/GhostofGoes/minimega), branch `brew` | minimega, with the changes the range needs. [Install phenix](../get-started/install.md#get-and-start-phenix) and `tests/integration/dry_run.sh` pin the image that the branch publishes |
| [sceptre-phenix-apps](https://github.com/GhostofGoes/sceptre-phenix-apps), branch `brew` | The phenix apps the range runs on. They're in the phenix image. `prek.toml` pins the same commit for the hooks that test the `cherrymountain` app and its SCORCH component |
| [sceptre-phenix-images](https://github.com/GhostofGoes/sceptre-phenix-images) | The recipes of the two images that aren't `cm-*` images: VyOS and Kali Purple |

Each branch `brew` is rebased on its upstream from time to time
([What the range adds](software.md#the-forks-the-range-runs-on)), so **pin a commit or the
digest of an image, never the branch.** Move the pins together, and run
`tests/integration/dry_run.sh` afterward.

A change here can make a pin there stale, and the reverse. Say so in the pull request, and
link the pull request of the other repository.

The `cm-*` image configs are only in this repository, in `images/`. Don't copy them to the
images repository.

## License

By contributing, you agree that your contributions are licensed under the
[GNU Affero General Public License v3.0](https://github.com/GhostofGoes/brew/blob/main/LICENSE).
