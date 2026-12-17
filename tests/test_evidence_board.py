"""Check the loopback boundary and downloads without a browser or a model."""

import io
import json
import tempfile
import unittest
from threading import Event
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from myrmia import Client
from myrmia.delivery import digest
from tests.test_evidence import Model


class BoardModel(Model):
    def reply(self, q):
        if q["role"] == "answer" and "Ownership?" in q["question"]:
            return "Mira owns the photograph. | A"
        return super().reply(q)


class QueryModel(BoardModel):
    def reply(self, q):
        if q["role"] == "read" and q["node"] == 1:
            return "FIND born"
        if q["role"] in ("respond", "continue"):
            return "The biography gives a birthplace."
        return super().reply(q)


class ReportModel(BoardModel):
    counter = 0

    def reply(self, q):
        if q["role"] in ("event_select", "report_challenge"):
            return "YES"
        if q["role"] == "report_memory":
            return "The current event is supported."
        if q["role"] == "section":
            self.counter += 1
            return f"This is section {self.counter}. The event ends."
        roles = {
            "read": "Event | A",
            "event_check": "YES",
            "event_merge": "Events",
            "section_check": "YES",
            "review": "YES",
            "report_check": "YES",
        }
        return roles[q["role"]] if q["role"] in roles else super().reply(q)


class EvidenceBoard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = Client(tmp.name)
        self.addCleanup(client.close)
        board = client.board()
        self.url = board.__enter__().rstrip("/") + "/api/complete/"
        self.addCleanup(board.__exit__, None, None, None)
        self.reader = client.complete_reader
        self.reader.native_factory = BoardModel

    def stage(self, **options):
        self.id = self.reader.stage(
            [
                ("<b>one</b>.txt", io.BytesIO(b"Mira owns the photograph.\r\n")),
                ("two.txt", io.BytesIO(b"Mira was born in Helsinki.")),
            ],
            worker="native",
            goal="Where was the owner born?",
            context=1024,
            operation="evidence",
            format="report",
            **options,
        )["id"]

    def page(self, kind, **kw):
        request = Request(
            self.url + "evidence",
            json.dumps(dict(id=self.id, kind=kind, **kw)).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=10) as response:
            return json.load(response)

    def export(self, kind):
        with urlopen(self.url + "export?id=" + self.id + "&kind=" + kind, timeout=10) as response:
            self.assertIn("attachment", response.headers["Content-Disposition"])
            self.assertEqual("no-store", response.headers["Cache-Control"])
            data = response.read()
            self.assertEqual(int(response.headers["Content-Length"]), len(data))
            return data

    def blocked(self):
        for kind in ("markdown", "manifest"):
            with self.assertRaises(HTTPError) as caught:
                self.export(kind)
            self.assertEqual(400, caught.exception.code)
        with self.assertRaises(HTTPError):
            self.page("sections")

    def test_round_trip_and_replay_guards(self):
        self.stage()
        self.blocked()
        self.reader.start(self.id)
        view = self.reader.wait(self.id)
        self.assertEqual("complete", view["status"], view["error"])
        first = self.page("sections", limit=1)
        self.assertEqual(1, first["next"])
        second = self.page("sections", after=first["next"])["items"][0]
        self.assertEqual("Helsinki", second["body"])
        decision = self.page("decision", key=second["decision"])["record"]
        check = self.page("call", key=decision["check"]["id"])["record"]
        self.assertIn("SUPPORTED", check["finding"])
        self.assertEqual(decision["id"], check["decisions"][0]["id"])
        unit = decision["sources"][0]
        source = self.page("source", key=unit["id"], limit=1)
        self.assertEqual("Mira owns the photograph.\r\n", source["record"]["text"])
        self.assertEqual(unit["hash"], digest(source["record"]["text"].encode()))
        self.assertTrue(source["next"])
        next_page = self.page("source", key=unit["id"], after=source["next"])
        self.assertIn(check["id"], [r["id"] for r in next_page["items"]])
        read = self.page("call", key=source["items"][0]["id"])
        writer = self.page("call", key=read["items"][0]["id"])
        self.assertIn(read["record"]["id"], [r["id"] for r in writer["record"]["inputs"]])
        calls = self.page("calls", limit=2)
        self.assertEqual(2, calls["next"])
        self.assertEqual(3, self.page("calls", after=calls["next"])["items"][0]["id"])
        for kind in ("relations", "messages", "issues", "decisions", "questions", "dissent"):
            self.assertLessEqual(len(self.page(kind, limit=1)["items"]), 1)
        for kind, kwargs in (
            ("calls", dict(limit=33)),
            ("sections", dict(after=100)),
            ("call", dict(key=999)),
            ("alter", {}),
        ):
            with self.assertRaises(HTTPError):
                self.page(kind, **kwargs)
        md = self.export("markdown")
        manifest = json.loads(self.export("manifest"))
        self.assertEqual(view["answer"].encode(), md)
        self.assertEqual(view["verification"], manifest["verification"])
        self.assertEqual(digest(md), manifest["sha256"])
        self.assertEqual(len(md), manifest["bytes"])
        for r in manifest["assertions"]:
            self.assertEqual(digest(md[r["start"] : r["end"]]), r["sha256"])
        with self.reader.connection(self.id) as db:
            db.execute("DELETE FROM ev_results WHERE id=1")
        self.blocked()
        with self.assertRaises(HTTPError):
            self.page("call", key=check["id"])

    def test_diagnostic_is_separate_from_publication(self):
        class Dispute(BoardModel):
            def reply(self, q):
                if q["role"] == "challenge":
                    return "A"
                return super().reply(q)

        self.reader.native_factory = Dispute
        self.stage()
        self.reader.start(self.id)
        view = self.reader.wait(self.id)
        self.assertEqual("unresolved", view["status"], view["error"])
        self.blocked()
        diagnostic = json.loads(self.export("diagnostic"))
        self.assertEqual(view["diagnostic"], diagnostic["diagnostic"])
        self.assertEqual("unresolved", diagnostic["status"])
        proposals = self.page("decisions")["items"]
        self.assertTrue(proposals)
        for proposal in proposals:
            self.assertNotIn("claim", proposal)
            record = self.page("decision", key=proposal["id"])["record"]
            self.assertNotIn("claim", record)
            call = self.page("call", key=record["proposal"]["id"])["record"]
            self.assertFalse({"prompt", "finding", "question", "receipt"} & call.keys())
        with self.reader.connection(self.id) as db:
            db.execute("DELETE FROM ev_verification")
        with self.assertRaises(HTTPError):
            self.export("diagnostic")

    def test_incremental_tree_reload_and_large_selection(self):
        self.stage()
        with self.reader.connection(self.id) as db:
            db.execute("UPDATE run SET root=1")
            db.executemany(
                "INSERT INTO nodes(id,role,parent,level) VALUES(?,'merge',?,?)",
                ((i, i // 2 or None, 13 - i.bit_length()) for i in range(1, 8192)),
            )

        def tile(seq, previous=None, node=None):
            body = dict(id=self.id, sequence=seq, previous=previous, node=node)
            with urlopen(
                Request(
                    self.url + "tile",
                    json.dumps(body).encode(),
                    headers={"Content-Type": "application/json"},
                ),
                timeout=10,
            ) as response:
                return json.load(response)

        first = tile(1)
        self.assertEqual(8191, first["total"])
        self.assertEqual(512, len(first["overview"]))
        self.assertEqual(3, len(first["nodes"]))
        second = tile(2, first["tile"])
        self.assertTrue(set(second).isdisjoint(first["tile"]["tags"]))
        with self.reader.connection(self.id) as db:
            db.execute("UPDATE nodes SET status='active' WHERE id=1")
        third = tile(3, second["tile"])
        self.assertEqual("active", third["nodes"][0]["status"])
        self.assertNotIn("files", third)
        gap = tile(5, third["tile"])
        self.assertTrue(set(first["tile"]["tags"]).issubset(gap))
        leaf = tile(6, gap["tile"], 8191)
        self.assertEqual([8191, 4095], [r["id"] for r in leaf["nodes"]])
        self.assertEqual([8191], [r["id"] for r in leaf["overview"]])

    def test_cross_branch_query(self):
        self.reader.native_factory = QueryModel
        self.stage()
        self.reader.start(self.id)
        view = self.reader.wait(self.id)
        self.assertEqual("complete", view["status"], view["error"])
        message = self.page("messages")["items"][0]
        self.assertEqual("FIND born", message["question"])
        self.assertEqual("The biography gives a birthplace.", message["reply"])
        self.assertNotEqual(message["answer"]["node"], message["subscriber"]["node"])
        call = self.page("call", key=message["answer"]["id"])["record"]
        self.assertEqual(1, call["sources"][0]["file"])

    def test_declined_exchange_keeps_the_exact_reply_with_a_warning(self):
        reply = "A I can't help with illegal activities."

        class Declined(QueryModel):
            def reply(self, q):
                if q["role"] == "continue":
                    return reply
                return super().reply(q)

        self.reader.native_factory = Declined
        self.stage()
        self.reader.start(self.id)
        view = self.reader.wait(self.id)
        self.assertEqual("complete", view["status"], view["error"])
        message = self.page("messages")["items"][0]
        self.assertIsNone(message["nonanswer"])
        self.assertEqual(message["reply"], "The biography gives a birthplace.")
        item = self.page("requests", key=1, limit=1)["items"][0]
        self.assertEqual(item["nonanswer"], "safety")
        self.assertEqual(item["reply"], reply)
        turn = next(t for t in self.page("calls")["items"] if t["role"] == "continue")
        self.assertEqual(self.page("call", key=turn["id"])["record"]["nonanswer"], "safety")
        node = self.reader.view(self.id, node=1)["nodes"][0]
        self.assertEqual(node["message_warnings"], ["safety"])
        self.assertEqual(node["messages"], ["FIND born\n" + reply])

    def test_legacy_shared_request_paginates_per_subscriber(self):
        from unittest.mock import patch
        from myrmia import ledger

        class Shared(QueryModel):
            def reply(self, q):
                if q["role"] == "read":
                    return "FIND born"
                if q["role"] == "respond":
                    return "I can't help with that."
                return super().reply(q)

        create = ledger.create

        def legacy(reader, db, cfg, sealed):
            cfg.update(revision=5, nested_requests=False)
            return create(reader, db, cfg, sealed)

        self.reader.native_factory = Shared
        with patch.object(ledger, "create", legacy):
            self.stage()
        self.reader.start(self.id)
        view = self.reader.wait(self.id)
        self.assertEqual(view["status"], "complete", view["error"])
        first = self.page("requests", limit=1)
        second = self.page("requests", limit=1, after=first["next"])
        rows = [page["items"][0] for page in (first, second)]
        self.assertEqual([row["node"] for row in rows], [1, 2])
        self.assertEqual(rows[0]["id"], rows[1]["id"])
        self.assertTrue(all(row["nonanswer"] and not row["final_reply"] for row in rows))

    def test_follow_typed_joins_and_revision_call_links(self):
        class Joins(BoardModel):
            def reply(self, q):
                roles = {
                    "advance": "NEXT",
                    "conclude": "Oslo",
                    "rival": "ONE",
                    "review": "YES",
                    "binding": "YES",
                }
                return roles[q["role"]] if q["role"] in roles else super().reply(q)

        self.reader.native_factory = Joins
        self.id = self.reader.stage(
            [
                ("input", io.BytesIO(b"Amber maps to Forest.")),
                ("output", io.BytesIO(b"Forest ends at Oslo.")),
            ],
            worker="native",
            operation="evidence",
            context=1024,
            goal="Where does Amber end?",
        )["id"]
        self.reader.start(self.id)
        view = self.reader.wait(self.id)
        self.assertEqual("complete", view["status"], view["error"])
        links = self.page("outgoing", key=1)
        edge = links["items"][0]
        self.assertEqual("join", edge["kind"])
        self.assertEqual(0, links["record"]["source"]["file"])
        self.assertEqual("binding", edge["call"]["role"])
        back = self.page("incoming", key=edge["dst"])
        self.assertEqual(links["items"], back["items"])
        self.assertEqual(1, back["record"]["source"]["file"])
        question = self.page("issues")["items"][0]
        history = self.page("history", key=question["id"])
        self.assertEqual("binding", history["items"][0]["parents"][0]["role"])
        item = self.page("sections")["items"][0]
        first = self.page("decision", key=item["decision"], limit=1)
        self.assertEqual(1, first["next"])
        second = self.page("decision", key=item["decision"], limit=1, after=first["next"])
        self.assertIsNone(second["next"])
        self.assertEqual(1, second["record"]["sources"][0]["file"])

    def test_long_report_does_not_enter_overview(self):
        self.reader.native_factory = ReportModel
        self.id = self.reader.stage(
            [("part.txt", io.BytesIO(f"Event {i} begins.".encode())) for i in range(6)],
            worker="native",
            context=1024,
            operation="evidence",
            format="report",
            goal="Summarize each event.",
            sections=6,
        )["id"]
        self.reader.start(self.id)
        view = self.reader.wait(self.id)
        self.assertEqual("complete", view["status"], view["error"])
        self.assertIsNone(view["answer"])
        self.assertNotIn("This is section 6.", json.dumps(view))
        events = self.page("events", limit=2)
        self.assertEqual(events["next"], 2)
        page = self.page("events", after=events["next"], query="PART.txt", limit=1)
        self.assertEqual(page["items"][0]["unit"]["file"], 2)
        self.assertEqual(page["items"][0]["verdict"]["role"], "event_check")
        self.assertEqual(page["items"][0]["note"]["role"], "read")
        self.assertNotIn(" | A", page["items"][0]["finding"])
        self.assertEqual([], self.page("events", query="| A")["items"])
        self.assertEqual([], self.page("events", query="%unmatched_")["items"])
        with self.assertRaises(HTTPError):
            self.page("events", query="x" * 513)
        first = self.page("sections", limit=4)
        self.assertEqual(4, first["next"])
        self.assertEqual(4, len(first["items"]))
        self.assertNotIn("This is section 6.", json.dumps(first))
        second = self.page("sections", after=first["next"])
        self.assertEqual(6, second["items"][-1]["section"]["id"])
        check = self.page("decision", key=second["items"][-1]["decision"])["record"]
        self.assertEqual("section_check", check["check"]["role"])
        self.assertEqual([6], check["outputs"])
        report = self.export("markdown")
        self.assertIn(b"This is section 6.", report)
        manifest = json.loads(self.export("manifest"))
        self.assertEqual(6, len(manifest["assertions"]))
        self.assertEqual(digest(report), manifest["sha256"])
        with self.reader.connection(self.id) as db:
            db.execute("DELETE FROM ev_sections WHERE id=3")
        self.blocked()

    def test_pending_requests_visible_without_publishing_drafts(self):
        release, ready = Event(), Event()

        class Pending(QueryModel):
            def reply(self, q):
                if q["role"] == "respond":
                    ready.set()
                    assert release.wait(10)
                return super().reply(q)

        self.reader.native_factory = Pending
        self.stage()
        self.reader.start(self.id)
        try:
            self.assertTrue(ready.wait(5))
            request = self.page("requests", limit=1)["items"][0]
            self.assertEqual((request["command"], request["status"]), ("FIND", "waiting"))
            self.assertNotIn("born", json.dumps(request))
            self.assertEqual(self.page("requests", key=request["node"])["items"][0], request)
        finally:
            release.set()
        self.reader.wait(self.id)
        self.assertEqual(self.page("requests")["items"][0]["status"], "answered")

    def test_tree_finished_while_scratchpad_waits(self):
        release, ready = Event(), Event()

        class Searching(QueryModel):
            def reply(self, q):
                if q["role"] == "search":
                    ready.set()
                    assert release.wait(10)
                return super().reply(q)

        self.reader.native_factory = Searching
        self.stage()
        self.reader.start(self.id)
        try:
            self.assertTrue(ready.wait(5))
            live = self.reader.view(self.id)
            self.assertFalse(live["native_worker"])
            self.assertEqual(live["total"], live["done"])
            self.assertEqual(1, live["activity"]["pending"])
            self.assertEqual(1, live["activity"]["in_flight"])
            self.assertEqual(live["calls"] - 1, live["activity"]["accepted"])
            self.assertEqual("FIND born", self.page("messages")["items"][0]["question"])
            self.blocked()
        finally:
            release.set()
        terminal = self.reader.wait(self.id)
        self.assertEqual(0, terminal["activity"]["pending"])
        self.assertEqual(0, terminal["activity"]["in_flight"])
        self.assertEqual(terminal["calls"], terminal["activity"]["accepted"])
