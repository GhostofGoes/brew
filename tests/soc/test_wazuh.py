"""The Wazuh decoders and rules (DESIGN.md 14), checked without a manager.

test_wazuh_manager.py asks Wazuh's own engine, where Docker has the image. This is a
structural test plus a small evaluator of the rule options the rules use. It checks that
every sample line of topology/phenix-injects/wazuh/samples.txt is decoded into the fields
its rules need and ends at the rule the line names. The evaluator knows only the options in
cherrymountain_rules.xml; a rule that uses a new option fails the test until the
evaluator learns it, which is intended.
"""

from __future__ import annotations

import ipaddress
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import ClassVar
from zoneinfo import ZoneInfo

import pytest
import yaml
from pydantic import BaseModel, ConfigDict, Field

from soc_paths import INJECTS, ROOT, node_ip, topology_nodes  # noqa: F401 (the fixture is used by name)

WAZUH: Path = INJECTS / "wazuh"
#: Wazuh's own rules that ours extend.
BUILTIN_RULES: frozenset[int] = frozenset({553, 554, 5501, 5715})
#: Rule options the evaluator understands, and the ones that are always true here.
KNOWN_OPTIONS: frozenset[str] = frozenset(
    {
        "if_sid", "if_matched_sid", "if_matched_group", "decoded_as", "hostname", "program_name", "dstport",
        "protocol", "action", "srcip", "user", "regex", "field", "time", "weekday",
        "same_source_ip", "description", "group",
    }
)
#: In the approved window of the vendor: a Wednesday at noon.
WEEKDAY_NOON: datetime = datetime(2026, 11, 11, 12)
SYSLOG: re.Pattern[str] = re.compile(
    r"^(?:\w{3} +\d+ [\d:]+|\d{4}-\d\d-\d\dT[\d:.]+\+\d\d:\d\d) (?P<hostname>\S+) (?P<program>[^\s:\[]+)(?:\[\d+\])?: (?P<message>.*)$"
)


class Decoder(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    name: str
    parent: str | None = None
    program_name: str | None = None
    prematch: str | None = None
    regex: str | None = None
    order: tuple[str, ...] = ()


class Rule(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    id: int
    level: int = Field(ge=0, le=15)
    options: dict[str, list[str]]
    attrs: dict[str, dict[str, str]] = {}
    #: Set on a rule that counts earlier events (with if_matched_sid or if_matched_group):
    #: how many, in how many seconds.
    frequency: int | None = None
    timeframe: int | None = None

    def values(self, option: str) -> list[str]:
        return self.options.get(option, [])


def load_decoders() -> list[Decoder]:
    root = ET.fromstring(f"<decoders>{(WAZUH / 'cherrymountain_decoders.xml.in').read_text()}</decoders>")
    out: list[Decoder] = []
    for node in root.findall("decoder"):
        order = node.findtext("order")
        out.append(
            Decoder(
                name=node.get("name", ""),
                parent=node.findtext("parent"),
                program_name=node.findtext("program_name"),
                prematch=node.findtext("prematch"),
                regex=node.findtext("regex"),
                order=tuple(x.strip() for x in order.split(",")) if order else (),
            )
        )
    return out


def load_rules() -> list[Rule]:
    root = ET.fromstring((WAZUH / "cherrymountain_rules.xml").read_text())
    out: list[Rule] = []
    for node in root.iter("rule"):
        options: dict[str, list[str]] = {}
        attrs: dict[str, dict[str, str]] = {}
        for child in node:
            options.setdefault(child.tag, []).append((child.text or "").strip())
            attrs.setdefault(child.tag, {}).update(child.attrib)
        frequency, timeframe = node.get("frequency"), node.get("timeframe")
        out.append(
            Rule(
                id=int(node.get("id", "0")), level=int(node.get("level", "0")), options=options, attrs=attrs,
                frequency=int(frequency) if frequency else None, timeframe=int(timeframe) if timeframe else None,
            )
        )
    return out


DECODERS: list[Decoder] = load_decoders()
RULES: list[Rule] = load_rules()
RULES_BY_ID: dict[int, Rule] = {r.id: r for r in RULES}


#: Wazuh's own parent decoders that ours extend, with their program_name pattern.
#: A child of one is reported (and matched by decoded_as) under the parent's name.
BUILTIN_DECODERS: dict[str, str] = {"kernel": r"^kernel"}
#: The children Wazuh itself has under `kernel` (ruleset/decoders/0140-kernel_decoders.xml
#: of 4.14.11), in file order: name, the type it gives the event, and its prematch as a
#: Python pattern (OS_Regex: `.` is a literal dot, `\.` any character, `\p` punctuation).
#: Wazuh loads its own decoders first, so one of these takes a kernel line before the
#: range's cm-fw-drop does. An event of type firewall is then only offered to rules of
#: the firewall category (analysisd.c: "Categories must match"), which the range's
#: rules are not, and whichever child takes the line, cm-fw-drop's fields are never
#: extracted. No kernel line of the range may match any of them.
BUILTIN_KERNEL_CHILDREN: tuple[tuple[str, str, str], ...] = (
    ("iptables-1", "firewall", r"^\[\d+\.\d+\] \S+ IN="),
    ("iptables-2", "firewall", r"^\S+ IN="),
    ("shorewall-1", "firewall", r"^Shorewall:\S+:"),
    ("shorewall-2", "firewall", r"^[^\w\s]\S+[^\w\s] Shorewall:\S+:"),
    ("iptables-OpenWRT", "firewall", r"^\[\d+\.\d+\] \S*\(.*IN="),
    ("apparmor", "syslog", r" apparmor="),
    ("mptscsih", "syslog", r"^\[\s\d+\.\d+\] mptscsih: "),
    ("mptbase", "syslog", r"^\[\s\d+\.\d+\] mptbase: "),
    ("usb", "syslog", r"^usb|^\[\s*\S+\] usb"),
    ("ufw", "firewall", r"^\[\s*\d+\.\d+\] \[.*\] IN="),
)


def test_decoders_are_well_formed() -> None:
    names = [d.name for d in DECODERS]
    # One name may repeat only as sibling decoders (the same parent, in a row).
    for name in set(names):
        parents = {d.parent for d in DECODERS if d.name == name}
        assert len(parents) == 1, f"decoder {name} is defined under different parents"
    for decoder in DECODERS:
        if decoder.parent:
            assert decoder.parent in names or decoder.parent in BUILTIN_DECODERS, f"{decoder.name}: unknown parent {decoder.parent}"
        for pattern in (decoder.program_name, decoder.prematch, decoder.regex):
            if pattern:
                re.compile(pattern)
        if decoder.regex:
            groups = re.compile(decoder.regex).groups
            assert groups == len(decoder.order), f"{decoder.name}: {groups} groups but {len(decoder.order)} fields in <order>"


def test_rules_are_well_formed() -> None:
    ids = [r.id for r in RULES]
    assert len(ids) == len(set(ids)), "rule ids must be unique"
    decoder_names = {d.name for d in DECODERS if d.parent is None} | set(BUILTIN_DECODERS)
    for rule in RULES:
        assert 100100 <= rule.id <= 100499, f"rule {rule.id} is outside the range this file owns"
        assert set(rule.options) <= KNOWN_OPTIONS, f"rule {rule.id}: unknown options {set(rule.options) - KNOWN_OPTIONS}"
        assert rule.values("description"), f"rule {rule.id} has no description"
        for option in ("if_sid", "if_matched_sid"):
            for value in rule.values(option):
                parent = int(value)
                assert parent in RULES_BY_ID or parent in BUILTIN_RULES, f"rule {rule.id}: {option} {parent} is not defined"
        for name in rule.values("decoded_as"):
            assert name in decoder_names, f"rule {rule.id}: unknown decoder {name}"
        assert rule.options.keys() & {"if_sid", "decoded_as", "if_matched_sid", "if_matched_group"}, f"rule {rule.id} has no parent or decoder"
        for group in rule.values("if_matched_group"):
            assert any(group in "".join(r.values("group")) for r in RULES if r.id != rule.id), f"rule {rule.id}: no rule is in group {group}"
        counts = bool(rule.options.keys() & {"if_matched_sid", "if_matched_group"})
        assert counts == (rule.frequency is not None), f"rule {rule.id}: frequency goes with if_matched_sid or if_matched_group"
        for option in ("regex", "field"):
            for value in rule.values(option):
                if rule.attrs.get(option, {}).get("type") == "pcre2":
                    re.compile(value)
        # Wazuh's default type for these (OS_Match) knows only ^, $, and |. It takes the rest
        # of a regular expression as it stands, and the rule then never fires.
        for value in rule.values("hostname"):
            if rule.attrs.get("hostname", {}).get("type") != "pcre2":
                assert re.fullmatch(r"[\w^$|-]+", value), f"rule {rule.id}: <hostname> {value} needs type=\"pcre2\""
        for field in ("hostname", "program_name", "dstport", "protocol", "user"):
            for value in rule.values(field):
                re.compile(value.replace("$|^", "|^"))  # alternations of anchored words
        # Wazuh compares <action> as a plain string unless it has a type: anchors
        # there never match (found with wazuh-logtest on 4.14.1).
        for value in rule.values("action"):
            if rule.attrs.get("action", {}).get("type") == "pcre2":
                re.compile(value)
            else:
                assert not set(value) & set("^$|*"), f"rule {rule.id}: <action> {value} is not a plain string"
        # Wazuh 4 negates an address with negate="yes"; a leading ! does not work.
        for value in rule.values("srcip"):
            assert not value.startswith("!"), f"rule {rule.id}: use negate=\"yes\", not !"


#: What Wazuh's own decoders and rules contribute for the log lines of the samples: the
#: pattern of the built-in parent rule, and the fields the built-in decoder extracts.
BUILTIN_PARENTS: dict[int, str] = {
    5715: r"^Accepted \w+ for \S+ from \S+ port \d+",
    5501: r"pam_unix\(\S+:session\): session opened for user \S+",
}
BUILTIN_FIELDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"^Accepted \w+ for (\S+) from (\S+) port", ("dstuser", "srcip")),
    (r"session opened for user ([^\s(]+)", ("dstuser",)),
)


class Event(BaseModel):
    """A log line after pre-decoding and decoding."""

    hostname: str
    program_name: str
    message: str
    fields: dict[str, str] = {}
    decoder: str | None = None
    #: The built-in child that took the line before the range's own (None: none did).
    taken_by: str | None = None
    category: str = "syslog"
    #: The manager's clock when the line arrives; <time> and <weekday> go by it.
    at: datetime = WEEKDAY_NOON


def decode(line: str) -> Event:
    match = SYSLOG.match(line)
    assert match, f"not a syslog line: {line}"
    event = Event(hostname=match["hostname"], program_name=match["program"], message=match["message"])
    for pattern, names in BUILTIN_FIELDS:
        found = re.search(pattern, event.message)
        if found:
            event.fields.update(dict(zip(names, found.groups(), strict=True)))
    parents: list[tuple[str, str | None, str | None]] = [
        (name, pattern, None) for name, pattern in BUILTIN_DECODERS.items()
    ] + [(d.name, d.program_name, d.prematch) for d in DECODERS if d.parent is None]
    for name, program, prematch in parents:
        if program and re.search(program, event.program_name):
            matched = True
        elif prematch and re.search(prematch, event.message):
            matched = True
        else:
            matched = False
        if not matched:
            continue
        # The event carries the parent's name. Children are tried in order; the
        # first whose prematch matches wins, and its later siblings (the same
        # name, no prematch) add their fields.
        event.decoder = name
        if name == "kernel":
            for child_name, category, pattern in BUILTIN_KERNEL_CHILDREN:
                if re.search(pattern, event.message):
                    event.taken_by, event.category = child_name, category
                    break
            if event.taken_by:
                break
        children = [d for d in DECODERS if d.parent == name]
        for i, child in enumerate(children):
            if child.prematch and not re.search(child.prematch, event.message):
                continue
            for sibling in [child, *(c for c in children[i + 1 :] if c.name == child.name and not c.prematch)]:
                found = re.search(sibling.regex, event.message) if sibling.regex else None
                if found:
                    event.fields.update(
                        {k: v for k, v in zip(sibling.order, found.groups(), strict=True) if v is not None}
                    )
            break
        break
    return event


def in_hours(value: str, at: datetime) -> bool:
    """Wazuh's <time>, two full hours such as `7 pm - 6 am`; the range can go past midnight."""
    first, last = (datetime.strptime(end.strip(), "%I %p").hour for end in value.split("-"))
    return first <= at.hour < last if first < last else at.hour >= first or at.hour < last


def option_matches(rule: Rule, event: Event, option: str, value: str) -> bool:
    """One option of a rule against a decoded event."""
    if option in ("description", "group", "same_source_ip"):
        return True
    if option == "time":
        return in_hours(value, event.at)
    if option == "weekday":
        return {"weekends": event.at.weekday() >= 5, "weekdays": event.at.weekday() < 5}[value]
    if option == "decoded_as":
        return event.decoder == value
    if option == "hostname":
        return re.search(value, event.hostname) is not None
    if option == "program_name":
        return re.search(value, event.program_name) is not None
    if option == "regex":
        return re.search(value, event.message) is not None
    if option in ("dstport", "protocol"):
        return re.search(value, event.fields.get(option, "")) is not None
    if option == "action":
        if rule.attrs.get("action", {}).get("type") == "pcre2":
            return re.search(value, event.fields.get("action", "")) is not None
        return event.fields.get("action") == value
    if option == "user":
        return re.search(value, event.fields.get("dstuser", "")) is not None
    if option == "srcip":
        address = event.fields.get("srcip")
        if address is None:
            return False
        negate = rule.attrs.get("srcip", {}).get("negate") == "yes"
        network = ipaddress.ip_network(value, strict=False)
        return (ipaddress.ip_address(address) in network) != negate
    if option == "field":
        return True  # file integrity fields: not exercised by log samples
    raise AssertionError(f"unhandled option {option} in rule {rule.id}")


def rule_matches(rule: Rule, event: Event) -> bool:
    return all(option_matches(rule, event, option, value) for option, values in rule.options.items() for value in values if option not in ("if_sid", "if_matched_sid", "if_matched_group"))


def evaluate(event: Event) -> int | None:
    """The deepest rule that matches: roots (decoded_as or a built-in parent) first, then children.
    A frequency rule (if_matched_sid, if_matched_group) needs earlier events and never ends a single line."""
    if event.category != "syslog":
        return None  # the range's rules have no <category>, so they are syslog rules
    candidates = [r for r in RULES if "decoded_as" in r.options and rule_matches(r, event)]
    current: Rule | None = candidates[0] if candidates else None
    # Built-in parents (sshd, PAM) are assumed to have matched; our rules start below them.
    if current is None:
        roots = [
            r
            for r in RULES
            if r.values("if_sid")
            and all(int(v) in BUILTIN_PARENTS and re.search(BUILTIN_PARENTS[int(v)], event.message) for v in r.values("if_sid"))
            and rule_matches(r, event)
        ]
        current = roots[0] if roots else None
    while current is not None:
        # Wazuh tries the children of a rule highest level first and stops at the
        # first that matches (checked with wazuh-logtest on 4.14.1).
        children = sorted(
            (r for r in RULES if str(current.id) in r.values("if_sid") and r.frequency is None and rule_matches(r, event)),
            key=lambda r: -r.level,
        )
        if not children:
            break
        current = children[0]
    return current.id if current else None


def samples() -> list[tuple[list[int], str]]:
    out: list[tuple[list[int], str]] = []
    for raw in (WAZUH / "samples.txt").read_text().splitlines():
        if not raw or raw.startswith("#"):
            continue
        rules, _, line = raw.partition("|")
        out.append(([int(x) for x in rules.split(",")], line))
    return out


@pytest.mark.parametrize(("wanted", "line"), samples(), ids=lambda v: v if isinstance(v, str) and len(v) < 12 else None)
def test_sample_fires_its_rule(wanted: list[int], line: str) -> None:
    """In the approved window: the other ids of a line are for a manager whose clock is outside it."""
    event = decode(line)
    fired = evaluate(event)
    assert fired == wanted[0], f"{wanted[0]} expected, {fired} fired; decoder {event.decoder}, fields {event.fields}"


@pytest.mark.parametrize(
    ("at", "place"),
    [
        pytest.param(datetime(2026, 11, 11, 5, 30), 1, id="a weekday at 05:30"),
        pytest.param(datetime(2026, 11, 11, 6, 30), 0, id="a weekday at 06:30"),
        pytest.param(datetime(2026, 11, 13, 18, 30), 0, id="a weekday at 18:30"),
        pytest.param(datetime(2026, 11, 13, 19, 30), 1, id="a weekday at 19:30"),
        pytest.param(datetime(2026, 11, 14, 12), 2, id="a Saturday at noon"),
        pytest.param(datetime(2026, 11, 15, 12), 2, id="a Sunday at noon"),
    ],
)
def test_the_approved_window_is_a_weekday_from_06_to_19(at: datetime, place: int) -> None:
    """A tunnel or a login outside the window must alert, and one inside it must not. The
    samples name the three rules in this order: in the window, at night, on a weekend."""
    windowed = [(wanted, line) for wanted, line in samples() if len(wanted) == 3]
    assert {wanted[0] for wanted, _ in windowed} == {100201, 100301, 100302}
    for wanted, line in windowed:
        assert evaluate(decode(line).model_copy(update={"at": at})) == wanted[place], line


@pytest.mark.parametrize(
    ("at", "place"),
    [
        pytest.param("2026-01-14T12:59", 1, id="05:59 in winter"),
        pytest.param("2026-01-14T13:00", 0, id="06:00 in winter"),
        pytest.param("2026-01-15T01:59", 0, id="18:59 in winter"),
        pytest.param("2026-07-15T11:59", 1, id="05:59 in summer"),
        pytest.param("2026-07-15T12:00", 0, id="06:00 in summer"),
        pytest.param("2026-07-16T00:59", 0, id="18:59 in summer"),
        pytest.param("2026-07-16T01:00", 1, id="19:00 in summer"),
        pytest.param("2026-07-18T00:30", 0, id="a Friday at 18:30, a Saturday in UTC"),
        pytest.param("2026-07-20T00:30", 2, id="a Sunday at 18:30, a Monday in UTC"),
    ],
)
def test_the_approved_window_is_the_plants_day(at: str, place: int) -> None:
    """The zone that the range ships is the plant's, with its daylight saving time."""
    zone = re.search(r"^CM_WAZUH_TZ=(\S+)$", (WAZUH / "cm-wazuh.env").read_text(), re.M)
    assert zone
    local = datetime.fromisoformat(at).replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zone[1]))
    for wanted, line in [(wanted, line) for wanted, line in samples() if len(wanted) == 3]:
        assert evaluate(decode(line).model_copy(update={"at": local})) == wanted[place], f"{local:%A %H:%M}: {line}"


def test_a_blocked_attempt_on_every_control_system_service_is_an_alert() -> None:
    """fw-ot is the way to the PLCs, and a flow it drops is invisible to Malcolm. The
    services are the ones that the state of health check expects on the PLCs and rtu-der."""
    soh = yaml.safe_load((ROOT / "topology/plant/generated/full/phenix/soh.yaml").read_text())
    listeners: dict[str, list[str]] = soh["metadata"]["hostListeners"]
    services = {port.lstrip(":") for host, ports in listeners.items() if host.startswith(("plc-", "rtu-")) for port in ports}
    line = next(line for wanted, line in samples() if wanted == [100101])
    fired = {port: evaluate(decode(line.replace("DPT=502 ", f"DPT={port} "))) for port in services | {"22"}}
    assert fired == {**dict.fromkeys(services, 100101), "22": 100100}


#: The generated files of the fleet have a directory for each site.
SITES: list[str] = sorted(path.name for path in (ROOT / "topology/plant/generated/fleet").iterdir())


@pytest.mark.parametrize("prefix", ["", *(f"{code}-" for code in SITES)])
def test_a_hosts_rule_is_the_same_at_every_site(prefix: str) -> None:
    """A site's hosts log with its prefix (fr-fw-ot), and those of the single site with none."""
    named = [(wanted[0], line) for wanted, line in samples() if RULES_BY_ID[wanted[0]].values("hostname")]
    assert {rule for rule, _ in named} == {rule.id for rule in RULES if rule.values("hostname")}
    for rule, line in named:
        event = decode(line)
        plain = re.sub(rf"^(?:{'|'.join(SITES)})-", "", event.hostname)
        assert evaluate(event.model_copy(update={"hostname": prefix + plain})) == rule, prefix + plain
        # A longer name is another host. It gets the rule of any drop.
        for other in (f"x{plain}", f"{plain}2", f"x-{plain}", f"test-{plain}"):
            assert evaluate(event.model_copy(update={"hostname": other})) == 100100, other


def test_the_selftest_has_a_line_of_the_head_office_for_each_hosts_rule() -> None:
    """The one Wazuh of the fleet runs at fr. With the plain names only, its cm-wazuh-selftest
    passes although no rule fires for the hosts that log to it."""
    at_fr = {wanted[0] for wanted, line in samples() if decode(line).hostname.startswith("fr-")}
    assert at_fr >= {rule.id for rule in RULES if rule.values("hostname")}


def test_the_agents_files_have_iso_timestamps_in_the_samples() -> None:
    """rsyslog on Ubuntu 24.04 writes auth.log, syslog, kern.log, and Guacamole's file with
    an ISO 8601 timestamp; VyOS and cm_wg_watch.py write the short form."""
    parsed = [SYSLOG.match(line) for _wanted, line in samples() if line.startswith("20")]
    programs = {match["program"] for match in parsed if match}
    assert all(parsed) and programs == {"kernel", "guacamole", "guacd", "sshd", "xrdp-sesman", "cm-plc-tool"}


def test_every_vendor_rule_has_a_sample() -> None:
    sampled = {rule for wanted, _ in samples() for rule in wanted}
    # Rules that need more than one log line, or a file integrity event, have no sample.
    exempt = {100100, 100104, 100106, 100200, 100204, 100205, 100300, 100304, 100305, 100306, 100310, 100313, 100314, 100410}
    missing = {r.id for r in RULES} - sampled - exempt
    assert not missing, f"no sample for rules {sorted(missing)}"


def test_no_builtin_decoder_takes_a_firewall_line() -> None:
    """Every kernel line of the samples reaches cm-fw-drop, at any uptime: the
    kernel pads its timestamp with blanks under 10,000 s and not above."""
    kernel_lines = [line for _wanted, line in samples() if " kernel: " in line]
    assert any(re.search(r"kernel: \[\d{5}\.", line) for line in kernel_lines), "no sample with a five-digit uptime"
    for line in kernel_lines:
        event = decode(line)
        assert event.taken_by is None, f"Wazuh's {event.taken_by} decoder takes: {line}"
        assert {"srcip", "dstip", "protocol"} <= set(event.fields), line


def test_a_prefix_that_ends_in_a_space_is_lost_to_wazuhs_iptables_decoder() -> None:
    """Why dmz-vpn's nftables prefix is "[cm-wg-drop]" with no space after it: the
    plain word and a space is what Wazuh's iptables decoder looks for, once the
    uptime has five digits, and rule 100105 then never sees the line."""
    line = next(line for wanted, line in samples() if wanted == [100105] and re.search(r"\[\d{5}\.", line))
    spaced = line.replace("[cm-wg-drop]IN=", "cm-wg-drop IN=")
    assert spaced != line
    event = decode(spaced)
    assert (event.taken_by, event.category) == ("iptables-1", "firewall")
    assert evaluate(event) is None
    early = re.sub(r"\[\d{5}\.", "[   55.", spaced)
    assert evaluate(decode(early)) == 100105  # which is why a sample from the first minutes passed
    nft = (INJECTS / "wireguard" / "nftables-wireguard.nft").read_text()
    assert 'log prefix "[cm-wg-drop]"' in nft


def test_the_scan_rule_counts_every_firewall_drop() -> None:
    """Rule 100104 counts by group: if_matched_sid 100100 counts only the events
    whose last rule is 100100, and a drop at fw-edge or on a control-system port
    ends at a child of it. Wazuh hangs a rule with if_matched_group and no if_sid
    under every rule of the group that is defined before it."""
    scan = RULES_BY_ID[100104]
    assert scan.values("if_matched_group") == ["cm_firewall"]
    assert not scan.values("if_matched_sid") and not scan.values("if_sid")
    assert (scan.frequency, scan.timeframe) == (10, 60) and "same_source_ip" in scan.options
    order = [r.id for r in RULES]
    counted = [r for r in RULES if "cm_firewall" in "".join(r.values("group")) and r.id != 100104]
    assert {r.id for r in counted} >= {100100, 100101, 100102, 100103}
    assert all(order.index(r.id) < order.index(100104) for r in counted), "a cm_firewall rule is defined after 100104"


def test_a_scan_through_the_vendor_tunnel_has_its_own_alert() -> None:
    """dmz-vpn's drops are not in cm_firewall, so 100104 does not count them."""
    drop, scan = RULES_BY_ID[100105], RULES_BY_ID[100106]
    assert "cm_firewall" not in "".join(drop.values("group"))
    assert scan.values("if_matched_sid") == ["100105"]
    assert (scan.frequency, scan.timeframe) == (10, 60) and "same_source_ip" in scan.options
    assert scan.level >= drop.level  # the summary must not be the weaker alert


def test_five_failed_logins_from_one_address_are_an_alert() -> None:
    """Guacamole's own ban is off, so this rule alone reports the guessing of a password or a
    code. It counts failures: a vendor who signs in five times is no attack."""
    guessing = RULES_BY_ID[100304]
    assert guessing.values("if_matched_sid") == ["100303"]
    assert (guessing.frequency, guessing.timeframe) == (5, 120) and "same_source_ip" in guessing.options


AGENT_GROUPS: dict[str, tuple[str, ...]] = {
    "ops": ("scada-fuxa", "historian", "ews", "ot-svc"),
    "hmi": ("hmi-brewhouse", "hmi-packaging"),
    "bas": ("bas-fuxa",),
    "dmz": ("dmz-vpn", "dmz-jump"),
    "soc": ("malcolm", "soc-analyst"),
}


def agent_localfiles(group: str, agent: str) -> set[str]:
    """The log files the group's agent.conf gives one agent (a block with no name is for all)."""
    root = ET.fromstring(f"<root>{(WAZUH / 'agent-conf' / f'{group}.conf').read_text()}</root>")
    return {
        (lf.findtext("location") or "").strip()
        for block in root.findall("agent_config")
        if block.get("name") in (None, agent)
        for lf in block.findall("localfile")
    }


def test_agent_conf_files_are_well_formed() -> None:
    for path in (WAZUH / "agent-conf").glob("*.conf"):
        root = ET.fromstring(f"<root>{path.read_text()}</root>")
        assert root.findall("agent_config"), f"{path.name} has no <agent_config>"
    ET.fromstring(f"<root>{(WAZUH / 'ossec-extra.conf').read_text()}</root>")
    assert {p.stem for p in (WAZUH / "agent-conf").glob("*.conf")} == set(AGENT_GROUPS)


def watched_recordings() -> ET.Element:
    """The directory of recordings that the agent of dmz-jump watches."""
    root = ET.fromstring(f"<root>{(WAZUH / 'agent-conf' / 'dmz.conf').read_text()}</root>")
    return next(d for d in root.iter("directories") if (d.text or "").strip() == "/var/lib/cm-guacamole/recordings")


def test_a_new_and_a_deleted_recording_have_an_alert_each() -> None:
    """The agent sends the path on dmz-jump. A rule with the path that the containers see
    (/var/lib/guacamole/recordings) never fires, and a deleted recording is only Wazuh's 553."""
    recording = f"{(watched_recordings().text or '').strip()}/6f1c2d3e/ridgeline-akim"
    for rule, parent in ((RULES_BY_ID[100313], "554"), (RULES_BY_ID[100314], "553")):
        (path,) = rule.values("field")
        assert rule.values("if_sid") == [parent] and rule.attrs["field"] == {"name": "file"}
        assert re.search(path, recording) and not re.search(path, "/etc/passwd"), rule.id


def test_a_recording_that_grows_is_not_an_alert() -> None:
    """guacd writes a recording for as long as the session runs. A check of the size, the
    time, or a checksum reports every write as a change (Wazuh's rule 550, level 7)."""
    directories = watched_recordings()
    assert directories.get("realtime") == "yes"
    assert directories.get("check_all") == "no"  # the default is every check
    checked = {name for name, value in directories.items() if name.startswith("check_") and value == "yes"}
    assert checked == {"check_perm", "check_owner", "check_group", "check_inode"}


def test_every_agent_sends_its_authentication_log() -> None:
    """Sign-ins reach the manager from auth.log: the enrollment hook removes the
    journald reader the agent package configures (the same lines twice otherwise),
    so without this entry no sign-in on a host would arrive at all."""
    for group, agents in AGENT_GROUPS.items():
        for agent in agents:
            assert "/var/log/auth.log" in agent_localfiles(group, agent), agent
    # dmz-vpn's kernel log is in syslog too: both would alert twice for one drop.
    assert "/var/log/syslog" not in agent_localfiles("dmz", "dmz-vpn")
    assert "/var/log/kern.log" in agent_localfiles("dmz", "dmz-vpn")
    assert "/var/log/syslog" in agent_localfiles("ops", "ews")


def test_the_agents_read_the_logs_that_the_vendor_path_writes() -> None:
    """The agent only logs a warning about a file that is not there: with one wrong word in a
    path, no tunnel event (100200 to 100205) or no Guacamole event (100300 to 100311) arrives."""
    watcher = (INJECTS / "wireguard" / "cm-wg-watch.service").read_text()
    guacamole = (INJECTS / "guacamole" / "30-cm-guacamole.conf").read_text()
    (events,) = re.findall(r"^ExecStart=.* --log (\S+)", watcher, re.M)
    (containers,) = re.findall(r'type="omfile" file="([^"]+)"', guacamole)
    assert events in agent_localfiles("dmz", "dmz-vpn")
    assert containers in agent_localfiles("dmz", "dmz-jump")


def test_ot_svc_relays_to_the_managers_syslog_port(topology_nodes: dict[str, dict]) -> None:  # noqa: F811
    """The relay is UDP, so messages to a wrong address are lost without an error."""
    relay = (INJECTS / "ot-svc" / "rsyslog-relay.conf").read_text()
    remote = ET.fromstring(f"<root>{(WAZUH / 'ossec-extra.conf').read_text()}</root>").find("ossec_config/remote")
    assert remote is not None
    assert dict(re.findall(r'^ +(target|port|protocol)="([^"]+)"', relay, re.M)) == {
        "target": node_ip(topology_nodes, "wazuh"), "port": remote.findtext("port"), "protocol": remote.findtext("protocol"),
    }


def test_ot_svc_does_not_relay_what_its_agent_sends() -> None:
    """Both paths end at the manager, so a sign-in on ot-svc would alert twice. A message
    from another host goes to Wazuh and not into ot-svc's own auth.log, for the same reason."""
    assert "/var/log/auth.log" in agent_localfiles("ops", "ot-svc")
    relay = re.sub(r"(?m)^\s*#.*$", "", (INJECTS / "ot-svc" / "rsyslog-relay.conf").read_text())
    ruleset = re.search(r'ruleset\(name="relay"\) \{(.*?)\n\}', relay, re.S)
    assert ruleset and 'type="omfwd"' in ruleset[1]
    outside = relay.replace(ruleset[0], "")
    assert "omfwd" not in outside
    assert 'input(type="imudp" port="514" ruleset="relay")' in outside
    own = re.search(r"if not \((.*?)\) then \{\s*call relay\s*\}", outside, re.S)
    assert own and outside.count("call relay") == 1
    assert set(re.findall(r'\$syslogfacility-text == "(\w+)"', own[1])) == {"auth", "authpriv"}


def test_syslog_is_taken_from_the_three_senders_only() -> None:
    """fw-edge's DMZ address, fw-ot's SOC address, and ot-svc: no network."""
    root = ET.fromstring(f"<root>{(WAZUH / 'ossec-extra.conf').read_text()}</root>")
    allowed = {e.text for e in root.iter("allowed-ips")}
    assert allowed == {"10.10.20.1", "10.40.10.1", "10.20.30.13"}
