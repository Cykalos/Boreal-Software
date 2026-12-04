"""Tests de bout en bout du CLI avec faux backend, jamais avec hidapi natif."""

import ast
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import read_only
from backup import seal, verify
from protocol import ProtocolError, ReadRequest, encode_request, validate_output
from protocol.requests import RequestBlocked
from reader import collect, new_session
from transport import ReadOnlyTransport, TransportError, choose_device, discover
from tests.fakes import Clock, FakeDevice, FakeHid, ROOT, capabilities, layer_frames


class TransportTests(unittest.TestCase):
    def make_transport(self, fault=None):
        clock = Clock()
        device = FakeDevice(fault=fault, clock=clock)
        return device, ReadOnlyTransport(device, [], timeout=0.6, quiet_ms=10, clock=clock)

    def test_forbidden_inputs_cannot_reach_backend(self):
        device, transport = self.make_transport()
        for value in (b"\x14", "resetKeyboard", 0x14, None):
            with self.assertRaises(RequestBlocked):
                transport.exchange(value)
        self.assertEqual(device.outputs, [])

    def test_optional_flags_cannot_extend_whitelist(self):
        device, transport = self.make_transport()
        transport.exchange(ReadRequest.CAPABILITIES)
        with self.assertRaises(RequestBlocked):
            transport.exchange("readPollRate")
        self.assertEqual(len(device.outputs), 1)

    def test_timeout_no_automatic_retry(self):
        device, transport = self.make_transport("silence")
        with self.assertRaises(TransportError):
            transport.exchange(ReadRequest.DEFAULT_LAYER)
        self.assertEqual(len(device.outputs), 1)

    def test_missing_page_timeout_even_if_page_nine_received(self):
        device, transport = self.make_transport("missing_page")
        with self.assertRaises(TransportError):
            transport.exchange(ReadRequest.DEFAULT_LAYER)
        self.assertEqual(len(device.outputs), 1)
        self.assertGreater(len(transport.journal), 1)

    def test_partial_read_saved_before_rejection(self):
        device, transport = self.make_transport("truncated")
        with self.assertRaises(ProtocolError):
            transport.exchange(ReadRequest.DEFAULT_LAYER)
        self.assertEqual(transport.journal[-1]["size"], 63)
        self.assertIn("wire_hex", transport.journal[-1])

    def test_disconnect_and_short_output_stop(self):
        for fault, error in (("disconnect", OSError), ("short_output", TransportError)):
            device, transport = self.make_transport(fault)
            with self.subTest(fault=fault), self.assertRaises(error):
                transport.exchange(ReadRequest.IDENTIFICATION)
            self.assertEqual(len(device.outputs), 1)
            self.assertEqual(transport.journal[-1]["direction"], "OUT")

    def test_residual_layer_packet_stops_before_next_output(self):
        device, transport = self.make_transport()
        device.queue.append(layer_frames()[0])
        with self.assertRaises(TransportError):
            transport.exchange(ReadRequest.DEFAULT_LAYER)
        self.assertEqual(device.outputs, [])

    def test_unsolicited_packets_and_duplicates_journaled(self):
        _, transport = self.make_transport()
        replies = transport.exchange(ReadRequest.DEFAULT_LAYER)
        self.assertEqual(len(replies), 11)
        self.assertEqual(sum(r.get("disposition") == "unsolicited_state" for r in transport.journal), 1)
        self.assertTrue(all(hashlib.sha256(bytes.fromhex(r["wire_hex"])).hexdigest() == r["sha256"]
                            for r in transport.journal))

    def test_unbounded_stream_is_limited(self):
        device, transport = self.make_transport()
        device.queue.extend([capabilities()] * 260)
        with self.assertRaises(TransportError):
            transport.exchange(ReadRequest.IDENTIFICATION)
        self.assertEqual(device.outputs, [])


class DiscoveryTests(unittest.TestCase):
    def test_exact_vendor_interface_only_and_no_serial_export(self):
        module = FakeHid()
        choices, observed = discover(module)
        self.assertEqual(len(choices), 1)
        self.assertNotIn("DO-NOT-EXPORT", json.dumps(observed))
        self.assertNotIn("fake-test-path", json.dumps(observed))
        self.assertEqual(module.device_calls, 0)
        self.assertEqual(choose_device(choices), choices[0])

    def test_wrong_vid_pid_usage_or_missing_metadata_refused(self):
        base = FakeHid().enumerate(0, 0)[0]
        for key, value in (("vendor_id", 1), ("product_id", 1), ("usage_page", 1),
                           ("usage", 1), ("usage_page", None), ("bus_type", 2), ("path", b"")):
            info = dict(base, **{key: value})
            class Backend:
                def enumerate(self, vid, pid):
                    return [info]
            with self.subTest(key=key):
                self.assertEqual(discover(Backend())[0], [])

    def test_no_arbitrary_selection_among_multiple(self):
        choices, _ = discover(FakeHid())
        with self.assertRaises(TransportError):
            choose_device(choices * 2)
        with self.assertRaises(TransportError):
            choose_device([])
        with self.assertRaises(TransportError):
            choose_device(choices, -1)
        self.assertEqual(choose_device(choices * 2, 1), choices[0])


class ReaderTests(unittest.TestCase):
    def test_complete_double_snapshot(self):
        session = new_session()
        clock = Clock()
        device = FakeDevice(clock=clock)
        transport = ReadOnlyTransport(device, session["reports"], quiet_ms=10, clock=clock)
        collect(transport, session, progress=lambda message: None)
        self.assertEqual(session["status"], "verified_layers")
        self.assertFalse(session["restoration_ready"])
        self.assertEqual(len(session["reads"]), 4)
        self.assertTrue(session["consistency"]["default"]["equal"])
        self.assertTrue(session["consistency"]["fn"]["equal"])
        self.assertEqual([validate_output(data) for data in device.outputs], [
            ReadRequest.IDENTIFICATION, ReadRequest.CAPABILITIES,
            ReadRequest.DEFAULT_LAYER, ReadRequest.FN_LAYER,
            ReadRequest.DEFAULT_LAYER, ReadRequest.FN_LAYER,
            ReadRequest.IDENTIFICATION, ReadRequest.CAPABILITIES])

    def test_difference_is_not_a_valid_backup(self):
        session = new_session()
        clock = Clock()
        transport = ReadOnlyTransport(FakeDevice(fault="inconsistent", clock=clock), session["reports"],
                                      quiet_ms=10, clock=clock)
        with self.assertRaises(ProtocolError):
            collect(transport, session, progress=lambda message: None)
        self.assertFalse(session["consistency"]["default"]["equal"])
        self.assertEqual(session["artifact_kind"], "tryhard_read_only_diagnostic")


class CliTests(unittest.TestCase):
    def run_cli(self, args, module):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            result = read_only.main(args, hid_module=module)
        return result, stream.getvalue()

    def test_success_and_file_integrity(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "backup.json"
            module = FakeHid()
            code, log = self.run_cli(["--output", str(output)], module)
            self.assertEqual(code, 0, log)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(verify(saved))
            self.assertEqual(saved["data"]["status"], "verified_layers")
            self.assertNotIn("DO-NOT-EXPORT", output.read_text(encoding="utf-8"))
            self.assertTrue(module.backend.closed)
            self.assertEqual(saved["data"]["configuration_writes"], 0)

    def test_existing_file_refused_before_enumeration(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "existing.json"
            output.write_text("ORIGINAL", encoding="utf-8")
            module = FakeHid()
            code, _ = self.run_cli(["--output", str(output)], module)
            self.assertEqual(code, 2)
            self.assertEqual(output.read_text(encoding="utf-8"), "ORIGINAL")
            self.assertEqual(module.enumerations, 0)
            self.assertEqual(module.device_calls, 0)

    def test_list_never_opens_device(self):
        with tempfile.TemporaryDirectory() as folder:
            module = FakeHid()
            code, _ = self.run_cli(["--list", "--output", str(Path(folder)/"list.json")], module)
            self.assertEqual(code, 0)
            self.assertEqual(module.device_calls, 0)
            self.assertEqual(module.backend.outputs, [])

    def test_failures_generate_diagnostic_and_close(self):
        for fault in ("wrong_product", "inconsistent", "disconnect", "truncated", "capabilities_changed"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as folder:
                output = Path(folder) / "diagnostic.json"
                module = FakeHid(fault=fault)
                code, log = self.run_cli(["--output", str(output)], module)
                self.assertEqual(code, 1, log)
                saved = json.loads(output.read_text(encoding="utf-8"))
                self.assertTrue(verify(saved))
                self.assertEqual(saved["data"]["status"], "failed")
                self.assertEqual(saved["data"]["artifact_kind"], "tryhard_read_only_diagnostic")
                self.assertTrue(module.backend.closed)
                if fault == "wrong_product":
                    self.assertEqual(len(module.backend.outputs), 1)

    def test_tampering_detected(self):
        document = seal({"test": "original"})
        self.assertTrue(verify(document))
        modified = deepcopy(document)
        modified["data"]["test"] = "modifié"
        self.assertFalse(verify(modified))
        self.assertFalse(verify({}))

    def test_no_runtime_network_or_process_imports(self):
        files = [ROOT/name for name in ("read_only.py", "reader.py", "transport.py", "backup.py",
                                       "identical_reference.py", "identical_transport.py", "write_identical_test.py",
                                       "single_key_transport.py", "single_key_test.py", "persistence_test.py",
                                       "persistence_transport.py", "usb_cycle.py", "analyze_usb_capture.py",
                                       "site_apply_persistence_test.py", "site_replay_transport.py", "site_reference.py")]
        files += list((ROOT/"protocol").glob("*.py"))
        files += list((ROOT/"capture_analysis").glob("*.py"))
        forbidden = {"socket", "urllib", "requests", "http", "webbrowser", "subprocess", "ctypes"}
        for file in files:
            tree = ast.parse(file.read_text(encoding="utf-8"))
            imports = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    imports.add(node.module.split(".")[0])
            self.assertFalse(imports & forbidden, file.name)


if __name__ == "__main__":
    unittest.main()
