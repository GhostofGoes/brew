"""The rules of the services that take a secret (metadata.SECRET_RULES), and the
file that carries one to a VM. The Wazuh and Malcolm rules are in
test_console_passwords.py."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from cherrymountain_apps.cherrymountain import render
from cherrymountain_apps.cherrymountain.metadata import (
    VENDOR_PASSWORD,
    VENDOR_TOTP,
    Secrets,
)
from cherrymountain_apps.cherrymountain.tests.conftest import RunApp

VENDOR_SQL: Path = (
    Path(__file__).resolve().parents[4]
    / "topology"
    / "phenix-injects"
    / "guacamole"
    / "cm_vendor_sql.py"
)


@pytest.mark.parametrize(
    ("key", "good", "bad"),
    [
        ("influxPassword", ["8letters", "x" * 72], ["short-1", "x" * 73]),
        ("vendorGuacPassword", ["8letters", "x" * 128], ["short-1", "x" * 129, "with~tilde"]),
        ("vendorEwsPassword", ["8letters", "x" * 128], ["short-1", "x" * 129, "with~tilde"]),
        ("vendorTotpSecret", ["A2" * 8, "Z7" * 32], ["not-base32-1", "a2" * 8, "A2" * 7, "A2" * 33]),
    ],
)
def test_a_value_its_service_refuses_is_refused_at_configure(
    key: str, good: list[str], bad: list[str]
) -> None:
    for value in good:
        assert Secrets.model_validate({key: value}).model_dump(exclude_none=True)
    for value in bad:
        with pytest.raises(ValidationError) as ex:
            Secrets.model_validate({key: value})
        # The app's report has the location and the message only
        # (test_the_app_reports_a_bad_password_without_echoing_it).
        (error,) = ex.value.errors()
        assert error["loc"] == (key,)
        assert value not in error["msg"]


def test_the_vendor_rules_are_the_ones_of_the_script_on_the_vm() -> None:
    patterns = dict(
        re.findall(
            r'^(Password|Base32) = .*pattern=r"([^"]+)"', VENDOR_SQL.read_text(), re.MULTILINE
        )
    )
    assert patterns == {"Password": VENDOR_PASSWORD.pattern, "Base32": VENDOR_TOTP.pattern}


@pytest.mark.parametrize(
    ("key", "value"), [("influx_password", "tiny"), ("vendor_totp_secret", "not-base32-1")]
)
def test_a_stored_value_that_breaks_the_rule_is_refused(
    run_app: RunApp, experiment: dict[str, Any], key: str, value: str
) -> None:
    path: Path = run_app("pre-start").out_dir / "secrets.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {key: value}))
    with pytest.raises(ValidationError) as ex:
        run_app("pre-start", exp=experiment)
    assert f"{key} in secrets.json" in str(ex.value)
    assert value not in str(ex.value)


def test_a_shell_and_systemd_read_the_same_value(tmp_path: Path) -> None:
    """Scripts source the env files that systemd also reads, and systemd expands
    nothing. The shell expands a tilde at the start of a value and after a
    colon."""
    values: dict[str, str | int] = {
        "TILDE": "pw:~",
        "HOME_OF": "~root",
        "SPACE": "a b:~",
        "ALL": "aZ09._~@%+=:,-",
        "PLAIN": "a:b=c,d",
    }
    path = tmp_path / "test.env"
    path.write_text(render.env_file(values))
    for name, value in values.items():
        shell = subprocess.run(
            ["bash", "-c", f'. "$1"; printf %s "${name}"', "bash", str(path)],
            capture_output=True,
            text=True,
            check=True,
        )
        assert shell.stdout == value
    assert Secrets.model_validate({"fuxaPassword": values["ALL"]}).fuxa_password
    # cm_vendor_sql.py and cm_vendor_session.py do not remove quotes.
    assert "PLAIN=a:b=c,d" in path.read_text().splitlines()
