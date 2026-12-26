"""tools/ci/select_images.py: which images a run of the Images workflow builds.

The rules are tested as plain functions, the comparison of two commits against
a small git repository, and the command line as the workflow calls it. The
last tests read the real workflow, so that its triggers and the script do not
drift apart.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
SCRIPT: Path = ROOT / "tools" / "ci" / "select_images.py"
sys.path.insert(0, str(SCRIPT.parent))

import select_images as si  # noqa: E402

CONFIGS: list[str] = ["cm-desktop", "cm-sim", "cm-svc"]
EVERYTHING: list[str] = [*CONFIGS, "vyos"]
ZERO_SHA: str = "0" * 40


# --- select: the images of a run -------------------------------------------


def test_manual_run_without_names_builds_everything() -> None:
    assert si.select("workflow_dispatch", "", CONFIGS, changed=None) == EVERYTHING


def test_manual_run_builds_the_named_images_in_the_given_order() -> None:
    assert si.select("workflow_dispatch", "vyos  cm-sim\n", CONFIGS, changed=None) == ["vyos", "cm-sim"]


def test_cm_svc_protonuke_is_built_by_the_cm_svc_job() -> None:
    assert si.select("workflow_dispatch", "cm-svc-protonuke cm-svc", CONFIGS, changed=None) == ["cm-svc"]


def test_an_unknown_name_is_an_error() -> None:
    with pytest.raises(si.SelectionError, match="unknown image 'cm-nope'"):
        si.select("workflow_dispatch", "cm-sim cm-nope", CONFIGS, changed=None)


def test_a_scheduled_run_builds_everything() -> None:
    assert si.select("schedule", "", CONFIGS, changed=None) == EVERYTHING


def test_a_push_builds_the_configs_that_it_changed() -> None:
    changed = ["images/cm-svc.yml", "images/cm-desktop.yml", "images/README.md"]
    assert si.select("push", "", CONFIGS, changed) == ["cm-desktop", "cm-svc"]


def test_a_push_that_changes_the_workflow_builds_everything() -> None:
    assert si.select("push", "", CONFIGS, [si.WORKFLOW, "images/cm-sim.yml"]) == EVERYTHING


def test_a_push_without_a_usable_base_builds_everything() -> None:
    assert si.select("push", "", CONFIGS, changed=None) == EVERYTHING


@pytest.mark.parametrize("path", [si.SCRIPT, f"{si.ACTION_DIR}action.yml", si.VYOS_SCRIPT])
def test_a_push_that_changes_only_the_ci_code_builds_nothing(path: str) -> None:
    assert si.select("push", "", CONFIGS, [path]) == []


def test_a_push_ignores_a_config_that_was_deleted() -> None:
    assert si.select("push", "", CONFIGS, ["images/cm-gone.yml"]) == []


@pytest.mark.parametrize("path", [si.WORKFLOW, si.SCRIPT, f"{si.ACTION_DIR}action.yml"])
def test_a_pull_request_that_changes_the_ci_code_builds_the_smoke_image(path: str) -> None:
    assert si.select("pull_request", "", CONFIGS, [path]) == [si.SMOKE_IMAGE]


def test_a_pull_request_that_changes_the_script_of_vyos_builds_vyos() -> None:
    assert si.select("pull_request", "", CONFIGS, [si.VYOS_SCRIPT]) == ["vyos"]


def test_a_pull_request_builds_the_smoke_image_one_time() -> None:
    changed = [si.WORKFLOW, "images/cm-svc.yml", "images/cm-sim.yml"]
    assert si.select("pull_request", "", CONFIGS, changed) == ["cm-svc", "cm-sim"]


def test_a_pull_request_without_a_usable_base_builds_the_smoke_image() -> None:
    assert si.select("pull_request", "", CONFIGS, changed=None) == [si.SMOKE_IMAGE]


def test_the_input_of_a_manual_run_is_ignored_for_other_events() -> None:
    assert si.select("push", "cm-sim", CONFIGS, ["images/cm-svc.yml"]) == ["cm-svc"]


# --- publish and tags --------------------------------------------------------


@pytest.mark.parametrize(
    ("event", "expected"),
    [("push", True), ("schedule", True), ("workflow_dispatch", True), ("pull_request", False)],
)
def test_only_a_pull_request_does_not_publish(event: str, expected: bool) -> None:
    assert si.publishes(event) is expected


def test_main_gets_the_commit_the_branch_and_latest() -> None:
    assert si.tags("0123456789abcdef", "refs/heads/main", "main", publish=True) == ["0123456", "main", "latest"]


def test_another_branch_gets_the_commit_and_its_own_name() -> None:
    tags = si.tags("0123456789abcdef", "refs/heads/feat-multisite", "feat-multisite", publish=True)
    assert tags == ["0123456", "feat-multisite"]


def test_characters_that_a_tag_cannot_have_become_hyphens() -> None:
    assert si.tags("0123456789abcdef", "refs/heads/fix/a+b", "fix/a+b", publish=True) == ["0123456", "fix-a-b"]


@pytest.mark.parametrize(
    ("ref", "name"),
    [
        ("refs/heads/latest", "latest"),  # would move the tag of main's newest build
        ("refs/tags/main", "main"),  # a tag named main is not the main branch
        ("refs/heads/.hidden", ".hidden"),  # a registry tag cannot start with a dot
        ("refs/heads/-x", "-x"),
        ("refs/heads/" + "a" * 129, "a" * 129),  # longer than a registry tag
    ],
)
def test_a_ref_that_must_not_publish_is_an_error(ref: str, name: str) -> None:
    with pytest.raises(si.SelectionError, match="cannot publish from the ref"):
        si.tags("0123456789abcdef", ref, name, publish=True)


def test_a_run_that_does_not_publish_accepts_any_ref_name() -> None:
    assert si.tags("0123456789abcdef", "refs/pull/3/merge", "3/merge", publish=False) == ["0123456", "3-merge"]
    assert si.tags("0123456789abcdef", "refs/heads/latest", "latest", publish=False) == ["0123456", "latest"]


# --- changed_paths: two commits of a real repository -------------------------


def git(repo: Path, *args: str) -> str:
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(repo),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    done = subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def commit(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository with three configs, the workflow, and the script.

    git gives a hook GIT_DIR in a commit of a linked worktree, and the script would
    then compare two commits of this repository.
    """
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    git(tmp_path, "init", "-q", "-b", "main")
    commit(
        tmp_path,
        {
            "images/cm-desktop.yml": "a\n",
            "images/cm-sim.yml": "a\n",
            "images/cm-svc.yml": "a\n",
            "images/README.md": "a\n",
            si.WORKFLOW: "a\n",
            si.SCRIPT: "a\n",
            f"{si.ACTION_DIR}action.yml": "a\n",
            si.VYOS_SCRIPT: "a\n",
            "README.md": "a\n",
        },
        "first",
    )
    return tmp_path


def test_changed_paths_names_only_the_paths_that_select_the_images(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    head = commit(
        repo,
        {
            "images/cm-sim.yml": "b\n",
            "README.md": "b\n",
            si.SCRIPT: "b\n",
            f"{si.ACTION_DIR}action.yml": "b\n",
            si.VYOS_SCRIPT: "b\n",
            "images/README.md": "b\n",
        },
        "second",
    )
    changed = si.changed_paths(base, head, repo)
    assert changed is not None
    assert sorted(changed) == sorted(
        ["images/README.md", "images/cm-sim.yml", si.SCRIPT, f"{si.ACTION_DIR}action.yml", si.VYOS_SCRIPT]
    )


def test_changed_paths_is_empty_when_nothing_relevant_changed(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, {"README.md": "b\n"}, "second")
    assert si.changed_paths(base, head, repo) == []


@pytest.mark.parametrize("base", ["", ZERO_SHA, "f" * 40, "not-a-commit"])
def test_changed_paths_is_none_without_a_usable_base(repo: Path, base: str) -> None:
    assert si.changed_paths(base, git(repo, "rev-parse", "HEAD"), repo) is None


def test_changed_paths_does_not_take_the_base_as_an_option(repo: Path) -> None:
    head = git(repo, "rev-parse", "HEAD")
    assert si.changed_paths("--output=" + str(repo / "written"), head, repo) is None
    assert not (repo / "written").exists()


def test_config_names_are_the_cm_configs_in_order(repo: Path) -> None:
    (repo / si.CONFIG_DIR / "other.yml").write_text("a\n")
    assert si.config_names(repo / si.CONFIG_DIR) == ["cm-desktop", "cm-sim", "cm-svc"]


# --- the command line, as the workflow calls it ------------------------------


def run_script(repo: Path, tmp_path: Path, **env: str) -> tuple[subprocess.CompletedProcess[str], dict[str, str]]:
    output = tmp_path / "github-output"
    output.write_text("")
    full_env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GITHUB_OUTPUT": str(output),
        "GITHUB_SHA": git(repo, "rev-parse", "HEAD"),
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REF_NAME": "main",
        **env,
    }
    done = subprocess.run([sys.executable, str(SCRIPT)], cwd=repo, env=full_env, capture_output=True, text=True)
    outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
    return done, outputs


def test_a_push_to_main_writes_the_three_outputs(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, {"images/cm-svc.yml": "b\n"}, "second")
    done, outputs = run_script(repo, tmp_path_factory.mktemp("out"), GITHUB_EVENT_NAME="push", BASE=base)
    assert done.returncode == 0, done.stderr
    assert outputs == {"images": '["cm-svc"]', "publish": "true", "tags": f"{head[:7]} main latest"}
    # The same lines are in the log of the step.
    assert done.stdout.splitlines() == [f"{key}={value}" for key, value in outputs.items()]


def test_a_scheduled_run_selects_every_config_and_vyos(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    done, outputs = run_script(repo, tmp_path_factory.mktemp("out"), GITHUB_EVENT_NAME="schedule")
    assert done.returncode == 0, done.stderr
    assert json.loads(outputs["images"]) == ["cm-desktop", "cm-sim", "cm-svc", "vyos"]
    assert outputs["publish"] == "true"
    assert outputs["tags"].endswith(" main latest")


def test_a_pull_request_does_not_publish(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, {si.WORKFLOW: "b\n"}, "second")
    done, outputs = run_script(
        repo,
        tmp_path_factory.mktemp("out"),
        GITHUB_EVENT_NAME="pull_request",
        GITHUB_REF="refs/pull/7/merge",
        GITHUB_REF_NAME="7/merge",
        BASE=base,
    )
    assert done.returncode == 0, done.stderr
    assert outputs["images"] == '["cm-svc"]'
    assert outputs["publish"] == "false"


def test_an_error_fails_the_step_and_writes_no_output(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    done, outputs = run_script(
        repo, tmp_path_factory.mktemp("out"), GITHUB_EVENT_NAME="workflow_dispatch", IMAGES="cm-nope"
    )
    assert done.returncode == 1
    assert "::error::unknown image 'cm-nope'" in done.stderr
    assert outputs == {}
    assert done.stdout == ""


def test_a_run_outside_actions_only_prints(repo: Path, tmp_path: Path) -> None:
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_SHA": "0123456789abcdef",
        "GITHUB_REF": "refs/heads/x",
        "GITHUB_REF_NAME": "x",
        "IMAGES": "cm-sim",
    }
    done = subprocess.run([sys.executable, str(SCRIPT)], cwd=repo, env=env, capture_output=True, text=True, check=True)
    assert done.stdout.splitlines() == ['images=["cm-sim"]', "publish=true", "tags=0123456 x"]


# --- the real repository -----------------------------------------------------


def test_the_smoke_image_is_a_real_config() -> None:
    assert si.SMOKE_IMAGE in si.config_names(ROOT / si.CONFIG_DIR)


def test_the_script_and_the_workflow_are_where_the_script_says() -> None:
    assert (ROOT / si.SCRIPT).samefile(SCRIPT)
    assert (ROOT / si.WORKFLOW).is_file()
    assert (ROOT / si.ACTION_DIR / "action.yml").is_file()
    assert (ROOT / si.VYOS_SCRIPT).is_file()


def test_the_workflow_runs_this_script_and_checks_it_out() -> None:
    workflow = (ROOT / si.WORKFLOW).read_text()
    assert f"python3 {si.SCRIPT}" in workflow
    # The Plan job has a sparse checkout: without these two paths the script
    # or the configs are not there.
    sparse = workflow.split("sparse-checkout: |", 1)[1].split("persist-credentials", 1)[0].split()
    assert "tools/ci" in sparse
    assert si.CONFIG_DIR in sparse


def test_the_triggers_of_the_workflow_cover_the_paths_of_the_script() -> None:
    workflow = (ROOT / si.WORKFLOW).read_text()
    push, pull_request = workflow.split("\n  pull_request:\n", 1)
    pull_request = pull_request.split("\n  workflow_dispatch:\n", 1)[0]
    push = push.split("\n  push:\n", 1)[1]
    for trigger in (push, pull_request):
        assert f"- '{si.CONFIG_DIR}/cm-*.yml'" in trigger
        assert f"- '{si.WORKFLOW}'" in trigger
    # A change to the rest of the CI code gets its build on the pull request. On a
    # push it selects nothing, so the push trigger leaves it out.
    for path in (si.SCRIPT, f"{si.ACTION_DIR}**", si.VYOS_SCRIPT):
        assert f"- '{path}'" in pull_request
        assert f"- '{path}'" not in push
