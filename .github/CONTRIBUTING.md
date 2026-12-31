# Contributing to CherryMountain Brewery

Thank you for your interest in the CherryMountain Brewery range. This guide
describes how to propose a change and what a change must pass before it merges.

## Table of Contents

- [Getting Started](#getting-started)
- [How to Contribute](#how-to-contribute)
  - [Reporting Issues](#reporting-issues)
  - [Suggesting Enhancements](#suggesting-enhancements)
  - [Submitting Code](#submitting-code)
- [Code Quality](#code-quality)
  - [Dev container](#dev-container)
  - [Generated files](#generated-files)
  - [Companion repositories](#companion-repositories)
- [Updating Dependencies](#updating-dependencies)
- [Updating Actions](#updating-actions)
- [License](#license)

## Getting Started

1. **Fork the Repository**: Click the "Fork" button at the top right of the repository page to create your own copy of the project.

2. **Clone Your Fork**: The OpenPLC program archives (`*.zip`) are in [Git LFS](https://git-lfs.com/), so install it first:
   ```bash
   git lfs install
   git clone https://github.com/<your-username>/brew.git
   ```

3. **Set Upstream Remote**: Add the original repository as an upstream remote to keep your fork up to date:
    ```bash
    git remote add upstream https://github.com/GhostofGoes/brew.git
    ```

4. **Install the Hooks**: Install the dev tooling and register the git hooks once. It installs prek with [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/), or with pip in an active virtual environment (Debian and Ubuntu do not let pip install into the system Python):
    ```bash
    make install-dev
    ```

## How to Contribute

### Reporting Issues

If you encounter a bug or have a feature request, please open an issue in the [Issues](https://github.com/GhostofGoes/brew/issues) section. Be sure to include:

- A clear description of the issue.
- The variant of the range (`ci`, `ferrofire`, `lite`, `full`, or a site of the multi-site variant) and the commit.
- Steps to reproduce the issue.
- Any relevant screenshots or logs.

The range is a practice network. Its hosts have weak credentials and insecure
settings on purpose, and those are not bugs.
[Risks and open questions](../docs/range/risks.md) records each one.

### Suggesting Enhancements

We welcome suggestions for improvements! Please open an issue to discuss your ideas before implementing them. The [roadmap](../docs/development/roadmap.md) lists the work that is already planned.

### Submitting Code

1. **Create a Branch**: Create a new branch for your feature or bug fix using [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) notation. The branch name should follow this format:
    ```bash
    type-description
    ```
    Where `type` can be one of the following:
    - `feat`: A new feature
    - `fix`: A bug fix
    - `ci`: Changes to the CI workflows and the hooks
    - `docs`: Documentation only changes
    - `style`: Changes that do not affect the meaning of the code (white-space, formatting, etc.)
    - `refactor`: A code change that neither fixes a bug nor adds a feature
    - `test`: Adding missing tests or correcting existing tests
    - `chore`: Changes to the build process, generated files, or auxiliary tools and libraries

    Example:
    ```bash
    git checkout -b feat-add-keg-washer
    ```

    A hook rejects a branch name that is not kebab-case (letters, digits, `-`, and `_` only), and a commit on `main`.

2. **Make Your Changes**: Implement your changes, and regenerate the files that depend on them (see [Generated files](#generated-files)).

3. **Commit Your Changes**: Commit your changes using [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) notation. A hook checks the format of the message:
    ```bash
    type(scope): subject
    ```
    * **Scope** is optional and names the part of the range that changes, for example `sim`, `plantgen`, `plc-cellar`, `fuxa`, `soc`, `viz`, or `images`.
    * **Subject** should be a short description of the change.

    Example:
    ```bash
    git commit -m "feat(sim): add the keg washer to the packaging model"
    ```

    Keep these in separate commits, so that a reviewer can read the change without the files that a tool wrote:
    * the change itself,
    * the generated files (`chore: regenerate ...`),
    * the documentation.

4. **Rebase Your Branch**: Before opening a pull request, ensure your branch is up to date with the main branch.
    ```bash
    git fetch upstream
    git rebase upstream/main
    ```

5. **Push to Your Fork**: If you had to rebase a branch that you already pushed, you need to force push it:
    ```bash
    git push origin feat-add-keg-washer --force-with-lease
    ```

6. **Open a Pull Request**: Go to the original repository and open a [pull request](https://github.com/GhostofGoes/brew/pulls). Provide a clear description of your changes and reference any related issues.

## Code Quality

This project uses [prek](https://prek.j178.dev/) (a Rust drop-in alternative to `pre-commit`) for every check: lint (shell, Python, YAML, Dockerfiles, compose files, systemd units, spelling, GitHub Actions security with [zizmor](https://docs.zizmor.sh/)), the phenix JSON Schemas, the network plan, that generated files are current, and the test suites. The same hooks run in CI via the [CI workflow](workflows/ci.yml). [CI](../docs/development/ci.md#the-hooks) describes what each group of hooks examines.

Run every hook against every file manually:

```bash
make lint
# or, equivalently
prek run --all-files
```

Run one hook, for example the tests of the simulation:

```bash
prek run --all-files cm-sim-tests
```

prek installs the hook tools itself (Python, Node). These hooks need something on the machine; the dev container has the same:

| Hook | Needs | Install |
|---|---|---|
| `hadolint-docker` (Dockerfiles) | Docker, which pulls the pinned hadolint image | [Docker Engine](https://docs.docker.com/engine/install/) |
| `cm-systemd-units` (systemd units) | `systemd-analyze` | `sudo apt-get install systemd` |
| `desktop-file-validate` (`.desktop` files) | `desktop-file-validate` | `sudo apt-get install desktop-file-utils` |
| `cm-fuxa-batch-tests` (FUXA batch engine) | Node 22 or newer | [Node.js](https://nodejs.org/) |
| `cm-sim-tests`, `cm-fuxa-batch-tests` (compiled PLC programs) | Node 22 or newer, g++, and strucpp; without them the tests skip | `plc/common/build_zip.sh --toolchain` builds strucpp |
| `cm-soc-tests`, `cm-app-tests` (injected scripts and rules) | `jq`, `nft`, `suricata`, and `dnsmasq`; without them the tests skip | `sudo apt-get install jq nftables suricata dnsmasq-base` |
| `cm-viz-browser-tests` (cm-viz's pages) | Node 22 or newer, and Playwright with its Chromium; without them the test skips | Run it in the dev container: `make container-run CMD='prek run --all-files cm-viz-browser-tests'` |

The hooks that check phenix configs fetch the pinned sceptre-phenix JSON
Schemas over HTTPS on first use and cache them. See the comments in
`prek.toml`.

The `ty` hook checks the types of all Python but the spikes, with one configuration
(`ty.toml`). Fix a finding with the right type. Where that cannot be done, an ignore
names the rule and says why: `# ty: ignore[invalid-assignment]  # the reason`. The hook
installs the packages that the code imports, in the versions of the test hooks; a test
fails when they differ.

In CI a skipped test fails ([`tools/ci/no_skips.py`](../tools/ci/no_skips.py)), so a
new tool of a test also goes into the Dockerfile of the dev container, and a new Python
package into the `additional_dependencies` of the test's hook and of the `ty` hook.
A test that runs for more than 10 minutes ends its hook in CI, and the log shows where it
hung (`PYTEST_ADDOPTS` in [`ci.yml`](workflows/ci.yml)).

Some tests are not hooks, because they need Docker or a phenix host.
[Regenerate and test](../docs/development/regenerate.md#tests-that-arent-hooks)
lists them and the commands that run them.

### Dev container

CI runs the hooks in the Linux dev container in [`.devcontainer/`](../.devcontainer/).
Use the same container when a hook needs a tool that your machine does not have.
Docker must be installed.

```bash
make container-lint                                  # all hooks, as CI runs them
make container-run CMD='prek run --files <file>'     # hooks on some files
make container-shell                                 # a shell in the container
```

The image comes from GHCR, so you do not have to build it. For Windows, VS Code,
and the Dev Containers CLI, see [AGENTS.md](../AGENTS.md).

### Generated files

`topology/plant/plant.yaml` is the source of the plant model,
`topology/plant/sites.yaml` of the sites of the fleet, and `topology/wan/wan.yaml` of the
WAN between them. Tools write many files from them: `topology/plant/generated/`, the app
blocks in the scenarios, the files of the sites and of the `wan` variant, the FUXA
projects, the copies under `topology/phenix-injects/`, and the PLC program archives. The
files of the sites also follow the hand-written `topology-core.yml`, `topology-soc.yml`,
and `topology-remote-access.yml` in `topology/phenix-configs/`, `topology/phenix.yml`,
the health checks in `topology/plant/soh/`, and each file in `topology/phenix-injects/` of
which a site has a copy. Do not edit a generated file by hand. Change the source, and run
the tools again. [Regenerate and test](../docs/development/regenerate.md) has
the commands, in order.

The hooks fail when a generated file is stale (`cm-sync-check`,
`cm-fuxa-check`, and the tests of each generator).

### Documentation

The documentation is a site, <https://ghostofgoes.github.io/brew/>, built from the
Markdown in [`docs/`](../docs/). [Docs site](../docs/development/docs.md) has how to
preview a change, how a page is written, and what the build refuses.

- A change that a user would notice gets a line in [`CHANGELOG.md`](../CHANGELOG.md),
  under the current month.
- When a change makes a page wrong, change the page in the same pull request.
- The build checks what the pages say against the topology and the plant model (hosts,
  addresses, VLANs, images, tags). So a renamed host fails the `cm-docs-check` hook until
  the pages have the new name.
- The documents in [`legacy/`](../legacy/) are a record. Do not change them.

### Companion repositories

The range needs code that lives in other repositories:

| Repository | What the range takes from it |
|---|---|
| [sceptre-phenix](https://github.com/GhostofGoes/sceptre-phenix), branch `brew` | phenix itself, with the changes that the range needs. `apps/Dockerfile` pins the image that the branch publishes |
| [minimega](https://github.com/GhostofGoes/minimega), branch `brew` | minimega, with the changes that the range needs. [Install phenix](../docs/get-started/install.md) and `tests/integration/dry_run.sh` pin the image that the branch publishes |
| [sceptre-phenix-apps](https://github.com/GhostofGoes/sceptre-phenix-apps), branch `brew` | The phenix apps that the range runs on. They are in the phenix image. `prek.toml` pins the same commit for the hooks that test the `cherrymountain` app and its SCORCH component |
| [sceptre-phenix-images](https://github.com/GhostofGoes/sceptre-phenix-images) | The recipes of the two images that are not `cm-*` images: VyOS and Kali Purple |

Each branch `brew` is rebased on its upstream from time to time
([What the range adds](../docs/development/software.md)), so pin a commit or the
digest of an image, not the branch. Move the pins together, and run
`tests/integration/dry_run.sh` after it.

A change here can make a pin there stale, and the reverse. Say so in the pull
request, and link the pull request of the other repository.

The `cm-*` image configs are only in this repository, in
`images/`, and the Images workflow builds each one. Do not copy
them to the images repository. A change goes there only when it changes an
image that the images repository already has (VyOS, Kali Purple).

## Updating Dependencies

A dependency moves only to a release that is at least 21 days old. A faulty or a
hijacked release is usually found in that time. The rule holds for every pin:
Python and npm packages, hooks, actions, container images, downloaded files, Go
modules, packages from a vendor's APT repository, and commits (the date of the
commit counts).

There is no waiting time for:

- the `sceptre-*` repositories, the repositories of `sandialabs`, minimega, and
  Malcolm;
- a release that fixes a high or critical vulnerability, or a critical defect
  that affects this project. Name the CVE or the defect in the commit message;
- packages from the repositories of a stable distribution itself (`apt upgrade`
  on an Ubuntu LTS release);
- the commit of ferrofire in `images/cm-ferrofire.yml`, because the variant is
  there to test the newest one.

A pin that is younger does not move back.

`prek update` and Dependabot wait 21 days (`update.cooldown_days` in
`prek.toml`, `cooldown` in [`dependabot.yml`](dependabot.yml)). Dependabot does not
wait for a security update. prek has no exception for one repository, so give it on
the command line: `prek update --repo <url> --cooldown-days 0`. pip and npm take
the date as `--uploaded-prior-to` and `--before`.

## Updating Actions

[Dependabot](dependabot.yml) opens a pull request each month for the pinned
Actions. To update them by hand:

1. Change the version comment, e.g. `# v4` to `# v7` to update an action from v4 to v7.
1. Update the pinned hash:

    ```bash
    make update-actions
    ```

## License

By contributing to this project, you agree that your contributions will be licensed under the [GNU Affero General Public License v3.0](../LICENSE).
