"""Project guide and command compatibility on synthetic text, without a live worker."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks.spending import measured_access as measured, scripted_access as sim
from myrmia import project


class Access(unittest.TestCase):
    def test_direct_commands(self):
        with TemporaryDirectory() as tmp:
            source = sim.Source("Which entry?", "Hi\nCafé\nMarch\n")
            space = sim.Workspace(Path(tmp) / "data", source=source, common_parser=True)
            for command in (
                '{"read":0,"read":0}',
                '{"read":0,"notes":0}',
                '{"read":0,"query":"Café"}',
                '{"read":0,"offset":999}',
                '{"read":0,"find":""}',
            ):
                self.assertIn("error", space.execute("MYRMIA " + command))
            self.assertEqual(space.execute('MYRMIA {"read":0,"find":"Café"}')["start"], 3)
            self.assertIn("error", space.execute('MYRMIA {"find":"Café","read":0}'))
            self.assertEqual(space.execute('MYRMIA {"read":0,"offset":7}')["text"], "é\nMarch\n")
            self.assertEqual(
                space.execute('MYRMIA {"outline":0,"start":3,"end":8}')["ranges"], [[3, 8, "Café"]]
            )
            self.assertEqual(
                space.execute('MYRMIA {"list":0,"prefix":"log"}')["files"][0][1], "log.txt"
            )
            self.assertNotIn("error", space.execute('MYRMIA {"note":"first entry in log"}'))
            self.assertIn("first entry in log", str(space.execute('MYRMIA {"notes":0}')))
            old = sim.Workspace(Path(tmp) / "archive")
            self.assertNotIn("error", old.execute('MYRMIA {"read":0,"query":"Café"}'))

    def test_interruption_after_tool(self):
        observed = []

        def record(kind, value):
            observed.append((kind, value))
            if kind == "result":
                raise RuntimeError("observation interrupted")

        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            sim.direct(
                [sim.TOOLS[2]],
                project.CompactGuide.HELP,
                {},
                True,
                source=sim.Source("Read this", "Hello"),
                common_parser=True,
                record=record,
            )
        self.assertEqual([k for k, v in observed], ["operation", "result"])
        self.assertEqual(observed[-1][1]["text"], "Hello")

    def test_previously_saved_guide(self):
        class Session:
            files = [0]
            request = dict(options=dict(project_guide=1))

            def events(self, kind):
                if kind == "requirements":
                    return [dict(data=dict(output="reviewed response", reviewed_text_only=True))]
                return []

        session = Session()
        with patch.object(project, "GUIDE_VERSION", 0):
            self.assertTrue(project.compact_guide(session))
        with patch.object(project, "GUIDE_VERSION", 1):
            session.request["options"].clear()
            self.assertFalse(project.compact_guide(session))

    def test_scripted_planner_falls_back(self):
        for version in (0, 1):
            with patch.object(project, "GUIDE_VERSION", version):
                case = measured.client(sim.TOOLS)
            trace = case["trace"]
            self.assertEqual(trace["request"]["options"].get("project_guide", 0), version)
            self.assertEqual(
                [e["data"]["fields"] for e in trace["events"] if e["kind"] == "draft"], [None]
            )
            self.assertEqual(case["result"], dict(text=sim.ANSWER))


class Preview(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "files"

    def test_sweep_exact_bytes(self):
        raw = sim.LOG.encode()
        files = project.snapshot(self.root, [("log.txt", raw)])
        empty = dict(count=1, files=[[0, "log.txt", len(raw), "text"]], next=None, samples=[])

        def cost(obj):
            return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())

        # Exhaustive oracle, independent of the product's prefix search.
        sizes = [cost(dict(id=0, start=0, text=sim.LOG[:i], next=i)) + 1 for i in range(1801)]
        failures = []
        for size in range(300, 1801):
            old = json.loads(project.overview(self.root, files, size))
            content = project.overview(self.root, files, size, fit_prefix=True)
            self.assertLessEqual(len(content.encode()), size)
            new = json.loads(content)
            if old["samples"]:
                self.assertEqual(old, new)
            else:
                failures.append(size)
                n = max(i for i, x in enumerate(sizes) if x <= size - cost(empty) - 20)
                self.assertEqual(new["samples"], [dict(id=0, start=0, text=sim.LOG[:n], next=n)])
        self.assertEqual(failures, list(range(837, 1801)))
        self.assertEqual(project.read(self.root, files[0]), raw)

    def test_unicode_overflow_and_selected_scope(self):
        raw = ('界😀a\u0301"\\/\t\n\x02' * 300).encode()
        files = project.snapshot(
            self.root, [("binary.dat", b"\0\xff"), ("other.txt", b"absent"), ("large.txt", raw)]
        )
        for size in range(245, 1800, 17):
            result = project.overview(self.root, files, size, {0, 2}, fit_prefix=True)
            self.assertLessEqual(len(result.encode()), size)
            data = json.loads(result)
            self.assertEqual([row[0] for row in data["files"]], [0, 2])
            if not data.get("samples"):
                self.assertLess(size, 250)
                continue
            (sample,) = data["samples"]
            self.assertEqual(sample["id"], 2)
            n = sample["next"]
            self.assertEqual(sample["text"].encode(), raw[:n])
            page = project.page(raw, n)
            self.assertEqual(page["start"], n)
            self.assertTrue(raw[n:].startswith(page["text"].encode()))
            empty = project.compact(dict(data, samples=[]))
            room = size - len(empty.encode()) - 20
            following = raw[n:].decode()[0]
            bigger = dict(sample, text=sample["text"] + following, next=n + len(following.encode()))
            self.assertGreater(len(project.compact(bigger).encode()) + 1, room)

    def test_overflow_does_not_expose_later_file(self):
        files = project.snapshot(self.root, [("a.txt", b"\1" * 255), ("b.txt", b"x" * 300)])
        old = project.overview(self.root, files, 1800)
        self.assertEqual(project.unseen(files, old, ""), {1: 62})
        new = project.overview(self.root, files, 1282, fit_prefix=True)
        self.assertEqual(project.unseen(files, new, ""), {0: 188, 1: 0})

    def test_discovery_and_offset_claims(self):
        records = "123456789012345678901234567890123456789\n" * 225
        explicit = (
            "Read log.txt at byte offset 0. Read log.txt at byte offset 40. What are the entries?"
        )
        broad = "What is recorded in the file?"
        for question, reads, success in (
            (explicit, [], False),
            (explicit, [1], False),
            (explicit, [1024], False),
            (explicit, [0], True),
            (explicit, [1, 0], True),
            (broad, [0], False),
            (broad, [1024], True),
        ):
            with self.subTest(question=question, reads=reads):
                server = measured.TestServer(
                    [
                        sim.DRAFT,
                        *[f'MYRMIA {{"read":0,"offset":{i}}}' for i in reads],
                        "1234",
                        *(['MYRMIA {"read":0,"offset":1}'] if len(reads) > 1 else []),
                        'PASS "1234"',
                    ],
                    True,
                )
                with measured.metadata(server), patch.object(project, "GUIDE_VERSION", 1):
                    c = sim.autonomous(
                        [], True, measured=server, source=sim.Source(question, records)
                    )
                help_text, view = sim.view(c["sent"][1])
                self.assertEqual(help_text, project.CompactGuide.HELP)
                self.assertGreater(view["samples"][0]["next"], 1024)
                self.assertEqual("text" in c["result"], success, c["result"])
                claims = [e["data"] for e in c["trace"]["events"] if e["kind"] == "source_read"]
                self.assertEqual(
                    [a["start"] for a in claims], reads if success or reads == [1] else []
                )
                self.assertTrue(all(bool(a["assigned"]) == (question == explicit) for a in claims))
                self.assertFalse(c["trace"]["balance"]["discrepancies"])

    def test_children_use_their_own_read_assignments(self):
        draft = json.dumps(
            dict(
                title="Compare dates",
                instructions="Identify both counts.",
                check="Both entries",
                max_calls=16,
                subtasks=[
                    dict(
                        goal=f"Read log.txt at byte offset {i}. Find the entry.",
                        check="Give the count.",
                    )
                    for i in (0, 9893)
                ],
            )
        )
        answer = [sim.ANSWER, sim.APPROVE]
        server = measured.TestServer(
            [draft, sim.TOOLS[2], *answer, sim.TOOLS[3], *answer, *answer], True
        )
        with patch.object(project, "GUIDE_VERSION", 1), measured.metadata(server):
            case = sim.autonomous([], True, measured=server)
        self.assertEqual(case["result"], dict(text=sim.ANSWER))
        claims = [e["data"] for e in case["trace"]["events"] if e["kind"] == "source_read"]
        self.assertEqual([c["start"] for c in claims], [0, 9893])
        for c in claims:
            self.assertTrue(c["assigned"].startswith(c["role"]["task"] + "/file-0-"))
        self.assertNotEqual(claims[0]["role"]["task"], claims[1]["role"]["task"])
        for i in (0, 1, 4, 7):
            self.assertEqual(sim.view(case["sent"][i])[0], project.CompactGuide.HELP)

    def test_updated_selection_after_reopen(self):
        from myrmia import Client, DocumentOptions
        from contextlib import nullcontext

        folder = self.root
        state = folder.parent / "state"
        folder.mkdir()
        for name in ("a", "b"):
            (folder / (name + ".txt")).write_text((name * 39 + "\n") * 225)
        server = measured.TestServer(
            [
                sim.DRAFT,
                'MYRMIA {"read":0,"offset":1500}',
                "aaaa",
                'PASS "aaaa"',
                'MYRMIA {"read":1,"offset":0}',
                "bbbb",
                'PASS "bbbb"',
            ],
            True,
        )
        with (
            measured.metadata(server),
            patch("myrmia.documents._get_json", return_value=server.rpc("/props")),
        ):
            with (
                Client(state) as c,
                patch.object(project, "GUIDE_VERSION", 1),
                patch.object(c._store, "transport_slot", return_value=nullcontext()),
            ):
                w = c.add_worker(str(sim.MODEL), endpoint=sim.ENDPOINT)
                answer = c.ask(
                    "What letters appear in these logs?",
                    project=folder,
                    worker=w,
                    documents=DocumentOptions(context=4096),
                    sole_model=True,
                    project_tokenizer="llama.cpp",
                )
                self.assertEqual(answer, "aaaa")
                rid = c.submissions()[0]["run_id"]
            with (
                Client(state) as c,
                patch.object(project, "GUIDE_VERSION", 0),
                patch.object(c._store, "transport_slot", return_value=nullcontext()),
            ):
                run = c.run(rid)
                run.resume("Use only b.txt. Read b.txt at byte offset 0.", max_calls=6).wait(8)
                trace = run.submission_trace()
                self.assertTrue(run.artifacts(), trace["run"]["error"])
                self.assertEqual(sim.view(server.sent[4])[0], project.CompactGuide.HELP)
                self.assertEqual([row[0] for row in sim.view(server.sent[4])[1]["files"]], [1])
                self.assertEqual(
                    [e["data"]["file"] for e in trace["events"] if e["kind"] == "source_read"],
                    [0, 1],
                )

    def test_single_funded_continuation(self):
        from myrmia import Client, DocumentOptions
        from contextlib import nullcontext

        folder = self.root
        folder.mkdir()
        (folder / "a.txt").write_text("a" * 180)
        for x in "bcde":
            (folder / (x * 240 + ".txt")).write_text("x" * 900)
        for q in (
            "Read a.txt at byte offset 179. What character is there?",
            "Read a.txt very carefully now. What character is there?",
        ):
            for v in (0, 1):
                with (
                    self.subTest(q=q, v=v),
                    Client(folder.parent / f"state-{v}-{'offset' in q}") as c,
                ):
                    worker = c.add_worker(str(sim.MODEL), endpoint=sim.ENDPOINT)
                    server = measured.TestServer(
                        [sim.DRAFT, 'MYRMIA {"read":0,"offset":179}', "a", 'PASS "a"'], True
                    )
                    with (
                        patch.object(project, "GUIDE_VERSION", v),
                        measured.metadata(server),
                        patch("myrmia.documents._get_json", return_value=server.rpc("/props")),
                        patch.object(c._store, "transport_slot", return_value=nullcontext()),
                    ):
                        answer = c.ask(
                            q,
                            worker=worker,
                            sole_model=True,
                            documents=DocumentOptions(context=4096),
                            project=folder,
                            project_tokenizer="llama.cpp",
                            max_calls=4,
                        )
                    t = c.trace(c.submissions()[0]["id"])
                    self.assertEqual(answer, "a")
                    self.assertEqual(t["balance"]["uncommitted"], 0)
                    self.assertFalse(c._store.reads_due(t["run_id"]))
                    self.assertEqual(
                        [e["data"]["start"] for e in t["events"] if e["kind"] == "source_read"],
                        [179],
                    )
                    boundary = sim.view(server.sent[1])[1]["samples"][0]["next"]
                    self.assertEqual(boundary, (None if "offset" in q else 179) if v else 176)

    def test_ordinary_guides_on_excluded_routes(self):
        from contextlib import nullcontext
        from myrmia import Client, DocumentOptions, PromptError

        folder = self.root
        folder.mkdir()
        (folder / "log.txt").write_text(sim.LOG)
        for i, options in enumerate(
            (
                dict(format="text"),
                dict(plan=False),
                dict(check="answer"),
                dict(shared_pool=True),
                dict(preserve_recheck=True),
                dict(queue=True),
            )
        ):
            with self.subTest(options=options), Client(folder.parent / f"state-{i}") as c:
                worker = c.add_worker(str(sim.MODEL), endpoint=sim.ENDPOINT)
                server = measured.TestServer(
                    [sim.DRAFT, *sim.TOOLS, sim.ANSWER, sim.TOOLS[2], sim.APPROVE], True
                )
                with (
                    patch.object(project, "GUIDE_VERSION", 1),
                    measured.metadata(server),
                    patch("myrmia.documents._get_json", return_value=server.rpc("/props")),
                    patch.object(c._store, "transport_slot", return_value=nullcontext()),
                ):
                    invoke = c.submit_prompt if options.pop("queue", False) else c.ask
                    try:
                        invoke(
                            sim.BAY.question,
                            worker=worker,
                            sole_model=True,
                            documents=DocumentOptions(context=4096),
                            project=folder,
                            project_tokenizer="llama.cpp",
                            **options,
                        )
                    except PromptError:
                        # The scripted replies assume the ordinary planning path.
                        pass
                t = c.trace(c.submissions()[0]["id"])
                self.assertNotIn("project_guide", t["request"]["options"])
                self.assertTrue(server.sent)
                for payload in server.sent:
                    for message in payload["messages"]:
                        self.assertNotIn(project.CompactGuide.HELP, message["content"])

    def test_newly_incomplete_alternative(self):
        from myrmia import Client, DocumentOptions, PromptError
        from contextlib import nullcontext

        for i, (question, width, length, target, trim, accepted) in enumerate(
            (
                ("What do the files show?", 235, 181, 3, False, True),
                ("What does a.txt show?", 235, 181, 0, True, True),
                ("What do a.txt and e.txt show?", 201, 175, 4, True, False),
                ("What do a.txt and e.txt show?", 201, 175, 0, True, True),
                ("What does e.txt show?", 201, 175, 3, False, False),
                ("What does e.txt show?", 201, 175, 4, False, True),
            )
        ):
            folder = self.root / str(i)
            folder.mkdir(parents=True)
            for x in "abcd" if width == 235 else "abcde":
                (folder / ((x if x in "ae" else x * width) + ".txt")).write_text(x * length)
            offset = length - 1
            with (
                self.subTest(question=question, target=target),
                Client(self.root.parent / f"state-{i}") as c,
            ):
                worker = c.add_worker(str(sim.MODEL), endpoint=sim.ENDPOINT)
                server = measured.TestServer(
                    [sim.DRAFT, f'MYRMIA {{"read":{target},"offset":{offset}}}', "x", 'PASS "x"'],
                    True,
                )
                with (
                    patch.object(project, "GUIDE_VERSION", 1),
                    measured.metadata(server),
                    patch("myrmia.documents._get_json", return_value=server.rpc("/props")),
                    patch.object(c._store, "transport_slot", return_value=nullcontext()),
                ):
                    with nullcontext() if accepted else self.assertRaises(PromptError):
                        answer = c.ask(
                            question,
                            worker=worker,
                            sole_model=True,
                            documents=DocumentOptions(context=4096),
                            project=folder,
                            project_tokenizer="llama.cpp",
                            max_calls=4,
                        )
                t = c.trace(c.submissions()[0]["id"])
                if accepted:
                    self.assertEqual(answer, "x")
                self.assertEqual(bool(c._store.reads_due(t["run_id"])), not accepted)
                events = t["events"]
                self.assertEqual(
                    [e["data"]["file"] for e in events if e["kind"] == "source_read"],
                    [target] if accepted else [],
                )
                boundary = sim.view(server.sent[1])[1]["samples"][0]["next"]
                self.assertEqual(boundary, offset if trim else None)
                self.assertEqual(
                    [e["data"]["file"] for e in events if e["kind"] == "discovery_preview"],
                    [0] if trim else [],
                )

    def test_clarification_keeps_both_read_reservations(self):
        from myrmia import Client, DocumentOptions, PromptError
        from contextlib import nullcontext

        folder = self.root
        folder.mkdir()
        (folder / "a.txt").write_text("a" * 60)
        (folder / "b.txt").write_text("b" * 4000)
        for x, n in zip("cdefghij", [244, 171, 171, 8, 8, 8, 8, 8], strict=True):
            (folder / (x * (n - 4) + ".txt")).write_text("x" * 900)
        reads = ['MYRMIA {"read":1,"offset":3900}', 'MYRMIA {"read":0,"offset":59}']
        for first in (0, 1):
            server = measured.TestServer(
                [
                    sim.DRAFT,
                    'MYRMIA {"question":"What else?"}',
                    reads[first],
                    reads[1 - first],
                    "ab",
                    'PASS "ab"',
                ],
                True,
            )
            with (
                self.subTest(first=first),
                Client(folder.parent / f"state-{first}") as c,
                patch.object(project, "GUIDE_VERSION", 1),
                measured.metadata(server),
                patch("myrmia.documents._get_json", return_value=server.rpc("/props")),
                patch.object(c._store, "transport_slot", return_value=nullcontext()),
            ):
                worker = c.add_worker(str(sim.MODEL), endpoint=sim.ENDPOINT)
                with self.assertRaises(PromptError):
                    c.ask(
                        "Read b.txt at byte offset 3900. What letter is there?",
                        worker=worker,
                        project=folder,
                        sole_model=True,
                        documents=DocumentOptions(context=4096),
                        project_tokenizer="llama.cpp",
                        max_calls=10,
                    )
                run = c.run(c.submissions()[0]["run_id"])
                q = run.submission_trace()["pending"][0]
                run.respond(q["id"], "What about a.txt?").wait(8)
                t = run.submission_trace()
                self.assertFalse(c._store.reads_due(t["run_id"]))
                self.assertEqual(run.status, "completed")
                claims = [e["data"] for e in t["events"] if e["kind"] == "source_read"]
                self.assertEqual([x["file"] for x in claims], [1 - first, first])
                self.assertIsNone(claims[1 - first]["assigned"])
                self.assertTrue(claims[first]["assigned"].endswith("/file-1-0"))
                self.assertEqual(
                    [
                        e["data"]["retained"]
                        for e in t["events"]
                        if e["kind"] == "discovery_preview"
                    ],
                    [59],
                )

    def test_discovery_alternatives(self):
        from types import SimpleNamespace

        for i, lengths in enumerate(([244] * 4, [244, 171, 171, 8, 8, 8, 8, 8])):
            root = self.root / str(i)
            files = project.snapshot(
                root,
                [("a.txt", b"a" * 180)]
                + [(chr(98 + j) * (n - 4) + ".txt", b"x" * 900) for j, n in enumerate(lengths)],
            )

            def first(view):
                return json.loads(view)["samples"][0]["next"]

            self.assertEqual(first(project.overview(root, files, 1800)), (177, 49)[i])
            self.assertEqual(first(project.overview(root, files, 810)), 176)
            start = project.overview(root, files, 1327, fit_prefix=True)
            self.assertIsNone(first(start))
            for ids, goal, trim in (
                ([0, 1], "Read a.txt.", False),
                ([0], "Read a.txt.", True),
                (None, "What are these?", False),
                (None, "Use a.txt.", True),
            ):
                recorded = []
                session = SimpleNamespace(
                    files=files,
                    root=root,
                    request=dict(goal=goal, options={}),
                    event=lambda k, **kwargs: recorded.append(k),
                )
                view, floors = project.discovery_view(
                    session, start, None, {None: dict(files=ids)}, {}, {}, "root", "root"
                )
                self.assertEqual(first(view), 179 if trim else None)
                self.assertEqual(bool(recorded), trim)
                self.assertEqual(json.loads(view)["samples"][1:], json.loads(start)["samples"][1:])
                self.assertLessEqual(len(view.encode()), len(start.encode()))


class ScriptedBatch(unittest.TestCase):
    def setUp(self):
        from benchmarks.spending import compact_access as study

        # Reconstruct the archived version-zero control on either build.
        guide = patch("myrmia.project.GUIDE_VERSION", 0)
        self.addCleanup(guide.stop)
        guide.start()

        self.study = study
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.server = measured.TestServer([], True)
        self.frozen = dict(paths=study.offline())

    def exercise(self):
        from contextlib import nullcontext
        import time

        study = self.study
        study.probe.save(self.root / "props.json", dict(self.server.rpc("/props"), total_slots=1))
        study.probe.save(self.root / "start.json", dict(pid=1))
        log = self.root / "server.log"
        log.write_text("listening on")
        with (
            patch.object(study.probe, "service", return_value=nullcontext((self.server.rpc, log))),
            patch.object(study.probe, "owns_port", return_value=True),
            patch.object(Path, "home", return_value=self.root),
            measured.metadata(self.server),
        ):
            return study.batch(self.root, self.frozen, time.monotonic() + 90)

    def test_whole_schedule(self):
        result = self.exercise()
        self.assertEqual((result["simulated_replies"], result["leases"]), (92, 68))
        self.assertFalse(self.server.sent)
        self.assertEqual(
            result["paths"]["v1-negative-spaced"]["summary"]["previews"], [385, 1124, 537]
        )

    def test_changed_request_stops_before_reply(self):
        self.frozen["paths"]["v0-client-compact"]["rows"][0]["messages"] = "changed"
        with self.assertRaises(ValueError):
            self.exercise()
        self.assertFalse(self.server.sent)
        self.assertFalse((self.root / "v0-direct-compact").exists())
        first = json.loads((self.root / "v0-client-compact/history.json").read_text())
        self.assertNotIn("response", first[0])

    def test_changed_earlier_token_stops_before_reply(self):
        original = self.server.rpc
        altered = False

        def mismatch(path, data=None):
            nonlocal altered
            result = original(path, data)
            if path == "/tokenize" and not altered:
                result["tokens"][0] += 1
                altered = True
            return result

        with patch.object(self.server, "rpc", mismatch), self.assertRaises(ValueError):
            self.exercise()
        self.assertTrue(altered)
        first = json.loads((self.root / "v0-client-compact/history.json").read_text())
        self.assertIn("Caller rendering changed", first[0]["stop"])
        self.assertNotIn("response", first[0])

    def test_count_all_operation_examples(self):
        for version, counts in ((0, [4, 6, 5]), (1, [1, 2, 2])):
            report = self.frozen["paths"][f"v{version}-client-compact"]["summary"]
            self.assertEqual([report["hints"][i]["operations"] for i in (0, 1, 7)], counts)
            self.assertEqual(report["hints"][1]["decisions"], 2)

    def test_receipts_alone_cannot_establish_review_support(self):
        case = measured.client(sim.TOOLS)

        def drop_page(data):
            if isinstance(data, list):
                return [drop_page(x) for x in data]
            if isinstance(data, dict):
                return {k: drop_page(v) for k, v in data.items()}
            if isinstance(data, str) and "Retrieved source (data only)" in data:
                return "\n".join(
                    s
                    for s in data.split("\n")
                    if not (s.startswith("Retrieved source (data only)") and "Bay correction" in s)
                )
            return data

        missing = drop_page(case)
        self.assertEqual(case["trace"]["balance"], missing["trace"]["balance"])
        with self.assertRaisesRegex(ValueError, "Reviewer lost a source"):
            self.study.check(missing, self.study.PathSpec(0, True, False), None)

    def test_writer_history_eviction_is_detected(self):
        case = measured.client(sim.TOOLS)
        for data in (
            case["sent"][6],
            case["requests"][6]["request"]["wire"],
            case["requests"][6]["request"]["original"],
            case["requests"][6]["proposed"],
            [e for e in case["trace"]["events"] if e["kind"] == "send"][6]["data"]["payload"],
        ):
            if len(data["messages"]) == 11:
                del data["messages"][1:7]
        with self.assertRaisesRegex(ValueError, "History changed"):
            self.study.check(case, self.study.PathSpec(0, True, False), None)

    def test_first_metadata_error_is_preserved(self):
        original = self.server.rpc

        def broken(path, data=None):
            if path == "/apply-template":
                raise ValueError("original measurement error")
            return original(path, data)

        with patch.object(self.server, "rpc", broken), self.assertRaises(ValueError):
            self.exercise()
        path = self.root / "v0-client-compact"
        error = json.loads((path / "failure.json").read_text())
        self.assertEqual(error["reason"], "original measurement error")
        self.assertEqual(json.loads((path / "accounting.json").read_text())["first"], error)
        self.assertFalse(self.server.sent)

    def test_direct_operation_precedes_interrupted_measurement(self):
        from myrmia.project_tokens import Meter

        original = Meter.fit

        def interrupted(meter, prefix, exchanges, requested):
            if exchanges and prefix[0]["content"].startswith("You are working directly"):
                raise RuntimeError("after the direct tool")
            return original(meter, prefix, exchanges, requested)

        with (
            patch.object(Meter, "fit", interrupted),
            self.assertRaisesRegex(RuntimeError, "direct tool"),
        ):
            self.exercise()
        path = self.root / "v0-direct-compact"
        operation, result = [json.loads((path / f"direct-{i}.json").read_text()) for i in (1, 2)]
        self.assertEqual(operation["value"], sim.TOOLS[0])
        self.assertEqual(result["value"], self.study.expected_tools()[0])
        self.assertFalse(self.server.sent)
        self.assertFalse((self.root / "v0-client-spaced").exists())

    def test_wrong_reserved_balance_stops_at_first_response(self):
        original = sim.Guard.send

        def refund(guard, *args):
            response = original(guard, *args)
            guard.remaining += 1
            return response

        with (
            patch.object(sim.Guard, "send", refund),
            self.assertRaisesRegex(ValueError, "Incorrect guard accounting"),
        ):
            self.exercise()
        saved = json.loads((self.root / "v0-client-compact/accounting.json").read_text())
        self.assertEqual(saved["admitted"], [0])
        self.assertFalse((self.root / "v0-direct-compact").exists())

    def test_direct_cutoff_includes_guard_time(self):
        original = self.study.Observer.__call__

        def shortened(observer, url, payload, headers=None, timeout=120):
            return original(observer, url, payload, headers, timeout if observer.client else 1e-12)

        with (
            patch.object(self.study.Observer, "__call__", shortened),
            self.assertRaisesRegex(ValueError, "Role timeout"),
        ):
            self.exercise()
        path = self.root / "v0-direct-compact"
        self.assertEqual(self.study.load(path / "failure.json")["reason"], "Role timeout")
        self.assertNotIn("simulated_reply", self.study.load(path / "history.json")[0])

    def test_rejected_post_is_durable(self):
        from myrmia.workers import openai_compat as chat

        def rejected(observer, *args, **kwargs):
            with observer.capture(), self.assertRaises(ValueError):
                chat._post_json(sim.ENDPOINT + "/chat/completions", None)
            observer.check()

        with patch.object(self.study.control, "workflow", rejected), self.assertRaises(ValueError):
            self.exercise()
        self.assertEqual(
            self.study.load(self.root / "v0-client-compact/failure.json")["reason"],
            "Unexpected POST headers or empty payload",
        )

    def test_wrong_command_or_recipient_is_detected(self):
        spec = self.study.PathSpec(0, True, False)
        case = measured.client(sim.TOOLS)
        rows = [e["data"] for e in case["trace"]["events"] if e["kind"] == "workspace"]
        for row, change in (
            (rows[0], dict(command=sim.TOOLS[2])),
            (rows[-1], dict(role=rows[0]["role"])),
        ):
            with (
                patch.dict(row, change),
                self.assertRaisesRegex(ValueError, "Wrong operation or recipient"),
            ):
                self.study.check(case, spec, None)

    def test_discovery_and_verification_belong_to_the_root(self):
        spec = self.study.PathSpec(0, True, False)
        case = measured.client(sim.TOOLS)
        events = case["trace"]["events"]
        source = next(e["data"] for e in events if e["kind"] == "source_read")
        with (
            patch.dict(source["role"], task="other"),
            self.assertRaisesRegex(ValueError, "Discovery receipt mismatch"),
        ):
            self.study.check(case, spec, None)
        for e in events:
            if (
                e["kind"] in ("send", "receive", "workspace")
                and e["data"]["role"]["kind"] == "verify"
            ):
                e["data"]["role"]["task"] = "other"
        with self.assertRaisesRegex(ValueError, "Unmatched task or attempt"):
            self.study.check(case, spec, None)

    def test_direct_expiry_during_final_payload_check(self):
        original = self.study.control.Observer.check

        def expired(observer):
            original(observer)
            if not observer.client and observer.history and "request" in observer.history[-1]:
                observer.cutoff = 0

        with (
            patch.object(self.study.control.Observer, "check", expired),
            self.assertRaisesRegex(ValueError, "Role timeout"),
        ):
            self.exercise()
        path = self.root / "v0-direct-compact"
        self.assertEqual(self.study.load(path / "accounting.json")["receipts"], [])
        self.assertNotIn("simulated_reply", self.study.load(path / "history.json")[0])

    def test_capture_failure_precedes_cleanup_failure(self):
        import time

        observer = self.study.Observer([], self.root, [], None, 0, time.monotonic() + 60, True)
        with (
            patch.object(
                self.study.live, "drain", side_effect=ValueError("Transport still running")
            ),
            self.assertRaisesRegex(self.study.control.Expired, "Assignment timed out"),
            observer.capture(),
        ):
            raise self.study.control.Expired("Assignment timed out")
        self.assertEqual(
            self.study.load(self.root / "failure.json")["reason"], "Assignment timed out"
        )
        self.assertEqual(
            self.study.load(self.root / "cleanup.json")["reason"], "Transport still running"
        )

    def test_incomplete_direct_template_preserves_meter_error(self):
        original = self.server.rpc

        def incomplete(path, data=None):
            if path == "/apply-template" and data["messages"][0]["content"].startswith(
                "You are working directly"
            ):
                return dict(prompt="missing messages")
            return original(path, data)

        with (
            patch.object(self.server, "rpc", incomplete),
            self.assertRaisesRegex(ValueError, "Project template lost message content"),
        ):
            self.exercise()
        path = self.root / "v0-direct-compact"
        error = self.study.load(path / "failure.json")
        self.assertEqual(error["error"], "MeterError")
        self.assertEqual(error["reason"], "Project template lost message content")
        self.assertEqual(self.study.load(path / "accounting.json")["first"], error)
        self.assertEqual(self.study.load(path / "case.json")["result"]["error"], error["reason"])
