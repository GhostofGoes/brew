"""The ground-truth writer against a stand-in OpenSearch, the published
value types, and the event API's health states."""

from __future__ import annotations

import datetime as dt
import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

from cherrymountain_sim import simctl
from cherrymountain_sim.federate import HelicsConfig, build
from cherrymountain_sim.groundtruth import MAX_TRIES, TruthWriter, index_template
from cherrymountain_sim.simctl import EventApi, Kpis, TargetSilentError
from cherrymountain_sim.weather import WeatherFederate

FULL: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full" / "helics.json"


class FakeOpenSearch:
    """Records the template and the bulk documents; can be told to answer a
    bulk request with a per-document error."""

    server: ThreadingHTTPServer
    thread: threading.Thread
    templates: dict[str, Any]
    docs: list[tuple[str, dict[str, Any]]]
    #: Document id -> times stored.
    ids: dict[str, int]
    reject: bool
    #: Answers to give before the usual one, oldest first: an HTTP status, "cut"
    #: (a reply shorter than it says), or "late" (stored, answered after 2 s).
    faults: list[int | str]
    #: The status each document of a bulk request gets while ``reject`` is set.
    reject_status: int

    def __init__(self) -> None:
        self.templates = {}
        self.docs = []
        self.ids = {}
        self.reject = False
        self.faults = []
        self.reject_status = 400
        store = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version: ClassVar[str] = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _reply(self, doc: dict[str, Any]) -> None:
                body = json.dumps(doc).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _body(self) -> bytes:
                return self.rfile.read(int(self.headers.get("Content-Length") or 0))

            def _fault(self) -> str | None:
                """Answer with the next fault; None when the request goes on."""
                fault = store.faults.pop(0) if store.faults else None
                if fault is None or fault == "late":
                    return fault
                self.send_response(200 if fault == "cut" else int(fault))
                self.send_header("Content-Length", "500" if fault == "cut" else "0")
                self.end_headers()
                self.close_connection = True
                return "answered"

            def do_PUT(self) -> None:
                body = self._body()
                if self._fault() == "answered":
                    return
                store.templates[self.path] = json.loads(body)
                self._reply({"acknowledged": True})

            def do_POST(self) -> None:
                lines = self._body().decode().splitlines()
                fault = self._fault()
                if fault == "answered":
                    return
                items = []
                for action, doc in zip(lines[0::2], lines[1::2], strict=True):
                    meta = json.loads(action)["index"]
                    if store.reject:
                        error = {"type": "mapper_parsing_exception", "reason": "no"}
                        items.append(
                            {"index": {"status": store.reject_status, "error": error}}
                        )
                    else:
                        store.docs.append((meta["_index"], json.loads(doc)))
                        store.ids[meta["_id"]] = store.ids.get(meta["_id"], 0) + 1
                        items.append({"index": {"status": 201}})
                if fault == "late":
                    time.sleep(2.0)
                self._reply({"errors": store.reject, "items": items})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        """The base URL."""
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self) -> None:
        """Stop serving."""
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def opensearch() -> Iterator[FakeOpenSearch]:
    """A stand-in OpenSearch on a free port."""
    store = FakeOpenSearch()
    yield store
    store.close()


def writer_for(url: str) -> TruthWriter:
    """A writer whose background thread is stopped: the test flushes."""
    writer = TruthWriter(url, "cellar", "full")
    writer.stop.set()
    assert writer.thread is not None
    writer.thread.join(10)
    return writer


def test_the_template_maps_both_kinds_of_document() -> None:
    """One template covers the federates' documents and the ot-sim
    ground-truth module's (off in the range, but mapped in case it is turned
    on): dates, keywords to group by, and doubles."""
    template = index_template("cherrymountain-truth")
    assert template["index_patterns"] == ["cherrymountain-truth-*"]
    assert template["priority"] > 0
    props = template["template"]["mappings"]["properties"]
    assert props["@timestamp"] == {"type": "date"}
    assert props["federate"] == {"type": "keyword"}
    assert props["field"] == {"type": "keyword"} and props["value"] == {"type": "double"}
    # Without a rule OpenSearch maps an integer to a long and a fraction to a
    # 32-bit float, which rounds the clock's epoch seconds to 128 s.
    dynamic = [
        rule
        for entry in template["template"]["mappings"]["dynamic_templates"]
        for rule in entry.values()
    ]
    assert {rule["match_mapping_type"]: rule["mapping"] for rule in dynamic} == {
        "long": {"type": "double"},
        "double": {"type": "double"},
    }
    # Two events may give one parameter different types.
    assert props["event"]["properties"]["params"] == {"type": "flat_object"}


def test_the_writer_puts_the_template_then_the_documents(opensearch: FakeOpenSearch) -> None:
    """The template goes first, once; the documents follow in bulk."""
    fed = build(HelicsConfig.load(FULL), "cellar")
    writer = writer_for(opensearch.url)
    for _ in range(3):
        writer.record(fed)
        fed.step(10.0)
    writer._flush()
    writer._flush()
    assert list(opensearch.templates) == ["/_index_template/cherrymountain-truth-cm"]
    assert len(opensearch.docs) == 3
    index, doc = opensearch.docs[0]
    assert index.startswith("cherrymountain-truth-cellar-")
    assert doc["federate"] == "cellar" and doc["t_s"] == 0.0
    assert doc["sim_time"].startswith("2026-07-15T04:30:00")
    assert abs(time.time() - dt.datetime.fromisoformat(doc["@timestamp"]).timestamp()) < 60.0


def test_documents_wait_while_opensearch_is_down(opensearch: FakeOpenSearch) -> None:
    """OpenSearch on sim-ctl starts after the federates do. Documents taken
    meanwhile are kept and sent once it answers; they used to be dropped."""
    fed = build(HelicsConfig.load(FULL), "cellar")
    url = opensearch.url
    writer = writer_for("http://127.0.0.1:9")  # the discard port: refused
    for _ in range(4):
        writer.record(fed)
        fed.step(10.0)
    writer._flush()
    assert not writer.template_done and writer.docs.qsize() == 4
    writer.endpoint = url
    writer._flush()
    assert writer.template_done and len(opensearch.docs) == 4
    # A batch that fails in transit is sent again, ahead of newer documents.
    writer.record(fed)
    writer.endpoint = "http://127.0.0.1:9"
    writer._flush()
    assert len(writer.retry) == 1 and len(opensearch.docs) == 4
    fed.step(10.0)
    writer.record(fed)
    writer.endpoint = url
    writer._flush()
    assert not writer.retry and len(opensearch.docs) == 6
    assert opensearch.docs[4][1]["t_s"] < opensearch.docs[5][1]["t_s"]


def test_rejected_documents_are_logged(
    opensearch: FakeOpenSearch, caplog: pytest.LogCaptureFixture
) -> None:
    """A _bulk request succeeds even when OpenSearch rejects its documents;
    the writer logs the count and the first reason."""
    fed = build(HelicsConfig.load(FULL), "cellar")
    writer = writer_for(opensearch.url)
    writer.record(fed)
    opensearch.reject = True
    with caplog.at_level("WARNING"):
        writer._flush()
    assert "rejected 1 of 1 documents" in caplog.text
    assert "mapper_parsing_exception" in caplog.text


@pytest.mark.parametrize("fault", [429, 500, 503, "cut"])
def test_a_temporary_error_keeps_the_template_and_the_documents(
    opensearch: FakeOpenSearch, fault: int | str
) -> None:
    """An overloaded OpenSearch, or a reply that breaks off, is not a refusal:
    the template used to be given up for good and the batch thrown away."""
    fed = build(HelicsConfig.load(FULL), "cellar")
    writer = writer_for(opensearch.url)
    writer.record(fed)
    opensearch.faults = [fault]
    writer._flush()
    assert not writer.template_done and not opensearch.templates
    opensearch.faults = []
    writer._flush()
    assert writer.template_done and len(opensearch.docs) == 1
    fed.step(10.0)
    writer.record(fed)
    opensearch.faults = [fault]
    writer._flush()
    assert len(writer.retry) == 1 and len(opensearch.docs) == 1
    writer._flush()
    assert not writer.retry and len(opensearch.docs) == 2


def test_a_refused_batch_and_an_endless_temporary_error_are_given_up(
    opensearch: FakeOpenSearch,
) -> None:
    """A 400 drops the batch at once, and a 429 that does not end (a full disk)
    after MAX_TRIES, for the request and for one document of it: newer documents
    must not wait behind the batch for the rest of the run."""
    fed = build(HelicsConfig.load(FULL), "cellar")
    writer = writer_for(opensearch.url)
    writer._flush()
    writer.record(fed)
    opensearch.faults = [503, 400]
    writer._flush()
    assert writer.retry
    writer._flush()
    assert not writer.retry and not opensearch.docs

    def flushes_until_dropped() -> int:
        fed.step(10.0)
        writer.record(fed)
        for n in range(1, 2 * MAX_TRIES):
            writer._flush()
            if not writer.retry:
                return n
        return 0

    opensearch.faults = [429] * MAX_TRIES
    assert flushes_until_dropped() == MAX_TRIES
    opensearch.reject, opensearch.reject_status = True, 429
    assert flushes_until_dropped() == MAX_TRIES
    opensearch.reject = False
    assert flushes_until_dropped() == 1 and len(opensearch.docs) == 1


def test_a_batch_sent_twice_is_stored_once(opensearch: FakeOpenSearch) -> None:
    """OpenSearch stores a batch and answers after the writer stopped waiting.
    The batch goes again with the same ids, so it overwrites itself."""
    fed = build(HelicsConfig.load(FULL), "cellar")
    writer = writer_for(opensearch.url)
    writer._flush()
    for _ in range(3):
        writer.record(fed)
        fed.step(10.0)
    opensearch.faults = ["late"]
    writer._flush(timeout=0.5)
    assert len(writer.retry) == 3
    writer._flush()
    assert not writer.retry and len(opensearch.docs) == 6
    assert len(opensearch.ids) == 3


def test_close_never_raises(opensearch: FakeOpenSearch) -> None:
    """close() runs while the federate leaves the federation, and a reply that
    broke off used to end that early."""
    writer = TruthWriter(opensearch.url, "cellar", "full")
    writer.record(build(HelicsConfig.load(FULL), "cellar"))
    opensearch.faults = ["cut", "cut"]
    writer.close()
    assert writer.thread is not None and not writer.thread.is_alive()


@pytest.mark.parametrize("name", ["brewhouse", "utilities", "packaging", "power", "building"])
def test_values_keep_their_type_when_a_plc_writes(name: str) -> None:
    """ot-sim sends a coil write as 1.0. The published value, and so the
    ground-truth document, stays a boolean for a boolean publication and a
    float for a double one, whoever wrote the command."""
    cfg = HelicsConfig.load(FULL)
    fed = build(cfg, name)
    fed.step(float(cfg.federates[name].period_s))
    types = {p.key: p.type for p in cfg.federates[name].publications}

    def check() -> None:
        for key, value in fed.values().items():
            want = bool if types[key] == "boolean" else str if types[key] == "string" else float
            assert type(value) is want, (key, value)

    check()
    writes = [{"tag": tag, "value": 1.0} for tag in cfg.federates[name].accepted_updates]
    assert fed.handle_message(json.dumps(writes))
    fed.step(float(cfg.federates[name].period_s))
    check()


def test_the_event_api_listens_on_loopback_only() -> None:
    """It starts leaks and outages without a login. Exercise staff reach it through
    phenix's tunnel; no host of the range may (DESIGN.md §15.3)."""
    fed = build(HelicsConfig.load(FULL), "weather")
    assert isinstance(fed, WeatherFederate)
    fed.settings.event_api_port = 0
    assert fed.start_api("full") > 0
    assert fed.api is not None and fed.api.server is not None
    try:
        assert fed.api.server.server_address[0] == "127.0.0.1"
    finally:
        fed.api.close()


def test_health_tells_a_running_federate_from_a_waiting_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The API answers before the HELICS federation starts and after it
    stalls; ``status`` is ``ok`` only while the federate steps."""
    api = EventApi("full")
    assert api.health()["status"] == "starting"
    assert api.health()["step_age_s"] is None
    api.update("2026-07-15T04:30:01-06:00", Kpis())
    health = api.health()
    assert health["status"] == "ok" and health["sim_time"] == "2026-07-15T04:30:01-06:00"
    now = time.time()
    monkeypatch.setattr(simctl.time, "time", lambda: now + simctl.STALLED_AFTER_S + 5.0)
    assert api.health()["status"] == "stalled"
    assert api.health()["step_age_s"] > simctl.STALLED_AFTER_S


def test_health_names_the_federates_that_went_silent() -> None:
    """HELICS lets the others run on without a federate that has gone. The
    weather federate hears from every other one each period, so it reports the
    quiet ones, and the API refuses an event nobody would receive."""
    cfg = HelicsConfig.load(FULL)
    fed = build(cfg, "weather")
    assert isinstance(fed, WeatherFederate)
    others = set(cfg.federates) - {"weather"}
    assert {s.key.partition("/")[0] for s in fed.cfg.subscriptions} == others
    fed.api = EventApi("full", fed.vessels())
    fed.step(1.0)
    assert fed.api.health()["status"] == "ok"  # offline: run() never set `heard`
    fed.heard = dict.fromkeys(others, 0.0)
    fed.peer_periods["building"] = 10.0
    while fed.t < 60.0:
        for name in others - {"power"}:
            if fed.t % fed.peer_periods[name] == 0:
                fed.heard[name] = fed.t
        fed.step(1.0)
        if fed.t == 5.0:
            assert fed.api.health()["status"] == "ok"
    health = fed.api.health()
    assert health["status"] == "degraded" and set(health["silent"]) == {"power"}
    assert fed.state().silent == ["power"]
    with pytest.raises(
        TargetSilentError, match="power federate has sent nothing for 59 s"
    ):
        fed.api.accept({"event": "utility-breaker", "action": "open"})
    assert fed.api.accept({"event": "jam"}).target == "packaging"
    fed.heard["power"] = fed.t
    fed.step(1.0)
    assert fed.api.health()["status"] == "ok"
    assert (
        fed.api.accept({"event": "utility-breaker", "action": "open"}).target == "power"
    )
