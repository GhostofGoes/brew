"""Ground truth to the in-experiment OpenSearch on sim-ctl (DESIGN.md §9.5).

Each federate writes its true state (every published value plus model state
from :meth:`Federate.truth`) every ``interval_s`` federate seconds to the
index ``<index_base>-<federate>-<YYYY.MM.DD>`` through the OpenSearch
(Elasticsearch-compatible) ``_bulk`` API. ``values`` holds what the federate
published in that step, measurement noise included; the noise-free state is
beside it.

**Events.** A scenario event has documents of its own, written when it happens
(the ``event`` object: ``id``, ``type``, ``params``, ``target``, ``state``):
one from the weather federate when the event API accepts it (``accepted``), and
one from the federate that owns it, when that changes its model (``applied``)
or cannot use the event (``dropped``). An event that is accepted and never
applied did not reach its federate.

**Time.** ``@timestamp`` is the wall clock (UTC) when the document was taken,
and so is the date in the index name: the same clock Malcolm and Wazuh
stamp their records with, so "what happened" and
"what was observed" line up without a conversion, and the Grafana dashboard's
default range (around now) shows the run. The simulated date and time is in
``sim_time`` and the federate seconds in ``t_s``.

**Mapping.** Before its first write the writer puts an index template for
``<index_base>-*``. It covers this module's documents and those of the ot-sim
ground-truth module, which the range leaves off (DESIGN.md 9.5) but which
would use the same index base if someone turned it on: ``@timestamp`` is a date
(the ot-sim module sends epoch milliseconds, which map to a number without a
template), ``federate``, ``source``, ``field``, and an event's fields are
keywords (a dashboard groups by them), an event's parameters are one
``flat_object`` (two events may give the same name different types), and every
number is a double (a value first seen as ``0`` would otherwise make the field
an integer and truncate what follows, and one with a fraction a 32-bit float).
The ot-sim module's own template uses an Elasticsearch-only type and OpenSearch
refuses it; this one has a higher priority in any case.

Writes happen in a background thread, so a slow or absent OpenSearch never
stalls the HELICS real-time loop. A batch that cannot be sent (OpenSearch is
still starting, or restarting) is kept and sent again; the oldest documents
are dropped only when the buffer is full. What OpenSearch answers with a
temporary error (429, 5xx) is sent again too, :data:`MAX_TRIES` times: a full
disk answers that way until somebody frees space, and the batch would hold up
everything behind it. Every document has an ``_id``, so one that is sent twice
is stored once. Documents OpenSearch refuses are logged with its reason.
"""

from __future__ import annotations

import datetime as dt
import http.client
import json
import logging
import queue
import threading
import urllib.error
import urllib.request
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from collections.abc import Mapping

    from cherrymountain_sim.federate import EventRecord, Federate, GroundTruthConfig

LOG: logging.Logger = logging.getLogger("cherrymountain_sim.groundtruth")
#: Documents buffered before the oldest are dropped.
MAX_BUFFER: int = 10000
#: Documents in one ``_bulk`` request.
BATCH: int = 500
#: HTTP statuses of a request, or of one document in a ``_bulk`` reply, that mean
#: "not now".
TEMPORARY: frozenset[int] = frozenset({429, 500, 502, 503, 504})
#: Times a batch (or the template) is sent while the answer is a temporary error.
MAX_TRIES: int = 10
#: Seconds to wait for an answer: OpenSearch creates the day's index during the
#: first ``_bulk``, on a sim-ctl that boots with twenty other VMs.
SEND_TIMEOUT_S: float = 30.0
#: ... and when the federate ends (its unit gives it 45 s, TimeoutStopSec).
CLOSE_TIMEOUT_S: float = 5.0
#: Priority of the index template (the ot-sim module's has none, which is 0).
TEMPLATE_PRIORITY: int = 100

#: Index, document id, document.
type Item = tuple[str, str, dict[str, Any]]


def index_template(index_base: str) -> dict[str, Any]:
    """The index template for ``<index_base>-*`` (see the module docstring)."""
    return {
        "index_patterns": [f"{index_base}-*"],
        "priority": TEMPLATE_PRIORITY,
        "template": {
            "settings": {"number_of_replicas": 0},
            "mappings": {
                "dynamic_templates": [
                    {
                        "numbers_are_doubles": {
                            "match_mapping_type": "long",
                            "mapping": {"type": "double"},
                        }
                    },
                    # OpenSearch maps these to a 32-bit float by itself.
                    {
                        "fractions_are_doubles": {
                            "match_mapping_type": "double",
                            "mapping": {"type": "double"},
                        }
                    },
                ],
                "properties": {
                    "@timestamp": {"type": "date"},
                    "sim_time": {"type": "date"},
                    "federate": {"type": "keyword"},
                    "variant": {"type": "keyword"},
                    "t_s": {"type": "double"},
                    "event": {
                        "properties": {
                            "id": {"type": "keyword"},
                            "type": {"type": "keyword"},
                            "state": {"type": "keyword"},
                            "target": {"type": "keyword"},
                            "params": {"type": "flat_object"},
                        }
                    },
                    # The ot-sim ground-truth module's documents.
                    "source": {"type": "keyword"},
                    "field": {"type": "keyword"},
                    "value": {"type": "double"},
                },
            },
        },
    }


class TruthWriter:
    """Buffers ground-truth documents and bulk-indexes them."""

    endpoint: str | None
    index_base: str
    federate: str
    variant: str
    interval_s: float
    next_t: float
    docs: queue.Queue[Item]
    #: A batch that could not be sent, to send again before anything newer.
    retry: list[Item]
    #: Times in a row OpenSearch answered with a temporary error.
    tries: int
    template_done: bool
    thread: threading.Thread | None
    stop: threading.Event

    def __init__(
        self,
        endpoint: str | None,
        federate: str,
        variant: str,
        index_base: str = "cherrymountain-truth",
        interval_s: float = 10.0,
    ) -> None:
        self.endpoint = endpoint.rstrip("/") if endpoint else None
        self.index_base = index_base
        self.federate = federate
        self.variant = variant
        self.interval_s = interval_s
        self.next_t = 0.0
        self.docs = queue.Queue(MAX_BUFFER)
        self.retry = []
        self.tries = 0
        self.template_done = False
        self.stop = threading.Event()
        self.thread = None
        if self.endpoint:
            self.thread = threading.Thread(target=self._loop, name="truth", daemon=True)
            self.thread.start()

    @classmethod
    def of(
        cls, cfg: GroundTruthConfig | None, federate: str, variant: str
    ) -> TruthWriter:
        """A writer for helics.json's ``ground_truth`` (inactive when absent)."""
        if cfg is None:
            return cls(None, federate, variant)
        return cls(cfg.endpoint, federate, variant, cfg.index_base)

    def _item(
        self, fed: Federate, wall: dt.datetime, content: Mapping[str, Any]
    ) -> Item:
        """A document with ``content``, stamped with the wall clock ``wall``."""
        stamp = wall.isoformat()
        doc = {
            "@timestamp": stamp,
            "sim_time": fed.now.isoformat(),
            "federate": self.federate,
            "variant": self.variant,
            "t_s": fed.t,
            **content,
        }
        return (
            f"{self.index_base}-{self.federate}-{wall:%Y.%m.%d}",
            f"{self.federate}-{stamp}",
            doc,
        )

    def document(
        self,
        fed: Federate,
        wall: dt.datetime | None = None,
        values: Mapping[str, Any] | None = None,
    ) -> Item:
        """The federate's current state, stamped with the wall clock ``wall``
        (now, UTC, when not given). ``values`` are the ones it published in
        this step: reading them again would draw new measurement noise."""
        truth = fed.truth()
        if values is not None:
            truth["values"] = dict(values)
        return self._item(fed, wall or dt.datetime.now(dt.UTC), truth)

    def event_document(
        self, fed: Federate, record: EventRecord, wall: dt.datetime | None = None
    ) -> Item:
        """What ``fed`` did with one scenario event."""
        ev = record.event
        content = {
            "event": {
                "id": ev.id,
                "type": ev.type,
                "state": record.state,
                "target": record.target,
                "params": ev.params,
            }
        }
        index, doc_id, doc = self._item(fed, wall or dt.datetime.now(dt.UTC), content)
        return index, f"{doc_id}-{ev.id}-{record.state}", doc

    def record(self, fed: Federate, values: Mapping[str, Any] | None = None) -> None:
        """Queue the scenario events since the last call, and every
        ``interval_s`` federate seconds the federate's state."""
        events, fed.event_log = fed.event_log, []
        if self.endpoint is None:
            return
        for event in events:
            self._queue(self.event_document(fed, event))
        if fed.t < self.next_t:
            return
        self.next_t = fed.t + self.interval_s
        self._queue(self.document(fed, values=values))

    def _queue(self, item: Item) -> None:
        """Queue one document, in place of the oldest when the buffer is full."""
        try:
            self.docs.put_nowait(item)
        except queue.Full:
            # The flush thread may drain the queue
            # between the two calls, so neither may raise into the sim loop.
            try:
                self.docs.get_nowait()
            except queue.Empty:
                pass
            try:
                self.docs.put_nowait(item)
            except queue.Full:
                pass

    @staticmethod
    def bulk_body(items: list[Item]) -> bytes:
        """NDJSON body of a ``_bulk`` request."""
        lines = []
        for index, doc_id, doc in items:
            lines.append(json.dumps({"index": {"_index": index, "_id": doc_id}}))
            lines.append(json.dumps(doc, default=str))
        return ("\n".join(lines) + "\n").encode()

    def _send(
        self, method: str, path: str, body: bytes, ctype: str, timeout: float
    ) -> tuple[Literal["ok", "refused", "busy", "unreachable"], bytes]:
        """One request to OpenSearch: ``ok`` with the reply, ``refused`` or
        ``busy`` (an HTTP error, for good or temporary) with the reply, or
        ``unreachable`` with the reason."""
        req = urllib.request.Request(  # noqa: S310 - http to the MGMT OpenSearch
            f"{self.endpoint}{path}",
            data=body,
            headers={"Content-Type": ctype},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                return "ok", resp.read()
        except urllib.error.HTTPError as exc:
            state: Literal["busy", "refused"] = (
                "busy" if exc.code in TEMPORARY else "refused"
            )
            try:
                reason = exc.read()[:500]
            except (OSError, http.client.HTTPException):
                reason = b""
            return state, f"HTTP {exc.code} ".encode() + reason
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            return "unreachable", (str(exc) or type(exc).__name__).encode()

    def _give_up(self) -> bool:
        """Count a temporary error; True after :data:`MAX_TRIES` in a row."""
        self.tries += 1
        if self.tries < MAX_TRIES:
            return False
        self.tries = 0
        return True

    def _put_template(self, timeout: float) -> bool:
        """Put the index template; False while OpenSearch cannot take it. A
        refusal is logged and not tried again (the writes then go ahead with
        OpenSearch's own mapping)."""
        body = json.dumps(index_template(self.index_base)).encode()
        path = f"/_index_template/{self.index_base}-cm"
        state, reply = self._send("PUT", path, body, "application/json", timeout)
        if state == "unreachable" or (state == "busy" and not self._give_up()):
            LOG.info(
                "ground truth: OpenSearch is not ready yet: %s",
                reply.decode(errors="replace"),
            )
            return False
        if state != "ok":
            LOG.warning("ground truth: index template refused: %s", reply.decode(errors="replace"))
        self.tries = 0
        return True

    def _flush(self, timeout: float = SEND_TIMEOUT_S) -> None:
        """Send one batch: the documents to retry, filled up to :data:`BATCH`
        from the queue. What cannot be sent now is kept for the next call."""
        if not self.template_done:
            self.template_done = self._put_template(timeout)
            if not self.template_done:
                return
        while len(self.retry) < BATCH:
            try:
                self.retry.append(self.docs.get_nowait())
            except queue.Empty:
                break
        items = self.retry
        if not items:
            return
        body = self.bulk_body(items)
        state, reply = self._send(
            "POST", "/_bulk", body, "application/x-ndjson", timeout
        )
        if state == "unreachable" or (state == "busy" and not self._give_up()):
            LOG.warning(
                "ground truth: %d documents kept to send again: %s",
                len(items),
                reply.decode(errors="replace"),
            )
            return
        self.retry = []
        if state != "ok":
            self.tries = 0
            LOG.warning(
                "ground truth: %d documents refused: %s",
                len(items),
                reply.decode(errors="replace"),
            )
            return
        self._log_item_errors(reply, len(items))
        busy = self._busy_items(reply, items)
        if busy and not self._give_up():
            LOG.warning("ground truth: %d of them kept to send again", len(busy))
            self.retry = busy
        else:
            self.tries = 0

    @staticmethod
    def _busy_items(reply: bytes, items: list[Item]) -> list[Item]:
        """The documents a ``_bulk`` reply reports with a temporary error."""
        try:
            entries = json.loads(reply)["items"]
            return [
                item
                for item, entry in zip(items, entries, strict=True)
                if entry["index"].get("status") in TEMPORARY
            ]
        except (ValueError, KeyError, TypeError, AttributeError):
            return []

    @staticmethod
    def _log_item_errors(reply: bytes, sent: int) -> None:
        """Log the documents a ``_bulk`` reply reports as failed (a mapping
        conflict, a full disk): the request itself succeeds either way."""
        try:
            doc = json.loads(reply)
        except ValueError:
            return
        if not isinstance(doc, dict) or not doc.get("errors"):
            return
        failed = [
            entry.get("index", {}).get("error")
            for entry in doc.get("items", [])
            if isinstance(entry, dict) and entry.get("index", {}).get("error")
        ]
        if failed:
            LOG.warning(
                "ground truth: OpenSearch rejected %d of %d documents; first reason: %s",
                len(failed),
                sent,
                json.dumps(failed[0])[:300],
            )

    def _loop(self) -> None:
        while not self.stop.wait(5.0):
            try:
                self._flush()
            except Exception:
                # The writer must outlive any one bad batch or reply.
                LOG.exception("ground truth: flush failed")
                self.retry = []

    def close(self) -> None:
        """Stop the thread and send what is left, waiting at most three times
        :data:`CLOSE_TIMEOUT_S` (the thread, the template, the documents). Never
        raises: the federate has more to close."""
        self.stop.set()
        if self.thread is None:
            return
        self.thread.join(CLOSE_TIMEOUT_S)
        if self.thread.is_alive():
            LOG.warning(
                "ground truth: a request is still open, so the last documents are not sent"
            )
            return
        try:
            self._flush(CLOSE_TIMEOUT_S)
        except Exception:
            LOG.exception("ground truth: the last flush failed")
