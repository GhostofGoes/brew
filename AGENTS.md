# AGENTS.md

Instructions for AI coding agents that work in this repository. Read
[CONTRIBUTING.md](.github/CONTRIBUTING.md) for the branch, commit, and pull
request rules. Before you change a version, a digest, or a commit that is pinned,
read [Updating Dependencies](.github/CONTRIBUTING.md#updating-dependencies) there.

## Repository

This repository is the CherryMountain Brewery range: an OT cyber range for
[phenix](https://github.com/sandialabs/sceptre-phenix). [README.md](README.md)
describes the range and lists what each directory holds. The documentation is a
site (<https://ghostofgoes.github.io/brew/>) built from `docs/`:
[Get started](docs/get-started/index.md) is the procedure to run the range,
[The range](docs/range/index.md) is the design, and "Documentation" below has
the rules for a change to a page.

- `topology/` is the topology directory. On a phenix host it is
  `/phenix/topologies/cherrymountain-brewery` (a link to `topology/` of a clone
  under `/phenix`), and `phenix workflow apply cherrymountain-brewery` deploys
  it. Everything that a running range reads must be in `topology/`: the
  workflows, `phenix-configs/`, `phenix-injects/`, and what the `cherrymountain`
  app reads from its `sourceDir` (`plant/`, `tools/plantgen/`, `fuxa/`,
  `recipes/`, `wan/`). Do not rename those directories, and do not make a file in
  `topology/` read a file outside it when the range runs. The tests in
  `topology/` can read the rest of the repository.
- `images/` holds the image configs (`cm-*.yml`), at the repository root. A
  range does not read them when it runs: the Images workflow builds them, and
  a host pulls the images.
- `topology/plant/plant.yaml` is the source of the plant model,
  `topology/plant/sites.yaml` of the sites of the fleet, and `topology/wan/wan.yaml` of
  the WAN between them. The files of the sites also follow hand-written files:
  `topology-core.yml`, `topology-soc.yml`, and `topology-remote-access.yml` in
  `topology/phenix-configs/`, `topology/phenix.yml`, the health checks in
  `topology/plant/soh/`, and each file in `topology/phenix-injects/` of which a site has
  a copy. Do not edit a generated file (`topology/plant/generated/`, the app blocks in the
  scenarios, the files of the sites and of the `wan` variant, the FUXA projects, the
  copies under `topology/phenix-injects/`, the PLC program ZIPs). Change the source and
  run the tools again, in the order that
  [Regenerate and test](docs/development/regenerate.md) gives.
- Commit the change, the generated files (`chore: regenerate ...`), and the
  documentation as separate commits.
- Every `*.zip` is in Git LFS. Run `git lfs pull` before the hooks: without the
  program ZIPs, some tests fail for a reason that is not your change.
- The range runs on forks of phenix, of its apps, of minimega, and of the image
  recipes. They are other repositories. `prek.toml` pins a commit of the apps
  repository for the hooks that test the `cherrymountain` app, `apps/Dockerfile` pins
  the phenix image, and `tests/integration/dry_run.sh` and
  `docs/get-started/install.md` pin the minimega image
  ([Companion repositories](.github/CONTRIBUTING.md#companion-repositories)).
  When a change here makes that pin stale, say so. Do not skip the hook.
- The `cm-*` image configs are only in `images/`. Do not copy
  them to the images repository: it takes only changes to an image that it
  already has (VyOS, Kali Purple).
- The Spikes workflow (`.github/workflows/spikes.yml`) boots real VMs and is
  slow. It runs on a push to `main` that changes `spikes/**`,
  `.github/actions/cm-lab/**`, or the workflow itself, and on request
  (`workflow_dispatch`, which can select the spikes to run). `wan-bgp-vyos`, which
  tests the lists of the WAN generator (`tools/wangen`) on routers, and
  `serial-pr130` run only on request, by name. Put `[skip ci]` in
  the message of a commit to those paths when a run is not wanted.
- The Images workflow (`.github/workflows/images.yml`) builds the VM images and
  publishes them to GHCR (`ghcr.io/ghostofgoes/brew/<name>.qc2`). A push to
  `main` that changes `images/cm-*.yml` builds and publishes those
  images, and a change to the workflow itself builds all of them (about 20
  minutes for each image). A scheduled run builds all of them one time each
  month. A pull request builds the changed configs and publishes nothing. It also
  builds an image to test a change to the workflow, its selection script,
  `.github/actions/cm-lab/`, or `spikes/ci/build_image.sh`.
  `tools/ci/select_images.py` holds these rules. When you change them, change
  the script and its tests (`tools/ci/tests`), not the workflow. When you add
  an image config, add it to the lists of images in `docs/get-started/images.md`.
- The Luanti workflow (`.github/workflows/luanti.yml`) builds the cm-luanti
  image, runs `luanti/tools/smoke_test.py` against it, and publishes the tested
  image to GHCR (`ghcr.io/ghostofgoes/brew/cm-luanti`). It runs on a change to
  `luanti/`, `sim/`, `viz/`, or the full variant's helics.json. A pull request
  builds and tests and publishes nothing.

- The Dry run workflow (`.github/workflows/dry-run.yml`) starts the `ci`, `lite`, and
  `full` variants, and no site of the fleet, with
  `phenix experiment start --dry-run` on the phenix image of the fork, without a VM.
  It runs when `topology/`, `apps/`, or `prek.toml` changes. Run the same script by
  hand with `tests/integration/dry_run.sh` (Docker, about 5 GB of images).

- The Docs workflow (`.github/workflows/docs.yml`) builds the documentation site
  in strict mode on every pull request and every push to `main`. A pull request
  gets the site as an artifact, and `main` deploys it to GitHub Pages.

## Documentation

The pages are Markdown in `docs/`, and `zensical.toml` has the configuration and
the navigation. [docs/development/docs.md](docs/development/docs.md) is the full
guide. The rules that matter most:

- **Change the page with the code.** When a change makes a page wrong, change the
  page in the same pull request, in its own `docs:` commit.
- **Add a line to `CHANGELOG.md`** for each change that a user, an exercise
  author, or a range builder would notice: under the current month, in "Added",
  "Changed", or "Fixed". A refactor that nobody can see needs no line.
- **Never change a command, an address, a number, or a name to fit the prose.**
  They come from the repository. The `cm-docs-check` hook compares the pages
  with the topology and the plant model, and fails on a host, address, VLAN,
  image, tag, or ATT&CK id that the repository does not have. When a page must
  name such a thing (an example, a planned feature), add an entry with a reason
  to `tools/docs/exceptions.toml`. Do not add an entry to hide a mistake.
- **Write in the voice of the site**, which is that of the README:
  - Use contractions, and "should" and "may" where they are true.
  - "I" is Chris. Use it only for an opinion or an honest limit ("I haven't
    booted this"), never in a procedure. List every new "I" sentence in the
    description of the pull request, so that Chris can check that he agrees.
  - Light humor is welcome outside procedures and warnings.
  - Bold marks the one thing on the page that the reader must not miss.
  - Keep sentences short and active. In a step, give the condition before the
    command.
  - The main text does not explain phenix, minimega, VLANs, or the Purdue model.
    A reader who needs that follows a link to `docs/background/`, and a term in
    `tools/docs/includes/glossary.md` gets a tooltip on every page.
  - Write a host, a tag, a file, and a command in code font. Spell product names
    as their projects do: CherryMountain, phenix, minimega, FUXA, OpenPLC,
    ot-sim. The hook fails on another spelling.
- **Every page has front matter** with a `description` of 50 to 160 characters
  (no colon in it, or put it in quotes) and `tags` from the four families (`role`,
  `component`, `zone`, `protocol`) in `tools/docs/check_pages.py`. A new page
  also goes into the navigation in `zensical.toml`.
- **An exercise page follows the template** of the pages in `docs/exercises/`,
  with its ATT&CK for ICS ids in `attack:` of the front matter.
- **Do not edit what the build writes:** the pages in `docs/reference/nodes/`
  (all but `index.md`), `docs/reference/data/`, and the tables that a page
  includes with `--8<--`. They are not in the repository. Change the topology,
  the plant model, or the generator (`tools/docs/gen_reference.py`,
  `tools/docs/gen_pages.py`).
- The site shows parts of four READMEs that stay beside their code
  (`images/README.md`, the two READMEs under `apps/cherrymountain_apps/`, and
  `topology/fuxa/README.md`). `README_SECTIONS` in `tools/docs/gen_pages.py`
  names the headings where each part starts and ends. When you rename one of
  those headings, change it there too.
- **`legacy/` is a record.** Do not edit the documents in it. A comment in the
  code that cites "DESIGN.md" with a section number means `legacy/DESIGN.md`,
  and `docs/development/design-map.md` says which page has that section now.
  The pages in `docs/archive/` keep their original words too.
- **The plan of the fleet keeps its own wording.** `docs/multisite/PLANS.md` and
  `docs/multisite/REGIONS.md` are working documents of the multi-site variant. They
  are pages of the site, but the voice of the site does not apply to them, and the
  fact check skips them, because they name hosts and services that are not built. So
  check each fact in them yourself. Do not rewrite them, and do not renumber their
  sections: a comment that cites "PLANS.md 4.6" means `docs/multisite/PLANS.md`. The
  other pages in `docs/multisite/` follow all the rules here.
- A feature on an open pull request has its page in
  `docs/development/unmerged/`. When its pull request merges, move the page to
  the section where it belongs.
- To build the site, install `tools/docs/requirements.txt` in a virtual
  environment and `pngquant`, and run `make docs` (or
  `python tools/docs/build.py build --strict`). Use the script, not `zensical`:
  the script writes the generated pages and runs the checks first.

## Checks

All checks, the test suites included, are [prek](https://prek.j178.dev/) hooks
in `prek.toml`. CI runs them in the Linux dev container in `.devcontainer/`.
Some hooks need Linux tools (for example, `systemd-analyze`), so run the checks
in the same container.

Do not skip a hook with `SKIP` or `PREK_SKIP` because a tool is missing on
your machine. Run the hook in the dev container.

### Linux and macOS

Docker must be installed. Run these commands from the repository root:

| Task | Command |
|---|---|
| Run all hooks on all files, as CI does | `make container-lint` |
| Run hooks on some files | `make container-run CMD='prek run --files <file> <file>'` |
| Run a different command | `make container-run CMD='<command>'` |
| Start a shell | `make container-shell` |

`make` calls `.devcontainer/run.sh`. You can also call the script directly,
for example `.devcontainer/run.sh prek run --all-files`. The script:

- Pulls the image from GHCR. It builds the image locally only when the pull
  fails, for example on a branch that changes `.devcontainer/Dockerfile`.
- Mounts the checkout at the same path as on the host, so it also works in a
  git worktree.
- Runs the command as your user, so files that a hook changes stay yours.
- Gives the container the capability `NET_ADMIN` in its own network namespace,
  because `nft` does not check a ruleset without it.

Behind a network proxy that inspects TLS, prek cannot download the tools of
some hooks (the error is `invalid peer certificate: UnknownIssuer`). Set
`DEVCONTAINER_CA_FILE` to a PEM file that contains the CA certificates of the
proxy. Get this file from your IT department. Only `run.sh` uses this variable.

### Windows

Windows usually does not have GNU make. Use one of these procedures in
PowerShell. Use a normal clone, not a git worktree, and clone with
`core.autocrlf=false`. CRLF line endings cause hook failures.

With the Dev Containers CLI (Node.js must be installed):

1. Start the container:

   ```powershell
   npx @devcontainers/cli up --workspace-folder .
   ```

2. Run the hooks:

   ```powershell
   npx @devcontainers/cli exec --workspace-folder . prek run --all-files
   ```

With Docker only:

1. Pull the image:

   ```powershell
   docker pull ghcr.io/ghostofgoes/brew/devcontainer:latest
   ```

2. Run the hooks:

   ```powershell
   docker run --rm --cap-add NET_ADMIN -v "${PWD}:/workspace" -w /workspace `
     -v brew-cache-root:/cache `
     -v /var/run/docker.sock:/var/run/docker.sock `
     ghcr.io/ghostofgoes/brew/devcontainer:latest `
     prek run --all-files
   ```

The `latest` image is built from the `.devcontainer/Dockerfile` of the `main`
branch. If the pull fails, or if your branch changes the Dockerfile, build the
image first with `docker build -t <name> .devcontainer`, and then use `<name>`
in place of the GHCR image name.

In VS Code, the Dev Containers extension also opens the repository in the
container (command "Dev Containers: Reopen in Container").

## Dev container

- `.devcontainer/Dockerfile` contains every pinned tool version. The apt packages
  of Ubuntu are not pinned: they are those of the day of the build. The Docker CLI
  comes from Docker's own repository and is pinned.
  `PREK_VERSION` must be at least `minimum_prek_version` in `prek.toml`.
- The image tag is a hash of the Dockerfile. The "Dev container" workflow
  publishes the image when the Dockerfile changes on `main`.
- When a hook needs a new system tool, add the tool to the Dockerfile. Do not
  install it in a workflow step.
- In CI a skipped test fails (`tools/ci/no_skips.py`). When a test needs a new tool,
  add the tool to the Dockerfile. When it needs a new Python package, add the package
  to the `additional_dependencies` of its hook and of the `ty` hook, which checks the types.
