---
description: The GitHub workflows of the repository - what triggers each one and what it runs - plus the prek hooks and the dev container they run in.
tags:
  - role:developer
---

# CI

**Nearly every check is a [prek](https://prek.j178.dev/) hook in `prek.toml`**, and CI runs the
same hooks you run locally, in the same container. The dry run and the spikes need Docker or VMs,
so they're scripts with a workflow of their own. There's no check that exists only in a workflow
file.

## Workflows

| Workflow | Runs on | What it does |
|---|---|---|
| **CI** (`ci.yml`) | Every pull request, and a push to `main` | Every hook on every file, in the dev container. A Lint job runs the checks, a Test job runs the test suites, and a Browser job loads the pages of cm-viz in headless Chromium. The browser has a job of its own because Chromium draws WebGL on the CPU, and beside the suites that compile programs it would wait for them |
| **Docs** (`docs.yml`) | Every pull request and every push to `main`, because the site is generated from most of the repository | A strict build of this site. On a pull request, the built site is an artifact. On `main`, it's deployed to GitHub Pages. A scheduled run checks the external links |
| **Dry run** (`dry-run.yml`) | A change to `topology/`, `apps/`, or `prek.toml` | Starts `ci`, `lite`, and `full` with `phenix experiment start --dry-run` on the phenix image, with no VM. The sites of [the fleet](../multisite/index.md) and the `wan` variant aren't in it: start those [by hand](regenerate.md#tests-that-arent-hooks). phenix checks and stores every config, and every app runs its stages. The script also reads the NTP servers and the IPsec suite in the router configurations that phenix rendered, and fails when the phenix-apps of the image aren't the pinned commit |
| **Images** (`images.yml`) | A change to an image config, the 15th of each month, or by hand | Builds the VM images (about 20 minutes each). On `main` it publishes them to GHCR. **A pull request builds the changed configs and publishes nothing** |
| **Luanti** (`luanti.yml`) | A change to `luanti/`, `sim/`, `viz/`, or the full variant's `helics.json`, or by hand | Builds the `cm-luanti` image and runs [the smoke test](regenerate.md#tests-that-arent-hooks) on it. On `main` it publishes the tested image to GHCR as `latest`. By hand, it publishes the image under the branch's name. **A pull request publishes nothing** |
| **phenix image** (`phenix-image.yml`) | A change to `apps/` | Builds `apps/Dockerfile` and runs the app in the image |
| **Spikes** (`spikes.yml`) | A push to `main` that changes `spikes/`, or by hand | Boots real VMs on GitHub runners with KVM. It's slow. Two spikes run only by hand, by name: `wan-bgp-vyos` (the fleet's WAN on VyOS routers, about an hour) and `serial-pr130` |
| **Dev container** (`devcontainer.yml`) | A change to `.devcontainer/Dockerfile` on `main` | Publishes the container that every other check runs in |

Put `[skip ci]` in the message of a commit to `spikes/` when you don't want the VMs booted.

## The hooks

`make lint` runs them all. What they cover:

- **Hygiene:** codespell, yamllint, conventional commit messages, branch names, and
  [zizmor](https://docs.zizmor.sh/) on the workflows.
- **phenix configs:** every Topology, Scenario, Workflow, and Image config is validated against
  the sceptre-phenix JSON Schemas, pinned by commit.
- **YAML style:** block style for phenix YAML. Only empty `{}` and `[]` may use flow syntax.
- **systemd:** `systemd-analyze verify`, and a hardening limit (an exposure score of 3.0, with
  looser limits for FUXA and ot-sim) on every unit.
- **Shell:** shellcheck, including the shell embedded in image configs.
- **Python:** `ruff check` on the packages that configure it, and `ty check` (types) on all Python but the spikes: the packages, the injected scripts, the tools, and the tests. The hook installs the packages that the code imports, in the versions of the test hooks, so a run needs no network.
- **Docker and desktop files:** hadolint, dclint, and `desktop-file-validate`.
- **The network plan:** `netcheck`, for the variants and for each site of the fleet
  ([How it's tested](testing.md)).
- **Stale generated files:** `cm-sync-check`, `cm-fuxa-check`, `cm-luanti-topology-check`, and the
  tests of each generator.
- **Mermaid diagrams:** `cm-mermaid` runs `mermaid.parse()` on each diagram in the Markdown
  files. **It checks the syntax and doesn't draw anything**, so look at a diagram that you
  changed.
- **The test suites**, one hook each.
- **The docs:** the page checks and the docs tooling's tests.

`spikes/` and `tests/` are exempt from the stricter checks.

## The dev container

Some hooks need Linux tools (`systemd-analyze`, `nft`), so CI runs everything in the container
in `.devcontainer/`, and you can too:

```shell
make container-lint                                  # all hooks, as CI runs them
make container-run CMD='prek run --files <file>'     # hooks on some files
make container-shell                                 # a shell in the container
```

The image comes from GHCR, so you don't have to build it. `AGENTS.md` in the repository has the
Windows and VS Code instructions.

- **When a hook needs a new system tool, add it to the Dockerfile.** Don't install it in a
  workflow step.
- When a test needs a new Python package, add it to the `additional_dependencies` of its hook
  and of the `ty` hook, which checks the types.
- Behind a proxy that inspects TLS, set `DEVCONTAINER_CA_FILE` to a PEM file with the proxy's
  CA certificates.

## Dependencies

**A release must be at least 21 days old before the range takes it.** That holds for every pin:
packages, hooks, Actions, container images, downloaded files, and commits. There's no waiting
time for:

- the `sceptre-*` repositories, the repositories of `sandialabs`, minimega, and Malcolm
- a release that fixes a high or critical vulnerability, or a critical defect that affects the
  range
- packages from the repositories of a stable distribution itself

Dependabot opens a pull request each month for the pinned Actions, the dev container, and the
packages of the docs build. It doesn't wait for a security update. The versions of the hooks are
in `prek.toml`, and `prek update` moves them.

To update the Actions by hand, change the version comment and run `make update-actions`.
[`CONTRIBUTING.md`](https://github.com/GhostofGoes/brew/blob/main/.github/CONTRIBUTING.md#updating-dependencies)
has the rule in full.

**Some releases are held back for a reason other than age.** In the update of December 2026
([PR 15](https://github.com/GhostofGoes/brew/pull/15)), two needed more than patience:

- **Wazuh:** the new release's password tool calls the manager's Python, and the range runs
  that tool inside a hardened unit. That needs a boot of `wazuh` to check.
- **ot-sim:** a newer commit sends an unchanged value less often.

The pull request's description has the whole list, with a reason for each.
