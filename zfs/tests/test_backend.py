import ast
import contextlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch


SCRIPTS = Path(__file__).resolve().parents[1] / "src" / "scripts"


def discovery_functions():
    tree = ast.parse((SCRIPTS / "get-disks.py").read_text())
    names = {"_dev_base", "_udev_alias_paths", "_enrich_alias_paths"}
    body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    namespace = {"subprocess": subprocess, "re": re}
    exec(compile(ast.Module(body=body, type_ignores=[]), "get-disks.py", "exec"), namespace)
    return namespace


class DiscoveryTests(unittest.TestCase):
    def test_cli_inventory_failures_return_error_envelopes(self):
        for filename, arguments, query_count in [
            ("get-datasets.py", [], 2),
            ("get-snapshots.py", ["all"], 3),
            ("get-snapshots.py", ["dataset:tank/data"], 3),
            ("get-snapshots.py", ["pool:tank"], 3),
        ]:
            with patch.dict(sys.modules, {"libzfs": None}):
                main = runpy.run_path(str(SCRIPTS / filename))["main"]
            for failed_query in range(query_count):
                with self.subTest(script=filename, arguments=arguments, failed_query=failed_query):
                    responses = [subprocess.CompletedProcess([], 0, "tank/data\n", "")] * failed_query
                    responses.append(subprocess.CalledProcessError(1, ["zfs"], stderr="permission denied"))
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with patch.object(subprocess, "run", side_effect=responses), patch.object(sys, "argv", [filename] + arguments), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        main()
                    self.assertIn("error", json.loads(stdout.getvalue()))
                    self.assertIn("zfs CLI fallback failed", stderr.getvalue())

    def test_successful_empty_cli_inventory_remains_empty(self):
        for filename, arguments, expected in [
            ("get-datasets.py", [], []),
            ("get-snapshots.py", ["all"], {}),
            ("get-snapshots.py", ["dataset:tank/data"], {}),
            ("get-snapshots.py", ["pool:tank"], {}),
        ]:
            with self.subTest(script=filename, arguments=arguments):
                with patch.dict(sys.modules, {"libzfs": None}):
                    main = runpy.run_path(str(SCRIPTS / filename))["main"]
                stdout = io.StringIO()
                with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")), patch.object(sys, "argv", [filename] + arguments), contextlib.redirect_stdout(stdout):
                    main()
                self.assertEqual(json.loads(stdout.getvalue()), expected)

    def test_aliases_are_preserved_and_enriched(self):
        functions = discovery_functions()
        links = [
            "/dev/disk/by-id/nvme-eui.000000000000000100a075244c9236bc",
            "/dev/disk/by-id/nvme-Micron_7450_MTFDKBG1T9TFR_24174C9236BC",
            "/dev/disk/by-path/pci-0000:41:00.0-nvme-1",
        ]
        response = subprocess.CompletedProcess([], 0, "DEVLINKS=" + " ".join(links), "")
        with patch.object(subprocess, "run", return_value=response):
            disks = functions["_enrich_alias_paths"]([{"sd_path": "/dev/nvme1n1"}])
        self.assertEqual(disks[0]["id_path"], links[0])
        self.assertEqual(disks[0]["alias_paths"], links)

    def test_missing_or_failed_udev_is_safe(self):
        functions = discovery_functions()
        for response in [subprocess.CompletedProcess([], 1, "", "missing"), subprocess.CompletedProcess([], 0, "", "")]:
            with self.subTest(response=response), patch.object(subprocess, "run", return_value=response):
                self.assertEqual(functions["_udev_alias_paths"]("/dev/nvme1n1"), {})

    def test_partition_normalization_preserves_nvme_namespace(self):
        normalize = discovery_functions()["_dev_base"]
        for path, expected in [
            ("/dev/nvme1n1p2", "/dev/nvme1n1"),
            ("/dev/sdab2", "/dev/sdab"),
            ("/dev/disk/by-id/nvme-Micron_serial_1-part1", "/dev/disk/by-id/nvme-Micron_serial_1"),
        ]:
            with self.subTest(path=path):
                self.assertEqual(normalize(path), expected)

    def test_lsblk_failures_and_malformed_output_are_not_empty_success(self):
        tree = ast.parse((SCRIPTS / "get-disks.py").read_text())
        body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "get_lsblk_disks"]
        import json
        namespace = {"subprocess": subprocess, "json": json, "logger": MagicMock(), "_map_by_vdev": lambda: {}, "_fanout_smart_and_udev": lambda candidates: ({}, {})}
        exec(compile(ast.Module(body=body, type_ignores=[]), "get-disks.py", "exec"), namespace)
        for response in [subprocess.CompletedProcess([], 1, "", "permission denied"), subprocess.CompletedProcess([], 0, "{}", "")]:
            with self.subTest(response=response), patch.object(subprocess, "run", return_value=response):
                with self.assertRaises(RuntimeError):
                    namespace["get_lsblk_disks"]()
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, '{"blockdevices":[]}', "")):
            self.assertEqual(namespace["get_lsblk_disks"](), [])

    def test_lsblk_excludes_loop_rom_and_optical_devices(self):
        tree = ast.parse((SCRIPTS / "get-disks.py").read_text())
        body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "get_lsblk_disks"]
        namespace = {
            "os": os,
            "re": re,
            "subprocess": subprocess,
            "json": json,
            "logger": MagicMock(),
            "_map_by_vdev": lambda: {},
            "_dev_base": lambda p: p,
            "_has_partitions_for": lambda _: False,
            "_fanout_smart_and_udev": lambda candidates: ({}, {}),
        }
        exec(compile(ast.Module(body=body, type_ignores=[]), "get-disks.py", "exec"), namespace)
        payload = json.dumps({
            "blockdevices": [
                {"name": "/dev/sr0", "type": "rom", "size": "370K", "rota": True, "ro": True},
                {"name": "/dev/loop0", "type": "loop", "size": "1G", "rota": False, "ro": False},
                {"name": "/dev/zram0", "type": "disk", "size": "512M", "rota": False, "ro": False},
                {"name": "/dev/nbd0", "type": "disk", "size": "0B", "rota": False, "ro": False},
                {"name": "/dev/vdb", "type": "disk", "size": "1G", "rota": True, "ro": False},
            ]
        })
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, payload, "")):
            disks = namespace["get_lsblk_disks"]()
        self.assertEqual([d["sd_path"] for d in disks], ["/dev/vdb"])


class PoolParserTests(unittest.TestCase):
    def test_no_pools_and_failed_pool_query_are_distinct(self):
        tree = ast.parse((SCRIPTS / "get-pools.py").read_text())
        body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_pools_from_zpool_list_min"]
        namespace = {"subprocess": subprocess, "logger": MagicMock()}
        exec(compile(ast.Module(body=body, type_ignores=[]), "get-pools.py", "exec"), namespace)
        query = namespace["_pools_from_zpool_list_min"]
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "no pools available\n")):
            self.assertEqual(query(), [])
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "permission denied")):
            with self.assertRaisesRegex(RuntimeError, "permission denied"):
                query()

    def test_fallback_keeps_nested_replacements_and_plural_sections(self):
                tree = ast.parse((SCRIPTS / "get-pools.py").read_text())
                body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_parse_vdevs_from_status"]
                namespace = {"subprocess": subprocess, "os": os, "logger": MagicMock()}
                exec(compile(ast.Module(body=body, type_ignores=[]), "get-pools.py", "exec"), namespace)
                status = """  pool: tank
 state: ONLINE
config:

                NAME                                      STATE     READ WRITE CKSUM
                tank                                      ONLINE       0     0     0
                    mirror-0                                ONLINE       0     0     0
                        replacing-0                           ONLINE       0     0     0
                            /dev/disk/by-id/old-part1            OFFLINE      1     0     0
                            /dev/disk/by-id/new-part1            ONLINE       0     0     0
                        /dev/disk/by-id/other-part1            ONLINE       0     0     0
                    /dev/nvme2n1                             ONLINE       0     0     0
                logs
                    /dev/nvme3n1                             ONLINE       0     0     0
                special
                    mirror-1                                ONLINE       0     0     0
                        /dev/nvme4n1                           ONLINE       0     0     0
                        /dev/nvme5n1                           ONLINE       0     0     0
                cache
                    /dev/nvme6n1                             ONLINE       0     0     0
                spares
                    /dev/nvme7n1                             AVAIL        0     0     0

errors: No known data errors
"""
                with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, status, "")):
                        groups = namespace["_parse_vdevs_from_status"]("tank")
                self.assertEqual(len(groups["data"]), 2)
                mirror = groups["data"][0]
                self.assertEqual(mirror["children"][0]["type"], "replacing")
                self.assertEqual(len(mirror["children"][0]["children"]), 2)
                self.assertEqual(mirror["children"][1]["path"], "/dev/disk/by-id/other-part1")
                self.assertEqual(groups["log"][0]["path"], "/dev/nvme3n1")
                self.assertEqual(len(groups["special"][0]["children"]), 2)
                self.assertEqual(groups["cache"][0]["path"], "/dev/nvme6n1")
                self.assertEqual(groups["spare"][0]["status"], "AVAIL")


class SSHTests(unittest.TestCase):
    def test_connection_entrypoint_preserves_boolean_output(self):
        main = runpy.run_path(str(SCRIPTS / "test-ssh.py"))["main"]
        for connected in [True, False]:
            with self.subTest(connected=connected):
                stdout = io.StringIO()
                check = MagicMock(return_value=connected)
                with patch.dict(main.__globals__, {"test_passwordless_ssh": check}), patch.object(sys, "argv", ["test-ssh.py", "user@host"]), contextlib.redirect_stdout(stdout):
                    main()
                self.assertEqual(stdout.getvalue(), "True\n" if connected else "False\n")
                check.assert_called_once_with("user@host")

    def test_connection_entrypoint_reports_invalid_target_on_stderr(self):
        main = runpy.run_path(str(SCRIPTS / "test-ssh.py"))["main"]
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["test-ssh.py", "invalid@@host"]), patch.object(subprocess, "Popen") as popen, contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as exited:
                main()
        self.assertEqual(exited.exception.code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("Invalid SSH target", stderr.getvalue())
        popen.assert_not_called()


class SnapshotValidationTests(unittest.TestCase):
    def test_replication_accepts_supported_leading_punctuation_in_snapshot_suffixes(self):
        validate = runpy.run_path(str(SCRIPTS / "send-snapshot.py"))["validate_send_args"]
        for suffix in [".daily", "-backup", ":hourly", "_custom", "daily-1"]:
            with self.subTest(suffix=suffix):
                validate(f"tank/data@{suffix}", "backup/data", "", "", 22, "", 1, "M")
                validate("tank/data@current", "backup/data", f"tank/data@{suffix}", "", 22, "", 1, "M")

    def test_replication_rejects_empty_dot_path_and_injected_snapshot_suffixes(self):
        validate = runpy.run_path(str(SCRIPTS / "send-snapshot.py"))["validate_send_args"]
        for suffix in ["", ".", "..", "daily\n", "bad/name", "bad@name", "bad name", "bad;command"]:
            with self.subTest(suffix=suffix):
                with self.assertRaises(ValueError):
                    validate(f"tank/data@{suffix}", "backup/data", "", "", 22, "", 1, "M")


class EncryptionTests(unittest.TestCase):
    OPERATIONS = [
        ("unlock-encrypted-dataset.py", "unlock_locked_dataset", ["pool/data", b"test-fixture-key"]),
        ("change-encrypted-key.py", "change_key", ["pool/data", b"test-fixture-key"]),
        ("create-encrypted-dataset.py", "create_encrypted_dataset", [
            "atime=on", "casesensitivity=sensitive", "compression=lz4", "dedup=off",
            "dnodesize=auto", "xattr=sa", "recordsize=128K", "quota=none", "readonly=off",
            "encryption=aes-256-gcm", "pool/data", b"test-fixture-key",
        ]),
    ]

    def test_encrypted_creation_accepts_record_sizes_offered_by_the_form(self):
        source = (SCRIPTS.parents[1] / "src/components/pool-creation-wizard/FileSystem.vue").read_text()
        select = re.search(r'<select v-model="newFileSystemConfig.properties.recordSize"[^>]*>(.*?)</select>', source, re.S).group(1)
        sizes = [value for value in re.findall(r'<option value="([^"]+)"', select) if value != "inherited"]
        self.assertTrue(sizes)
        create = runpy.run_path(str(SCRIPTS / "create-encrypted-dataset.py"))["create_encrypted_dataset"]
        for size in sizes:
            with self.subTest(recordsize=size):
                arguments = self.OPERATIONS[2][2].copy()
                arguments[6] = f"recordsize={size}"
                process = MagicMock(returncode=0)
                process.communicate.return_value = (b"", b"")
                with patch.dict(create.__globals__, {"certified_profile_installed": lambda: False}), patch.object(subprocess, "Popen", return_value=process) as popen:
                    create(*arguments)
                self.assertIn(f"recordsize={size}", popen.call_args.args[0])
                self.assertEqual(process.communicate.call_args.kwargs["input"], arguments[-1])

    def test_encrypted_creation_rejects_malformed_size_suffixes_before_spawning(self):
        create = runpy.run_path(str(SCRIPTS / "create-encrypted-dataset.py"))["create_encrypted_dataset"]
        for size in ["128KiBB", "4ki", "-4KiB", "128KiB;touch /tmp/invalid", "128KiB\n"]:
            with self.subTest(recordsize=size):
                arguments = self.OPERATIONS[2][2].copy()
                arguments[6] = f"recordsize={size}"
                with patch.dict(create.__globals__, {"certified_profile_installed": lambda: False}), patch.object(subprocess, "Popen") as popen:
                    with self.assertRaisesRegex(ValueError, "Invalid value for recordsize"):
                        create(*arguments)
                popen.assert_not_called()

    def test_failed_zfs_commands_exit_nonzero_and_pass_key_via_stdin(self):
        for filename, name, arguments in self.OPERATIONS:
            with self.subTest(operation=name):
                function = runpy.run_path(str(SCRIPTS / filename))[name]
                process = MagicMock(returncode=1)
                process.communicate.return_value = (b"", b"permission denied")
                with patch.object(subprocess, "Popen", return_value=process) as popen, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises((SystemExit, Exception)):
                        function(*arguments)
                self.assertNotIn("test-fixture-key", " ".join(popen.call_args.args[0]))
                self.assertEqual(process.communicate.call_args.kwargs["input"], b"test-fixture-key")

    def test_successful_zfs_commands_pass_key_only_via_stdin(self):
        for filename, name, arguments in self.OPERATIONS:
            with self.subTest(operation=name):
                function = runpy.run_path(str(SCRIPTS / filename))[name]
                process = MagicMock(returncode=0)
                process.communicate.return_value = (b"", b"")
                with patch.object(subprocess, "Popen", return_value=process) as popen, contextlib.redirect_stdout(io.StringIO()):
                    function(*arguments)
                self.assertNotIn("test-fixture-key", " ".join(popen.call_args.args[0]))
                self.assertEqual(process.communicate.call_args.kwargs["input"], b"test-fixture-key")

    def test_encryption_entrypoints_read_secrets_only_from_stdin(self):
        operations = [
            ("unlock-encrypted-dataset.py", "unlock_locked_dataset", ["pool/data"]),
            ("change-encrypted-key.py", "change_key", ["pool/data"]),
            ("encryption-key-validation.py", "check_key", ["pool/data"]),
            ("create-encrypted-dataset.py", "create_encrypted_dataset", [
                "zfs", "atime=on", "casesensitivity=sensitive", "compression=lz4", "dedup=off",
                "dnodesize=auto", "xattr=sa", "recordsize=128K", "quota=none", "readonly=off",
                "encryption=aes-256-gcm", "keyformat=passphrase", "keylocation=prompt", "pool/data",
            ]),
        ]
        secret = b' test-fixture-key "quoted" '
        for filename, operation, arguments in operations:
            with self.subTest(operation=operation):
                main = runpy.run_path(str(SCRIPTS / filename))["main"]
                called = MagicMock(return_value=True)
                stdin = io.TextIOWrapper(io.BytesIO(secret))
                with patch.dict(main.__globals__, {operation: called}), patch.object(sys, "argv", [filename] + arguments), patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(io.StringIO()):
                    main()
                self.assertEqual(called.call_args.args[-1], secret)


class PackagingTests(unittest.TestCase):
    def test_rpm_install_and_upgrade_enable_and_start_storage_alert_timer(self):
        systemctl_stub = """
enabled=0
systemctl() {
    case "$1" in
        daemon-reload) ;;
        enable)
            enabled=1
            if [ "$2" = "--now" ]; then active=1; fi
            ;;
        restart) active=1 ;;
        try-restart) ;;
        cat) return 1 ;;
        *) return 2 ;;
    esac
}
"""
        for distro in ["rocky-el8", "rocky-el9"]:
            spec = (SCRIPTS.parents[2] / "packaging" / distro / "main.spec.j2").read_text()
            post = spec.split("\n%post\n", 1)[1].split("\n%preun\n", 1)[0]
            for operation in ["1", "2"]:
                for active in [0, 1]:
                    with self.subTest(distro=distro, operation=operation, initially_active=active):
                        script = f"active={active}\n" + systemctl_stub + post + '\nprintf "%s %s\\n" "$enabled" "$active"\n'
                        result = subprocess.run(["bash", "-s", "--", operation], input=script, capture_output=True, text=True, check=True)
                        self.assertEqual(result.stdout.strip(), "1 1")


class SyntaxTests(unittest.TestCase):
    def test_backend_scripts_compile_without_execution(self):
        for script in SCRIPTS.glob("*.py"):
            with self.subTest(script=script.name):
                compile(script.read_text(), str(script), "exec")


class ReplicationTests(unittest.TestCase):
    def test_pipeline_preserves_destination_and_checks_every_process(self):
        send = runpy.run_path(str(SCRIPTS / "send-snapshot.py"))["send_dataset"]
        for remote in (False, True):
            for failed in (None, "sender", "receiver", "mbuffer"):
                if failed == "mbuffer" and not remote:
                    continue
                with self.subTest(remote=remote, failed=failed):
                    calls = []
                    def spawn(argv, **options):
                        label = "sender" if argv[:2] == ["zfs", "send"] else "mbuffer" if argv[0] == "mbuffer" else "receiver"
                        process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO((label + " diagnostic\n").encode()))
                        process.wait.return_value = 1 if failed == label else 0
                        process.poll.return_value = process.wait.return_value
                        calls.append((argv, options, process))
                        return process
                    with patch.object(subprocess, "Popen", side_effect=spawn), contextlib.redirect_stdout(io.StringIO()):
                        options = {"recvHost": "receiver.invalid", "recvHostUser": "fixture", "recvPort": 22} if remote else {}
                        if failed:
                            with self.assertRaisesRegex(RuntimeError, failed + " diagnostic"):
                                send("pool/data@new", "backup/data", "pool/data@base", forceOverwrite=True, **options)
                        else:
                            send("pool/data@new", "backup/data", "pool/data@base", forceOverwrite=True, **options)
                    self.assertEqual(len(calls), 3 if remote else 2)
                    self.assertEqual(calls[0][0], ["zfs", "send", "-v", "-i", "pool/data@base", "--", "pool/data@new"])
                    self.assertNotIn("destroy", " ".join(str(call[0]) for call in calls))
                    receive = calls[-1][0]
                    self.assertEqual(
                        receive,
                        ["ssh", "-o", "BatchMode=yes", "--", "fixture@receiver.invalid", "zfs recv -F -v -- backup/data"]
                        if remote else ["zfs", "recv", "-v", "-F", "--", "backup/data"],
                    )
                    for argv, options, process in calls:
                        process.wait.assert_called()
                    self.assertTrue(calls[0][2].stdout.closed)

    def test_spawn_failure_is_not_reported_as_success(self):
        send = runpy.run_path(str(SCRIPTS / "send-snapshot.py"))["send_dataset"]
        with patch.object(subprocess, "Popen", side_effect=OSError("zfs executable missing")), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(OSError, "zfs executable missing"):
                send("pool/data@snap", "backup/data")


if __name__ == "__main__":
    unittest.main()