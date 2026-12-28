#!/usr/bin/env python3
"""Select the images that a run of the Images workflow builds.

The Plan job of ``.github/workflows/images.yml`` runs this script from the
repository root. It prints three outputs and appends them to the file that
``GITHUB_OUTPUT`` names:

* ``images``: a JSON list of the build jobs to run. A name is an image config
  in ``images/`` (``cm-sim``) or ``vyos``.
* ``publish``: ``true`` or ``false``.
* ``tags``: the registry tags of the run, separated by spaces.

Which images a run builds depends on its event:

* A manual run (``workflow_dispatch``) builds the images that the ``IMAGES``
  variable names, or every image when it is empty.
* A scheduled run builds every image.
* A push builds the configs that it changed, or every image when it changed
  the workflow file.
* A pull request builds the configs that it changed. When it changed the
  workflow file, this script, or the action that sets up the builds, it also
  builds one small image as a test. When it changed the script that builds
  VyOS, it builds VyOS.

Only a pull request does not publish. The script reads ``GITHUB_EVENT_NAME``,
``GITHUB_SHA``, ``GITHUB_REF``, ``GITHUB_REF_NAME``, ``IMAGES`` (the input of
a manual run), and ``BASE`` (the commit before the push, or the base of the
pull request). It uses only the standard library, because the job has no
install step.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

#: The directory of the image configs. A config is a file ``cm-<name>.yml``.
CONFIG_DIR: str = "images"
#: The workflow that calls this script. A change to it rebuilds every image.
WORKFLOW: str = ".github/workflows/images.yml"
#: This script.
SCRIPT: str = "tools/ci/select_images.py"
#: The action that sets up phenix and minimega for each build job.
ACTION_DIR: str = ".github/actions/cm-lab/"
#: The image that the images repository's script builds. It has no config.
VYOS: str = "vyos"
#: The wrapper of that script, which only the job of VyOS runs.
VYOS_SCRIPT: str = "spikes/ci/build_image.sh"
#: A small image that a pull request builds to test a change to the CI code.
SMOKE_IMAGE: str = "cm-svc"
#: Images that the job of a different image builds: the cm-svc job also
#: publishes its copy with protonuke.
BUILT_BY: dict[str, str] = {"cm-svc-protonuke": "cm-svc"}
#: Only the main branch moves these tags.
MAIN_REF: str = "refs/heads/main"
MAIN_TAGS: tuple[str, ...] = ("main", "latest")

#: What a tag of an OCI registry may be.
_TAG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_COMMIT = re.compile(r"[0-9a-f]{40}")


class SelectionError(Exception):
    """The run cannot continue. The message is for the log of the job."""


def config_names(directory: Path) -> list[str]:
    """The names of the image configs in a directory, in order."""
    return sorted(path.stem for path in directory.glob("cm-*.yml"))


def changed_paths(base: str, head: str, repo: Path) -> list[str] | None:
    """The paths that select images and differ between two commits.

    The result is ``None`` when the comparison is not possible: the first push
    of a branch has no commit before it, and a forced push can name a commit
    that is no longer in the repository.
    """
    if not _COMMIT.fullmatch(base) or set(base) == {"0"}:
        return None
    done = subprocess.run(
        ["git", "diff", "--name-only", base, head, "--", CONFIG_DIR, WORKFLOW, SCRIPT, ACTION_DIR, VYOS_SCRIPT],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        return None
    return done.stdout.splitlines()


def select(event: str, requested: str, configs: list[str], changed: list[str] | None) -> list[str]:
    """The build jobs of a run, without duplicates.

    ``requested`` is the input of a manual run. ``changed`` is the result of
    :func:`changed_paths`; ``None`` counts as a change to the workflow file.
    """
    everything = [*configs, VYOS]
    if event == "workflow_dispatch":
        want = requested.split() or everything
    elif event == "schedule":
        want = everything
    else:
        if changed is None:
            changed = [WORKFLOW]
        want = []
        if event == "pull_request":
            if any(path in (WORKFLOW, SCRIPT) or path.startswith(ACTION_DIR) for path in changed):
                want.append(SMOKE_IMAGE)
            if VYOS_SCRIPT in changed:
                want.append(VYOS)
        elif WORKFLOW in changed:
            want.extend(everything)
        want.extend(name for name in configs if f"{CONFIG_DIR}/{name}.yml" in changed)

    images: list[str] = []
    for name in want:
        name = BUILT_BY.get(name, name)
        if name not in everything:
            raise SelectionError(f"unknown image '{name}'")
        if name not in images:
            images.append(name)
    return images


def publishes(event: str) -> bool:
    """A pull request builds its images and publishes nothing."""
    return event != "pull_request"


def tags(sha: str, ref: str, ref_name: str, *, publish: bool) -> list[str]:
    """The registry tags of a run: its commit, its ref, and ``latest`` on main."""
    ref_tag = re.sub(r"[^A-Za-z0-9_.-]", "-", ref_name)
    result = [sha[:7], ref_tag]
    if ref == MAIN_REF:
        result.append("latest")
    elif publish and (ref_tag in MAIN_TAGS or not _TAG.fullmatch(ref_tag)):
        raise SelectionError(
            f"cannot publish from the ref '{ref_name}': '{ref_tag}' is not a tag that this ref may write"
        )
    return result


def main() -> int:
    env = os.environ
    event = env.get("GITHUB_EVENT_NAME", "")
    sha = env.get("GITHUB_SHA", "")
    repo = Path.cwd()
    try:
        changed = None
        if event in ("push", "pull_request"):
            changed = changed_paths(env.get("BASE", ""), sha, repo)
        images = select(event, env.get("IMAGES", ""), config_names(repo / CONFIG_DIR), changed)
        publish = publishes(event)
        run_tags = tags(sha, env.get("GITHUB_REF", ""), env.get("GITHUB_REF_NAME", ""), publish=publish)
    except SelectionError as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    lines = [
        f"images={json.dumps(images, separators=(',', ':'))}",
        f"publish={'true' if publish else 'false'}",
        f"tags={' '.join(run_tags)}",
    ]
    text = "\n".join(lines) + "\n"
    output = env.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
