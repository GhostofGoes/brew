"""What the app's SQL and the vendor's put into Guacamole's database (DESIGN.md 13).

Both write PostgreSQL's dialect. SQLite reads it too, with three functions and one
statement put in other words, so these tests ask the database who may do what, and
need no container. (On PostgreSQL 17 with Guacamole's own schema, the same SQL gave the
same rows.)"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from cherrymountain_apps.cherrymountain import render
from cherrymountain_apps.cherrymountain.metadata import GuacamoleHost
from cherrymountain_apps.cherrymountain.render import Context
from cherrymountain_apps.cherrymountain.tests.conftest import ROOT
from cherrymountain_apps.cherrymountain.tests.test_full import (  # noqa: F401 - fixtures
    ctx,
    env,
    full,
)

VENDOR_SQL: Path = ROOT / "phenix-injects" / "guacamole" / "cm_vendor_sql.py"
#: The tables and columns of Guacamole 1.6.0's schema that the two files use, with the
#: keys that their ON CONFLICT clauses name.
SCHEMA: str = """
CREATE TABLE guacamole_entity (entity_id INTEGER PRIMARY KEY, name NOT NULL, type NOT NULL, UNIQUE (type, name));
CREATE TABLE guacamole_user (user_id INTEGER PRIMARY KEY, entity_id UNIQUE NOT NULL REFERENCES guacamole_entity ON DELETE CASCADE,
  password_hash NOT NULL, password_salt, password_date NOT NULL);
CREATE TABLE guacamole_user_attribute (user_id REFERENCES guacamole_user ON DELETE CASCADE, attribute_name, attribute_value NOT NULL,
  PRIMARY KEY (user_id, attribute_name));
CREATE TABLE guacamole_system_permission (entity_id REFERENCES guacamole_entity ON DELETE CASCADE, permission, PRIMARY KEY (entity_id, permission));
CREATE TABLE guacamole_connection (connection_id INTEGER PRIMARY KEY, connection_name NOT NULL, parent_id, protocol NOT NULL,
  UNIQUE (connection_name, parent_id));
CREATE TABLE guacamole_connection_parameter (connection_id REFERENCES guacamole_connection ON DELETE CASCADE, parameter_name, parameter_value NOT NULL,
  PRIMARY KEY (connection_id, parameter_name));
CREATE TABLE guacamole_connection_permission (entity_id REFERENCES guacamole_entity ON DELETE CASCADE,
  connection_id REFERENCES guacamole_connection ON DELETE CASCADE, permission, PRIMARY KEY (entity_id, connection_id, permission));
INSERT INTO guacamole_entity (name, type) VALUES ('ridgeline-tech', 'USER');
"""


def must(ok: int, message: str) -> None:
    if not ok:
        raise ValueError(message)


def guacamole(**settings: object) -> GuacamoleHost:
    return GuacamoleHost.model_validate({"type": "guacamole", **settings}, strict=True)


def vendor_env(ctx: Context) -> Path:  # noqa: F811
    ctx.nodes["dmz-jump"]["injections"] = [
        {"src": "guacamole/ridgeline.env", "dst": render.VENDOR_ENV}
    ]
    return Path(render.render_vendor(ctx)["dmz-jump"][0].src)


def started(ctx: Context, host: GuacamoleHost) -> sqlite3.Connection:  # noqa: F811
    """The database of an earlier version after two starts of cm-guacamole.service."""
    db = sqlite3.connect(":memory:")
    db.create_function("decode", 2, lambda text, _hex: bytes.fromhex(text))
    db.create_function("now", 0, lambda: "today")
    db.create_function("must", 2, must)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    (app_sql,) = (
        Path(i.src).read_text()
        for i in render.render_guacamole(ctx, "dmz-jump", host)
        if i.dst.endswith(".sql")
    )
    for _ in range(2):
        vendor_sql = subprocess.run(
            [sys.executable, "-I", str(VENDOR_SQL), "--env", str(vendor_env(ctx))],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for sql in (app_sql, vendor_sql):
            db.executescript(
                re.sub(
                    r"DO \$\$ BEGIN\s+IF NOT (EXISTS .*?) THEN\s+RAISE EXCEPTION ('.*?');\s+END IF;\s+END \$\$;",
                    r"SELECT must(\1, \2);",
                    sql,
                    flags=re.DOTALL,
                )
            )
    return db


def test_each_technician_gets_an_own_way_in_and_nobody_elses(ctx: Context) -> None:  # noqa: F811
    """A session has to name a person. With a permission on a colleague's connection, or
    a password that is stored in the app's own, one account opens a session as another.
    A TOTP key that is not confirmed is shown to the first who knows the password."""
    connections = [
        {"name": name, "protocol": name[4:], "hostname": "ews", "username": "ridgeline"}
        for name in ("ews-rdp", "ews-ssh")
    ]
    db = started(ctx, guacamole(connections=connections))
    roster = render.vendor_roster(ctx)
    assert len(roster) == 2
    own = {(t["user"], f"{c}-{t['user']}") for t in roster for c in ("ews-rdp", "ews-ssh")}

    readers = db.execute("""SELECT name, connection_name, permission FROM guacamole_connection_permission
        JOIN guacamole_entity USING (entity_id) JOIN guacamole_connection USING (connection_id)""")
    assert set(readers) == {
        (user, connection, "READ")
        for user, connection in own | {("cmadmin", "ews-rdp"), ("cmadmin", "ews-ssh")}
    }
    logins = db.execute("""SELECT connection_name, parameter_name, parameter_value FROM guacamole_connection_parameter
        JOIN guacamole_connection USING (connection_id) WHERE parameter_name IN ('username', 'password')""")
    assert set(logins) == {
        (f"{c}-{t['user']}", key, value)
        for t in roster
        for c in ("ews-rdp", "ews-ssh")
        for key, value in (("username", t["user"]), ("password", t["ews"]))
    }
    keys = db.execute("""SELECT name, attribute_name, attribute_value FROM guacamole_user_attribute
        JOIN guacamole_user USING (user_id) JOIN guacamole_entity USING (entity_id)""")
    assert set(keys) == {
        (t["user"], f"guac-totp-key-{key}", value)
        for t in roster
        for key, value in (("secret", t["totp"]), ("confirmed", "true"))
    }
    passwords = {t["user"]: t["guac"] for t in roster}
    passwords["cmadmin"] = ctx.creds.guacamole_password.get_secret_value()
    users = {
        name: (digest, salt)
        for name, digest, salt in db.execute("""SELECT name, password_hash, password_salt FROM guacamole_entity
            LEFT JOIN guacamole_user USING (entity_id)""")
    }
    assert set(users) == set(passwords), "the shared ridgeline-tech is gone"
    for name, (digest, salt) in users.items():
        assert digest == hashlib.sha256((passwords[name] + salt.hex().upper()).encode()).digest(), name
    assert db.execute("SELECT name, permission FROM guacamole_system_permission JOIN guacamole_entity USING (entity_id)").fetchall() == [
        ("cmadmin", "ADMINISTER")
    ]


def test_the_start_fails_when_the_app_made_no_connection(ctx: Context) -> None:  # noqa: F811
    """The copies would otherwise add no row, and the technicians sign in to an empty page."""
    with pytest.raises(sqlite3.OperationalError, match="user-defined function"):
        started(ctx, guacamole(connections=[]))


@pytest.mark.parametrize("on", [True, False])
def test_mfa_and_recording_follow_the_metadata(ctx: Context, on: bool) -> None:  # noqa: F811
    """guacd records only the connections that say so, and only a path under
    HISTORY_PATH is in the directory that Wazuh watches (tests/soc/test_jump_host.py)."""
    host = guacamole(totp=on, recording=on)
    (settings,) = (
        Path(i.src)
        for i in render.render_guacamole(ctx, "dmz-jump", host)
        if i.dst == "/etc/default/cm-guacamole"
    )
    assert env(settings) == dict.fromkeys(("GUAC_RECORDING", "TOTP_ENABLED"), str(on).lower())
    paths = started(ctx, host).execute("""SELECT parameter_value FROM guacamole_connection
        LEFT JOIN guacamole_connection_parameter p USING (connection_id) WHERE parameter_name = 'recording-path'""")
    # The app's two connections, and both of each of the two technicians.
    assert paths.fetchall() == [("${HISTORY_PATH}/${HISTORY_UUID}",)] * (6 if on else 0)
