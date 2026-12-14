"""Live-search adapters and account-local provisioning, without network access."""

import ast
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import catalog, registry, remote_setup, servers
from myrmia.hardware import GIB


class RegistryTests(unittest.TestCase):
    def test_ollama_search_filters_cloud_duplicates_and_other_sizes(self):
        index = '<a href="/library/example">Example<span>70b</span></a>'
        page = """
        <a href="/library/example:70b">digest</span> • 43GB • text</a>
        <a href="/library/example:70b">example:70b</a>
        <a href="/library/example:70b-cloud">43GB</a>
        <a href="/library/example:8b">4GB</a>
        """
        with patch.object(registry, "_html", side_effect=[index, page]) as read:
            self.assertEqual(registry.search(False, "70b"), ([("example:70b", 43 * 10**9)], 0))
            self.assertEqual(read.call_args_list[0].args[0], "library")
        with patch.object(
            registry,
            "_get_json",
            return_value=dict(
                layers=[
                    dict(mediaType="application/vnd.ollama.image.model", size=4321),
                    dict(mediaType="projector", size=100),
                ]
            ),
        ):
            self.assertEqual(registry.verify(False, "example:70b"), 4421)

    def test_gguf_counts_all_shards_skips_incomplete_and_draft(self):
        files = [
            ("chat-Q4_K_M-00001-of-00002.gguf", 10),
            ("chat-Q4_K_M-00002-of-00002.gguf", 20),
            ("chat-Q5_K_M-00001-of-00002.gguf", 12),
            ("mmproj-F16.gguf", 2),
            ("MTP/draft-Q8_0.gguf", 3),
        ]
        repo = "owner/chat-GGUF"
        data = dict(siblings=[dict(rfilename=f, size=n) for f, n in files])
        with patch.object(registry, "_get_json", side_effect=[[dict(id=repo)], data, data]):
            name = repo + ":Q4_K_M"
            self.assertEqual(registry.search(True, "chat"), ([(name, 32)], 0))
            self.assertEqual(registry.verify(True, name), 32)

    def test_no_untrusted_download_paths_or_cloud_tags(self):
        with patch.object(registry, "_get_json") as get:
            for model in [
                "../chat:1",
                "user@host:1",
                "a:cloud",
                "a:1;echo",
                "https://host/evil:1",
                "owner/../evil:Q4_K_M",
            ]:
                for lm in [True, False]:
                    with self.assertRaises(ValueError):
                        registry.verify(lm, model)
            get.assert_not_called()

    def test_no_combining_system_and_gpu_memory(self):
        info = dict(
            runtime="running",
            ram=32 * GIB,
            disk=50 * GIB,
            gpus=[dict(free=12 * GIB)],
            system="Linux",
        )
        self.assertEqual(catalog.fit(info, 6 * GIB), "1 GPU")
        self.assertEqual(catalog.fit(info, 16 * GIB), "System RAM")
        self.assertIsNone(catalog.fit(info, 32 * GIB))
        info["disk"] = 1
        self.assertIsNone(catalog.fit(info, 6 * GIB))


class SetupTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        for mock in [
            patch.object(remote_setup, "ROOT", Path(root.name)),
            patch.object(os, "umask"),
        ]:
            mock.start()
            self.addCleanup(mock.stop)

    def test_already_installed_skips_pull(self):
        with (
            patch.object(
                remote_setup,
                "inspect_service",
                return_value=dict(runtime="running", installed=["example:1"]),
            ),
            patch.object(remote_setup, "_start") as start,
            patch.object(
                remote_setup, "_request", return_value=dict(message=dict(content="OK"))
            ) as req,
        ):
            for _ in range(2):
                self.assertTrue(remote_setup.setup(21434, "example:1")["reused"])
            req.assert_not_called()
            start.assert_not_called()

    def test_start_then_pull(self):
        with (
            patch.object(
                remote_setup,
                "inspect_service",
                side_effect=[dict(runtime="absent"), dict(runtime="running", installed=[])],
            ),
            patch.object(remote_setup, "_start") as start,
            patch.object(
                remote_setup,
                "_request",
                return_value=dict(status="success"),
            ) as req,
        ):
            self.assertFalse(remote_setup.setup(21434, "example:1")["reused"])
            start.assert_called_once_with(21434)
            self.assertEqual([c.args[1] for c in req.call_args_list], ["pull"])

    def test_refuses_other_service_and_bad_checksum(self):
        with patch.object(remote_setup, "inspect_service", return_value=dict(runtime="occupied")):
            with self.assertRaisesRegex(ValueError, "Another service"):
                remote_setup.setup(21434, "example:1")
        archive = remote_setup.ROOT / ("ollama-" + remote_setup.VERSION + ".tar.zst.part")
        archive.write_bytes(b"corrupt archive")
        with (
            patch.object(remote_setup.platform, "system", return_value="Linux"),
            patch.object(remote_setup.platform, "machine", return_value="x86_64"),
            patch.object(remote_setup, "_extract") as extract,
        ):
            with self.assertRaisesRegex(ValueError, "checksum"):
                remote_setup._runtime()
            extract.assert_not_called()

    def test_probe_uses_fixed_command_and_python36_syntax(self):
        with patch.object(servers.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = '{"installed":[]}'
            servers.host_info("my_host:21434")
            self.assertEqual(run.call_args.args[0][-3:], ["-T", "my_host", "python3 -"])
            source = run.call_args.kwargs["input"]
            ast.parse(source, feature_version=(3, 6))
            self.assertIn("dict(hardware(ROOT), **inspect_service(port))", source)

    def test_automatic_port_skips_an_unrelated_service_and_reuses_saved_runtime(self):
        with (
            patch.object(
                remote_setup,
                "_cached",
                return_value=[("Ollama", "online"), ("Hugging Face", "cached")],
            ),
            patch.object(
                remote_setup, "_served", side_effect=lambda p: ["online"] if p == 11434 else []
            ),
            patch.object(remote_setup, "_listening", return_value=True),
            patch.object(remote_setup, "inspect_service", return_value=dict(runtime="running")),
            patch.object(remote_setup, "_free_port", return_value=41234) as free,
            patch.object(remote_setup, "setup") as setup,
        ):
            for _ in range(2):
                data = remote_setup.inventory(None, True, lambda _: {})
                self.assertEqual(data["cached"], [("Hugging Face", "cached")])
                self.assertEqual(data["port"], 41234)
                setup.assert_called_with(41234, None)
                (remote_setup.ROOT / "41234.pid").touch()
            free.assert_called_once()

    def test_match_only_alias_for_same_user_and_effective_login(self):
        ssh = servers.ssh
        (remote_setup.ROOT / ".ssh").mkdir()
        (remote_setup.ROOT / ".ssh/config").write_text(
            "Host lab beta\n HostName compute.example\nHost other\n HostName elsewhere.example\n"
        )
        with (
            patch.object(Path, "home", return_value=remote_setup.ROOT),
            patch.object(
                ssh,
                "_config",
                side_effect=lambda h: dict(
                    hostname="compute.example", user="wrong" if h == "beta" else "user", port="22"
                ),
            ),
            patch.object(
                servers,
                "_remote",
                side_effect=[servers.LoginRequired(), dict(port=1234, services={1234: ["chat"]})],
            ) as remote,
        ):
            result = servers.connect(dict(endpoint="user@compute.example", setup=True))
            self.assertEqual(
                [c.args[0] for c in remote.call_args_list], ["user@compute.example", "lab"]
            )
            self.assertEqual(result["served"], [dict(model="chat", endpoint="ssh://lab:1234/v1")])

    def test_password_fallback_only_for_authentication_failures(self):
        args = dict(endpoint="lab")
        with patch.object(servers, "_remote", side_effect=servers.LoginRequired()):
            self.assertEqual(servers.connect(args), dict(password_required=True))
        with patch.object(servers, "_remote", side_effect=ValueError("host key")):
            with self.assertRaisesRegex(ValueError, "host key"):
                servers.connect(args)
        with (
            patch.object(servers.ssh, "password_login") as login,
            patch.object(servers, "_remote", return_value=dict(port=11434, services={})),
        ):
            args["password"] = "dummy"
            servers.connect(args)
            login.assert_called_once_with("lab", "dummy")
            self.assertNotIn("password", args)
