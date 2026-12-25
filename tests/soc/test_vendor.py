"""The vendor path on the endpoints: TOTP, the Guacamole protocol, the EWS tool (DESIGN.md 13)."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import struct
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

# First: soc_paths puts the directories of the injected scripts on sys.path.
from soc_paths import INJECTS, repo  # noqa: F401 (the fixtures are used by name)
from test_boot_scripts import calls, run_with

import cm_plc_tool
import cm_vendor_session
import cm_vendor_sql
import pytest

RIDGELINE: Path = INJECTS / "guacamole/ridgeline.env"

#: What the user guide says its Modbus examples for the EWS read and write.
MODBUS_EXAMPLES: dict[tuple[str, str, int], str] = {
    ("10.20.10.12", "input", 101): "CEL.FV101.TT01.PV",
    ("10.20.10.12", "holding", 114): "CEL.BBT201.TT01.SP",
}


def test_totp_matches_the_rfc_6238_vector() -> None:
    # RFC 6238 appendix B: the SHA-1 secret "12345678901234567890", time 59, 8 digits -> 94287082.
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert cm_vendor_session.totp(secret, 59, digits=8) == "94287082"
    assert cm_vendor_session.totp(secret, 59) == "287082"
    assert cm_vendor_session.totp(secret, 1111111109, digits=8) == "07081804"


def test_totp_changes_every_thirty_seconds() -> None:
    secret = cm_vendor_session.Vendor.from_file(RIDGELINE).VENDOR_TOTP_SECRET
    assert cm_vendor_session.totp(secret, 3000) == cm_vendor_session.totp(secret, 3029)
    assert cm_vendor_session.totp(secret, 3029) != cm_vendor_session.totp(secret, 3030)


def test_totp_flag_prints_the_account_and_the_current_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A person who signs in to Guacamole by hand needs the code of the enrolled key."""
    monkeypatch.setattr(cm_vendor_session.time, "time", lambda: 3010.0)
    assert cm_vendor_session.main(["--totp", "--env", str(RIDGELINE)]) == 0
    vendor = cm_vendor_session.Vendor.from_file(RIDGELINE)
    code = cm_vendor_session.totp(vendor.VENDOR_TOTP_SECRET, 3010.0)
    assert capsys.readouterr().out == f"{vendor.VENDOR_GUAC_USER} {code} (valid for 20 s)\n"


def test_instruction_round_trip() -> None:
    text = cm_vendor_session.encode_instruction("mouse", "100", "120", "0")
    assert text == "5.mouse,3.100,3.120,1.0;"
    assert cm_vendor_session.decode_instructions(text) == [["mouse", "100", "120", "0"]]


def test_the_tunnel_id_is_an_instruction_with_an_empty_opcode() -> None:
    stream = "0.,36.52871880-4953-3c46-9b3a-a2ed9b9cbc89;4.sync,8.13276008,1.0;3.end,1.1;"
    parsed = cm_vendor_session.decode_instructions(stream)
    assert parsed[0] == ["", "52871880-4953-3c46-9b3a-a2ed9b9cbc89"]
    assert parsed[1] == ["sync", "13276008", "0"]
    assert parsed[2] == ["end", "1"]


def test_an_incomplete_tail_is_ignored() -> None:
    assert cm_vendor_session.decode_instructions("4.sync,8.1327") == []


def test_length_counts_characters_not_bytes() -> None:
    assert cm_vendor_session.decode_instructions("4.test,2.é!;") == [["test", "é!"]]


class FakeSocket:
    """Stands in for the TLS socket: what a client sends is what a server would read."""

    def __init__(self) -> None:
        self.sent: bytes = b""

    def sendall(self, data: bytes) -> None:
        self.sent += data


def test_client_frames_are_masked_and_decode_back() -> None:
    client = object.__new__(cm_vendor_session.WebSocket)
    client.sock = FakeSocket()  # type: ignore[assignment]
    client.buffer = b""
    message = encode = cm_vendor_session.encode_instruction("sync", "13276008").encode()
    client.send(0x1, message)
    frame = client.sock.sent  # type: ignore[attr-defined]
    assert frame[0] == 0x81  # FIN and text
    assert frame[1] & 0x80, "client frames must be masked"
    server = object.__new__(cm_vendor_session.WebSocket)
    server.buffer = frame
    assert server.receive() == (0x1, encode)


def test_a_long_frame_uses_the_extended_length() -> None:
    client = object.__new__(cm_vendor_session.WebSocket)
    client.sock = FakeSocket()  # type: ignore[assignment]
    client.buffer = b""
    client.send(0x1, b"x" * 70000)
    frame = client.sock.sent  # type: ignore[attr-defined]
    assert frame[1] & 0x7F == 127
    assert struct.unpack(">Q", frame[2:10])[0] == 70000


def test_vendor_credentials_agree_across_the_three_consumers() -> None:
    """ridgeline.env is injected into dmz-jump, ews, and vendor-ws; each reads what it needs from it."""
    sql_view = cm_vendor_sql.Vendor.from_file(RIDGELINE)
    laptop_view = cm_vendor_session.Vendor.from_file(RIDGELINE)
    assert sql_view.VENDOR_GUAC_USER == laptop_view.VENDOR_GUAC_USER
    assert sql_view.VENDOR_GUAC_PASSWORD == laptop_view.VENDOR_GUAC_PASSWORD
    assert sql_view.VENDOR_TOTP_SECRET == laptop_view.VENDOR_TOTP_SECRET
    hook = (INJECTS / "ews/70-ews-vendor.sh").read_text()
    assert "VENDOR_EWS_USER" in hook and "VENDOR_EWS_PASSWORD" in hook
    # Named accounts (DESIGN.md 13): the Wazuh rules 100400 to 100402 match the prefix.
    assert sql_view.VENDOR_EWS_USER == sql_view.VENDOR_GUAC_USER == "ridgeline-akim"
    assert "VENDOR_TECH_COUNT" in hook and "VENDOR_TECH${n}_USER" in hook


def test_technicians_can_read_the_plc_credential() -> None:
    """cm_plc_tool.py reads /etc/default/cm-ews, which the app injects root-only. The
    EWS hook gives it to the technicians' group, so the tool runs as the person
    and its events name them (DESIGN.md 13)."""
    hook = (INJECTS / "ews/70-ews-vendor.sh").read_text()
    assert 'usermod --append --groups "$ENGINEERS" -- "$user"' in hook
    assert 'chgrp -- "$ENGINEERS" "$PLC_CREDENTIAL"' in hook and 'chmod 0640 "$PLC_CREDENTIAL"' in hook
    assert "PLC_CREDENTIAL=/etc/default/cm-ews" in hook
    assert str(cm_plc_tool.DEFAULT_SETTINGS) == "/etc/default/cm-ews"


#: The programs of 70-ews-vendor.sh, on a file with the accounts of the EWS. chpasswd keeps its input.
ACCOUNT_TOOLS: dict[str, str] = {
    "id": 'grep -qx -- "${!#}" "$ACCOUNTS"',
    "useradd": 'echo "${!#}" >> "$ACCOUNTS"',
    "chpasswd": 'cat >> "$PASSWORDS"',
    **dict.fromkeys(("usermod", "groupadd", "gpasswd", "chgrp", "systemctl"), ""),
}


@pytest.mark.parametrize("shared", [False, True], ids=["named-accounts", "shared-account"])
def test_the_ews_gives_each_technician_the_login_of_their_connections(tmp_path: Path, shared: bool) -> None:
    """The audit trail names a person only while each account has a password of its own and the shared
    account of earlier versions is closed. A file without a roster can still ask for that account."""
    settings = RIDGELINE.read_text()
    if shared:
        settings = re.sub(r"^VENDOR_TECH.*\n", "", settings, flags=re.M).replace("EWS_USER=ridgeline-akim", "EWS_USER=ridgeline")
    hook = (INJECTS / "ews/70-ews-vendor.sh").read_text()
    for path, text in (("/etc/cherrymountain/ridgeline.env", settings), ("/etc/default/cm-ews", "OPENPLC_USER=admin\n")):
        assert f"={path}\n" in hook
        local = tmp_path / Path(path).name
        local.write_text(text)
        hook = hook.replace(f"={path}\n", f"={local}\n")
    (tmp_path / "hook").write_text(hook)
    (tmp_path / "accounts").write_text("root\nridgeline\n")
    files = {"ACCOUNTS": str(tmp_path / "accounts"), "PASSWORDS": str(tmp_path / "passwords")}
    result = run_with(ACCOUNT_TOOLS, tmp_path / "hook", tmp_path, **files)
    assert result.returncode == 0, result.stderr

    technicians = cm_vendor_sql.Vendor.from_file(tmp_path / "ridgeline.env").technicians
    assert (tmp_path / "passwords").read_text().splitlines() == [f"{t.ews_user}:{t.ews_password}" for t in technicians]
    assert {t.ews_user for t in technicians} <= set((tmp_path / "accounts").read_text().split())
    # An expiry date in the past also refuses a key; a locked password alone does not.
    assert ("usermod --lock --expiredate 1 -- ridgeline" in calls(tmp_path)) != shared
    assert (tmp_path / "cm-ews").stat().st_mode & 0o777 == 0o640


def test_every_technician_has_a_named_account_and_own_totp() -> None:
    """One Guacamole account, TOTP key, and EWS account per technician, never shared."""
    vendor = cm_vendor_sql.Vendor.from_file(RIDGELINE)
    techs = vendor.technicians
    assert len(techs) == 2
    assert all(t.guac_user.startswith("ridgeline-") and t.ews_user == t.guac_user for t in techs)
    assert len({t.totp_secret for t in techs}) == len(techs)
    assert len({t.guac_password for t in techs}) == len(techs)


def test_the_vendor_keys_must_be_the_first_technicians(tmp_path: Path) -> None:
    bad = tmp_path / "bad.env"
    bad.write_text(RIDGELINE.read_text().replace("VENDOR_GUAC_USER=ridgeline-akim", "VENDOR_GUAC_USER=ridgeline-jdiaz"))
    with pytest.raises(ValueError, match="first technician"):
        cm_vendor_sql.Vendor.from_file(bad)


def test_a_file_without_a_roster_is_one_technician(tmp_path: Path) -> None:
    lines = [line for line in RIDGELINE.read_text().splitlines() if not line.startswith("VENDOR_TECH")]
    old = tmp_path / "old.env"
    old.write_text("\n".join(lines) + "\n")
    vendor = cm_vendor_sql.Vendor.from_file(old)
    assert [t.guac_user for t in vendor.technicians] == [vendor.VENDOR_GUAC_USER]


def test_the_password_hash_is_guacamoles() -> None:
    # Guacamole stores SHA-256 of the password followed by the upper-case hex of the salt.
    salt = bytes.fromhex("ab" * 32)
    expected = hashlib.sha256(b"pw" + salt.hex().upper().encode()).hexdigest()
    assert cm_vendor_sql.password_hash("pw", salt.hex()) == expected
    # The cherrymountain app writes the same value for cmadmin (apps/.../render.py).
    assert cm_vendor_sql.password_hash("pw", salt.hex()) == hashlib.sha256(("pw" + salt.hex().upper()).encode()).hexdigest()


def test_sql_rejects_unsafe_values(tmp_path: Path) -> None:
    bad = tmp_path / "bad.env"
    bad.write_text(RIDGELINE.read_text().replace("VENDOR_EWS_PASSWORD=", "VENDOR_EWS_PASSWORD=x';DROP TABLE guacamole_user;--"))
    with pytest.raises(ValueError):
        cm_vendor_sql.Vendor.from_file(bad)


def test_sql_names_the_connections_the_app_creates(repo: Path) -> None:
    """Each technician gets copies of the app's two connections, holding that
    technician's EWS account; the app's own keep no vendor credentials, and the
    shared login of earlier versions is deleted."""
    vendor = cm_vendor_sql.Vendor.from_file(RIDGELINE)
    rendered = cm_vendor_sql.sql(vendor, "ab" * 32)
    for connection in ("ews-rdp", "ews-ssh"):
        assert f"connection_name = '{connection}'" in rendered
        for tech in vendor.technicians:
            assert f"c.connection_name = '{connection}-{tech.guac_user}'" in rendered
    assert "DELETE FROM guacamole_entity WHERE name = 'ridgeline-tech'" in rendered
    assert "parameter_name IN ('username', 'password')" in rendered
    assert "guac-totp-key-secret" in rendered and "guac-totp-key-confirmed" in rendered
    assert rendered.startswith("-- Rendered") and rendered.rstrip().endswith("COMMIT;")


def test_plc_tool_settings_come_from_the_file_or_the_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = tmp_path / "cm-ews"
    settings.write_text("OPENPLC_USER=admin\nOPENPLC_PASSWORD=secret-from-file\n")
    monkeypatch.delenv("OPENPLC_PASSWORD", raising=False)
    assert cm_plc_tool.Settings.load(settings).OPENPLC_PASSWORD == "secret-from-file"
    monkeypatch.setenv("OPENPLC_PASSWORD", "secret-from-env")
    assert cm_plc_tool.Settings.load(settings).OPENPLC_PASSWORD == "secret-from-env"
    monkeypatch.delenv("OPENPLC_PASSWORD")
    with pytest.raises(ValueError):
        cm_plc_tool.Settings.load(tmp_path / "missing")


def test_plc_tool_validates_the_target() -> None:
    assert cm_plc_tool.Plc(name="plc-cellar", host="10.20.10.12").base == "https://10.20.10.12:8443/api"
    with pytest.raises(ValueError):
        cm_plc_tool.Plc(name="plc-cellar", host="plc-cellar.example.com")


#: The pages of the documentation that have an mbpoll command (docs/).
MODBUS_PAGES: tuple[str, ...] = ("tour/ews.md", "reference/protocols/modbus.md", "reference/cheat-sheet.md")


def test_the_guides_modbus_examples_reach_the_values_they_name(repo: Path) -> None:
    """A register that moved, or a setpoint that the PLC program writes itself on every scan (the
    fermenters follow their profile), would make a person believe that the write path is broken."""
    with_mbpoll = {page.relative_to(repo / "docs").as_posix() for page in (repo / "docs").rglob("*.md") if "mbpoll -m" in page.read_text()}
    assert with_mbpoll == set(MODBUS_PAGES), "a page with an mbpoll command is not in MODBUS_PAGES"
    guide = "\n".join((repo / "docs" / page).read_text() for page in MODBUS_PAGES)
    spaces = {"3": "input", "4": "holding"}
    examples = {
        (host, spaces[table], int(register))
        for table, register, host in re.findall(r"mbpoll -m tcp -a 1 -0 -1 -t (\d) -r (\d+) ([\d.]+)", guide)
    }
    assert examples == set(MODBUS_EXAMPLES)
    generated = json.loads((repo / "topology/plant/generated/full/registers.json").read_text())
    registers = {(r["slave_space"], r["slave_pdu_address"]): r["tag"] for r in generated["registers"] if r["plc"] == "plc-cellar"}
    for (_, space, address), tag in MODBUS_EXAMPLES.items():
        assert registers[space, address] == tag
    program = (repo / "plc/plc-cellar/plc-cellar-plant.st").read_text()
    writes = re.findall(r"^\s*CEL_BBT201_TT01_SP := (.*);", program, re.M)
    assert writes and all(value.isdigit() or "CEL_BBT201_TT01_SP" in value for value in writes), "not the operator's setpoint"


def test_plc_tool_log_line_matches_the_wazuh_decoder() -> None:
    sample = next(line for line in (INJECTS / "wazuh/samples.txt").read_text().splitlines() if "plc_upload" in line)
    assert "event=plc_upload plc=plc-cellar host=10.20.10.12 user=ridgeline" in sample


class FakeRuntime(cm_plc_tool.Runtime):
    """A runtime whose compilation-status replies come from a list."""

    POLL_S = 0.0
    STALE_GRACE_S = 3600.0

    def __init__(self, replies: list[str]) -> None:
        super().__init__(cm_plc_tool.Plc(name="plc-cellar", host="10.20.10.12"), None)  # type: ignore[arg-type]
        self.replies: list[str] = replies
        self.polls: int = 0

    def call(self, path: str, data: bytes | None = None, headers: dict[str, str] | None = None) -> str:
        assert path == "compilation-status"
        self.polls += 1
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def test_a_stale_success_right_after_upload_is_not_trusted() -> None:
    """The pinned runtime shows no state of the previous build after an accepted upload.
    The tool still waits for a busy state, in case another version does."""
    runtime = FakeRuntime(['{"status": "SUCCESS"}', '{"status": "SUCCESS"}', '{"status": "COMPILING"}', '{"status": "SUCCESS"}'])
    runtime.wait_compiled(timeout=10)
    assert runtime.polls == 4


def test_a_stale_failure_does_not_abort_and_a_real_one_does() -> None:
    runtime = FakeRuntime(['{"status": "FAILED"}', '{"status": "UNZIPPING"}', '{"status": "SUCCESS"}'])
    runtime.wait_compiled(timeout=10)
    failing = FakeRuntime(['{"status": "COMPILING"}', '{"status": "FAILED"}'])
    with pytest.raises(RuntimeError, match="failed to compile"):
        failing.wait_compiled(timeout=10)


def test_success_is_accepted_after_the_grace_without_a_busy_state() -> None:
    runtime = FakeRuntime(['{"status": "SUCCESS"}'])
    runtime.STALE_GRACE_S = 0.0
    runtime.wait_compiled(timeout=10)
    assert runtime.polls == 1


def test_json_report(capsys: pytest.CaptureFixture[str]) -> None:
    plc = cm_plc_tool.Plc(name="plc-cellar", host="10.20.10.12")
    cm_plc_tool.report(True, "status", plc, "STATUS:RUNNING")
    cm_plc_tool.report(True, "upload", plc, "", "TimeoutError")
    first, second = (json.loads(line) for line in capsys.readouterr().out.splitlines())
    assert first == {"action": "status", "plc": "plc-cellar", "host": "10.20.10.12", "ok": True, "status": "STATUS:RUNNING", "error": ""}
    assert second["ok"] is False and second["error"] == "TimeoutError"


class ChunkedSocket:
    """recv() hands out the chunks in order; a None chunk is a socket timeout."""

    def __init__(self, chunks: list[bytes | None]) -> None:
        self.chunks: list[bytes | None] = chunks

    def recv(self, size: int) -> bytes:
        chunk = self.chunks.pop(0)
        if chunk is None:
            raise TimeoutError
        return chunk


def test_a_timeout_mid_frame_does_not_desync_the_reader() -> None:
    """The hold loop polls with a 5 s timeout. A timeout after the frame header has
    arrived must not drop the header: the next receive() resumes the same frame."""
    big = b"4.sync,8.12345678;" * 10  # 180 bytes: a 16-bit length field
    frame1 = bytes([0x81, 126]) + struct.pack(">H", len(big)) + big
    frame2 = bytes([0x81, 5]) + b"0.,1.;"[:5]
    ws = object.__new__(cm_vendor_session.WebSocket)
    ws.buffer = b""
    ws.sock = ChunkedSocket([frame1[:3], None, frame1[3:50], None, frame1[50:] + frame2])  # type: ignore[assignment]
    with pytest.raises(TimeoutError):
        ws.receive()
    with pytest.raises(TimeoutError):
        ws.receive()
    assert ws.receive() == (0x1, big)
    assert ws.receive() == (0x1, b"0.,1.")


def server_frame(first: int, payload: bytes) -> bytes:
    """A frame as the server sends it: not masked. ``first`` is the FIN bit and the opcode."""
    if len(payload) < 126:
        return bytes([first, len(payload)]) + payload
    return bytes([first, 126]) + struct.pack(">H", len(payload)) + payload


def reader(chunks: list[bytes | None]) -> cm_vendor_session.WebSocket:
    ws = object.__new__(cm_vendor_session.WebSocket)
    ws.buffer = b""
    ws.sock = ChunkedSocket(chunks)  # type: ignore[assignment]
    return ws


def test_a_message_in_fragments_is_read_as_one() -> None:
    """Tomcat sends a text message above 8192 bytes as a TEXT frame that is not final and
    CONTINUATION frames, and Guacamole's tunnel makes such messages from any real desktop.
    A ping and a timeout can fall between two fragments, and a fragment can end inside a character."""
    encode = cm_vendor_session.encode_instruction
    message = (encode("blob", "1", "A" * 8064) + encode("name", "1", "Zürich") + encode("sync", "12345")).encode()
    cut = message.index("ü".encode()) + 1
    ws = reader(
        [
            server_frame(0x01, message[:cut]),
            server_frame(0x89, b"are you there"),
            None,
            server_frame(0x00, message[cut : cut + 4]) + server_frame(0x80, message[cut + 4 :]),
            server_frame(0x81, b"4.sync,3.678;"),
        ]
    )
    assert ws.receive() == (0x9, b"are you there")
    with pytest.raises(TimeoutError):
        ws.receive()
    opcode, payload = ws.receive()
    assert (opcode, payload) == (0x1, message)
    assert [i[0] for i in cm_vendor_session.decode_instructions(payload.decode())] == ["blob", "name", "sync"]
    assert ws.receive() == (0x1, b"4.sync,3.678;")


def test_a_fragment_out_of_order_is_an_error() -> None:
    with pytest.raises(OSError, match="out of order"):
        reader([server_frame(0x80, b"4.sync,3.678;")]).receive()
    ws = reader([server_frame(0x01, b"4.sync,"), server_frame(0x81, b"4.sync,3.678;")])
    with pytest.raises(OSError, match="out of order"):
        ws.receive()


class Clock:
    """Stands in for the time module: sleeping and waiting on a socket move it."""

    def __init__(self, now: float) -> None:
        self.now: float = now

    def time(self) -> float:
        return self.now

    monotonic = time

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def hold(monkeypatch: pytest.MonkeyPatch, messages: list[tuple[int, bytes]], seconds: float) -> tuple[str, float]:
    """hold_session on a socket that gives one message each second, then only timeouts."""
    clock = Clock(1000.0)

    class ScriptedSocket:
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.sock = self

        def settimeout(self, value: float) -> None:
            self.timeout: float = value

        def receive(self) -> tuple[int, bytes]:
            if not messages:
                clock.now += self.timeout
                raise TimeoutError
            clock.now += 1
            return messages.pop(0)

        def send(self, opcode: int, payload: bytes) -> None:
            pass

        def close(self) -> None:
            pass

    monkeypatch.setattr(cm_vendor_session, "WebSocket", ScriptedSocket)
    monkeypatch.setattr(cm_vendor_session, "time", clock)
    return cm_vendor_session.hold_session("https://10.10.20.11", "t", "postgresql", "1", seconds, None)  # type: ignore[arg-type]


def test_a_session_that_the_server_ends_early_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """The step's evidence is a session of --hold seconds, so a screen that drew once is not enough."""
    started = [(0x1, b"0.,6.tunnel;"), (0x1, b"4.sync,3.123;")]
    for end in ((0x8, b"\x03\xe8"), (0x1, b"10.disconnect;")):
        with pytest.raises(ConnectionError, match="ended the session after 3 s of 45 s"):
            hold(monkeypatch, [*started, end], 45)


def test_a_full_session_reports_the_time_it_was_open(monkeypatch: pytest.MonkeyPatch) -> None:
    # 2 s of messages, then nine 5 s timeouts: the loop ends at the first one past 45 s.
    # A ping's payload is not a Guacamole instruction.
    messages = [(0x1, b"0.,6.tunnel;4.sync,3.123;"), (0x9, b"any.bytes")]
    assert hold(monkeypatch, messages, 45) == ("tunnel", 47.0)


def refusing_server(monkeypatch: pytest.MonkeyPatch, used: set[str], status: int = 400) -> list[str]:
    """request_json of a Guacamole that takes each code once. Returns the list of codes it gets."""
    codes: list[str] = []

    def request_json(url: str, context: object, data: dict[str, str]) -> dict[str, str]:
        codes.append(data["guac-totp"])
        if status != 400 or codes[-1] in used:
            raise urllib.error.HTTPError(url, status, "", None, None)  # type: ignore[arg-type]
        return {"authToken": "token"}

    monkeypatch.setattr(cm_vendor_session, "request_json", request_json)
    return codes


def test_a_used_code_is_not_sent_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """Guacamole takes each code once. After a sign-in with --totp in the browser, the script has to
    wait for the next 30 s step: the same code again is one more failure in the log that Wazuh reads."""
    vendor = cm_vendor_session.Vendor.from_file(RIDGELINE)
    clock = Clock(3010.0)
    monkeypatch.setattr(cm_vendor_session, "time", clock)
    codes = refusing_server(monkeypatch, {cm_vendor_session.totp(vendor.VENDOR_TOTP_SECRET, 3010.0)})
    assert cm_vendor_session.sign_in("https://10.10.20.11", vendor, None) == {"authToken": "token"}  # type: ignore[arg-type]
    assert codes == [cm_vendor_session.totp(vendor.VENDOR_TOTP_SECRET, at) for at in (3010.0, 3030.0)]
    assert clock.now == 3032.0


def test_a_wrong_password_is_tried_once(monkeypatch: pytest.MonkeyPatch) -> None:
    codes = refusing_server(monkeypatch, set(), status=403)
    vendor = cm_vendor_session.Vendor.from_file(RIDGELINE)
    with pytest.raises(PermissionError):
        cm_vendor_session.sign_in("https://10.10.20.11", vendor, None)  # type: ignore[arg-type]
    assert len(codes) == 1


def test_the_log_names_the_step_that_failed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    refusing_server(monkeypatch, set(), status=403)
    monkeypatch.setattr(cm_vendor_session.socket, "create_connection", lambda *a, **k: FakeConnection())
    log = tmp_path / "session.jsonl"
    assert cm_vendor_session.run("https://10.10.20.11", 1, None, RIDGELINE, log) == 1
    assert json.loads(log.read_text().splitlines()[-1])["step"] == "sign-in"


class FakeConnection:
    def close(self) -> None:
        pass


class StoppingRuntime(cm_plc_tool.Runtime):
    """A runtime that refuses a stop during a transition, and shows the states of a list."""

    POLL_S = 0.0
    states: ClassVar[list[str]] = []

    def call(self, path: str, data: bytes | None = None, headers: dict[str, str] | None = None) -> str:
        if path == "status":
            state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
            return json.dumps({"status": f"STATUS:{state}\n"})
        return {"login": '{"access_token": "x"}', "stop-plc": '{"status": "COMMAND:BUSY\\n"}'}[path]


@pytest.mark.parametrize(
    ("states", "code", "events"),
    [
        (["RUNNING"], 1, ["plc_stop", "plc_failed"]),
        (["TRANSITIONING", "STOPPED"], 0, ["plc_stop"]),
    ],
)
def test_a_stop_passes_only_when_the_plc_stopped(
    monkeypatch: pytest.MonkeyPatch, states: list[str], code: int, events: list[str]
) -> None:
    """The runtime answers a refused stop (COMMAND:BUSY, STOP:ERROR) like an accepted one."""
    logged: list[str] = []
    monkeypatch.setattr(StoppingRuntime, "states", states)
    monkeypatch.setattr(cm_plc_tool, "Runtime", StoppingRuntime)
    monkeypatch.setattr(cm_plc_tool, "log_event", lambda event, *args: logged.append(event))
    plc = cm_plc_tool.Plc(name="plc-cellar", host="10.20.10.12")
    settings = cm_plc_tool.Settings(OPENPLC_PASSWORD="range-only")
    assert cm_plc_tool.run("stop", plc, settings, None, "", 1) == code
    assert logged == events


@pytest.mark.parametrize(
    ("uid", "environment", "user"),
    [
        (1001, {"SUDO_USER": "ridgeline-jdiaz", "LOGNAME": "ridgeline-jdiaz", "USER": "ridgeline-jdiaz"}, "ridgeline-akim"),
        (0, {"SUDO_USER": "ridgeline-jdiaz"}, "ridgeline-jdiaz"),
        (0, {"LOGNAME": "ridgeline-jdiaz"}, "root"),
    ],
)
def test_the_logged_account_is_the_one_of_the_process(
    monkeypatch: pytest.MonkeyPatch, uid: int, environment: dict[str, str], user: str
) -> None:
    """A technician cannot name a colleague in the tool's events with a variable."""
    for variable in ("SUDO_USER", "LOGNAME", "USER", "LNAME", "USERNAME"):
        monkeypatch.delenv(variable, raising=False)
    for variable, value in environment.items():
        monkeypatch.setenv(variable, value)
    names = {0: "root", 1001: "ridgeline-akim"}
    monkeypatch.setattr("os.getuid", lambda: uid)
    monkeypatch.setattr("pwd.getpwuid", lambda number: SimpleNamespace(pw_name=names[number]))
    assert cm_plc_tool.account() == user
