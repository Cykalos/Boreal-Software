"""Essai phase 3 exclusivement simulé ; aucun appel hidapi natif."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backup import seal, verify
from identical_reference import load_verified_reference
from identical_transport import IdenticalDefaultTransport
from protocol import ProtocolError, ReadRequest, decode_input, validate_output
from protocol.identical import (DEFAULT_TABLE_SHA256, REFERENCE_DOCUMENT_SHA256,
                                build_identical_plan, validate_identical_output,
                                validate_identical_plan)
from protocol.requests import RequestBlocked
from protocol.write_ack import WRITE_ACK
from tests.fakes import Clock, FakeDevice, FakeHid, ROOT, identity, wire
from tests.test_hardware_identification import PRIMARY, AUXILIARY
from transport import DeviceChoice, ReadOnlyTransport, TransportError
import write_identical_test

REFERENCE_PATH = ROOT / "tests/fixtures/verified_layers_h_3_17_03.json"
REFERENCE = load_verified_reference(REFERENCE_PATH)
PLAN = build_identical_plan(REFERENCE.table, REFERENCE.table, REFERENCE.document_sha256)
RECORDED_WRITE = json.loads((ROOT / "tests/fixtures/identical_write_h_3_17_03.json").read_text(encoding="utf-8"))


class IdenticalTestDevice(FakeDevice):
    """Firmware fictif, table issue de la capture H, écritures en mémoire seulement."""

    def __init__(self, fault=None, **kwargs):
        super().__init__(**kwargs)
        self.table = REFERENCE.table
        self.write_count = 0
        self.write_fault = fault

    def write(self, frame):
        try:
            request = validate_output(frame)
        except RequestBlocked:
            validate_identical_output(frame, self.write_count, PLAN)
            self.outputs.append(frame)
            page = self.write_count
            self.write_count += 1
            if self.write_fault == "disconnect" and page == 3:
                raise OSError("Déconnexion fictive à la page 3")
            if self.write_fault == "short" and page == 3:
                return 12
            if self.write_fault == "unexpected_response":
                self.queue.append(wire(bytes([0x99])+bytes(62)))
            elif self.write_fault == "echo_responses":
                self.queue.append(frame)
            else:
                self.queue.append(WRITE_ACK)
            if self.write_fault == "changed_after_write" and page == 9:
                self.table = bytes([self.table[0] ^ 1])+self.table[1:]
            return len(frame)
        self.outputs.append(frame)
        if request is ReadRequest.IDENTIFICATION:
            if self.write_fault == "wrong_firmware":
                self.queue.append(identity(version="V9_0_0"))
            else:
                self.queue.extend([PRIMARY, AUXILIARY])
        elif request is ReadRequest.DEFAULT_LAYER:
            for page in range(10):
                data = self.table[56*page:56*(page+1)]
                payload = bytes([0x18, 0x80, 0, page, len(data)])+data
                self.queue.append(wire(payload+bytes(63-len(payload))))
        else:
            raise AssertionError(f"Lecture hors périmètre : {request}")
        return len(frame)


class PlanTests(unittest.TestCase):
    def test_reference_and_ten_pages_exactly(self):
        self.assertEqual(REFERENCE.document_sha256, REFERENCE_DOCUMENT_SHA256)
        self.assertEqual(hashlib.sha256(REFERENCE.table).hexdigest(), DEFAULT_TABLE_SHA256)
        self.assertEqual(len(PLAN.frames), 10)
        rebuilt = b""
        for page, frame in enumerate(PLAN.frames):
            validate_identical_output(frame, page, PLAN)
            self.assertEqual(len(frame), 64)
            self.assertEqual(frame[:6], bytes([1, 0x18, 0, 0, page, 56 if page < 9 else 24]))
            rebuilt += frame[6:6+frame[5]]
        self.assertEqual(rebuilt, REFERENCE.table)

    def test_different_table_or_reference_hash_refused(self):
        changed = bytes([REFERENCE.table[0] ^ 1])+REFERENCE.table[1:]
        for table, reference, digest in ((changed, REFERENCE.table, REFERENCE_DOCUMENT_SHA256),
                                         (changed, changed, REFERENCE_DOCUMENT_SHA256),
                                         (REFERENCE.table, REFERENCE.table, "0"*64)):
            with self.assertRaises(RequestBlocked):
                build_identical_plan(table, reference, digest)

    def test_each_frame_byte_is_checked_including_padding(self):
        for page, frame in enumerate(PLAN.frames):
            for index in range(64):
                changed = frame[:index]+bytes([frame[index] ^ 1])+frame[index+1:]
                with self.assertRaises(RequestBlocked):
                    validate_identical_output(changed, page, PLAN)

    def test_missing_reordered_duplicate_or_fn_pages_refused(self):
        bad_fn = PLAN.frames[0][:2]+b"\x02"+PLAN.frames[0][3:]
        for frames in (PLAN.frames[:-1], tuple(reversed(PLAN.frames)),
                       (PLAN.frames[0],)*10, (bad_fn,)+PLAN.frames[1:]):
            with self.assertRaises(RequestBlocked):
                validate_identical_plan(replace(PLAN, frames=frames))
        for page in (-1, 10, False):
            with self.assertRaises(RequestBlocked):
                validate_identical_output(PLAN.frames[0], page, PLAN)

    def test_read_only_transport_still_refuses_all_write_pages(self):
        device = IdenticalTestDevice()
        transport = ReadOnlyTransport(device, [])
        for frame in PLAN.frames:
            with self.assertRaises(RequestBlocked):
                validate_output(frame)
            with self.assertRaises(RequestBlocked):
                transport.exchange(frame)
        self.assertEqual(device.outputs, [])

    def test_altered_reference_refused_even_if_resealed(self):
        original = json.loads(REFERENCE_PATH.read_text(encoding="utf-8"))
        original["data"]["status"] = "changed"
        for document in (original, seal(original["data"])):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder)/"modified.json"
                path.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaises(ProtocolError):
                    load_verified_reference(path)


class IdenticalTransportTests(unittest.TestCase):
    def make_transport(self, fault=None, checkpoint=lambda: None):
        clock = Clock()
        device = IdenticalTestDevice(fault=fault, clock=clock)
        transport = IdenticalDefaultTransport(device, [], REFERENCE, clock=clock,
                                              quiet_ms=10, timeout=0.6,
                                              sleeper=lambda seconds: None,
                                              checkpoint=checkpoint)
        return device, transport

    def test_confirmation_required_before_any_output(self):
        for text in ("", "oui", "OUI ", " OUI", True, None):
            device, transport = self.make_transport()
            with self.assertRaises(RequestBlocked):
                transport.write_identical_default(PLAN, text)
            self.assertEqual(device.outputs, [])

    def test_only_default_and_identity_reads_allowed(self):
        device, transport = self.make_transport()
        for request in (ReadRequest.FN_LAYER, ReadRequest.CAPABILITIES, ReadRequest.FN_STATE):
            with self.assertRaises(RequestBlocked):
                transport.exchange(request)
        self.assertEqual(device.outputs, [])

    def test_preflight_rejects_changed_table_or_firmware_without_write(self):
        for fault in (None, "wrong_firmware"):
            device, transport = self.make_transport(fault)
            if fault is None:
                device.table = bytes([REFERENCE.table[0] ^ 1])+REFERENCE.table[1:]
            with self.assertRaises(ProtocolError):
                transport.write_identical_default(PLAN, "OUI")
            self.assertEqual(device.write_count, 0)

    def test_single_batch_and_two_post_reads(self):
        device, transport = self.make_transport()
        checked = transport.write_identical_default(PLAN, "OUI")
        self.assertEqual(checked["layer"]["sha256"], DEFAULT_TABLE_SHA256)
        for _ in range(2):
            self.assertEqual(transport.read_default()["table_hex"], REFERENCE.table.hex())
        self.assertEqual(device.write_count, 10)
        with self.assertRaises(RequestBlocked):
            transport.write_identical_default(PLAN, "OUI")
        self.assertEqual(device.write_count, 10)

    def test_partial_failure_no_retry_or_recovery(self):
        for fault, error in (("short", TransportError), ("disconnect", OSError)):
            device, transport = self.make_transport(fault)
            with self.assertRaises(error):
                transport.write_identical_default(PLAN, "OUI")
            self.assertEqual(device.write_count, 4)
            self.assertEqual([r["page"] for r in transport.journal if r["phase"] == "identical_default_write"], [0, 1, 2, 3])
            with self.assertRaises(RequestBlocked):
                transport.write_identical_default(PLAN, "OUI")
            self.assertEqual(device.write_count, 4)

    def test_echo_with_nonzero_header_is_potential_failure(self):
        device, transport = self.make_transport("echo_responses")
        with self.assertRaisesRegex(ProtocolError, "p\\[1..4\\]"):
            transport.write_identical_default(PLAN, "OUI")
        self.assertEqual(device.write_count, 1)
        self.assertEqual(transport.journal[-1]["disposition"], "potential_write_failure")

    def test_real_generic_response_replayed_for_each_page(self):
        # Rapports H rejoués dans le faux backend ; aucun nouvel accès matériel.
        device, transport = self.make_transport()
        original_write = device.write
        responses = RECORDED_WRITE["write_exchanges"]
        def replay_write(frame):
            sent = original_write(frame)
            if frame in PLAN.frames:
                recorded = responses[device.write_count - 1]
                self.assertEqual(frame.hex(), recorded["out_wire_hex"])
                self.assertEqual(device.queue.pop(), WRITE_ACK)
                device.queue.append(bytes.fromhex(recorded["in_wire_hex"]))
            return sent
        device.write = replay_write
        transport.write_identical_default(PLAN, "OUI")
        self.assertEqual(device.write_count, 10)
        self.assertEqual(len({r["in_wire_hex"] for r in responses}), 1)
        self.assertEqual(sum(r.get("disposition") == "probable_write_ack"
                             for r in transport.journal), 10)
        self.assertEqual(transport.read_default()["sha256"], DEFAULT_TABLE_SHA256)

    def test_real_post_write_read_pages_reassemble_to_reference(self):
        from protocol import LayerPages
        self.assertEqual(RECORDED_WRITE["default_sha256"], DEFAULT_TABLE_SHA256)
        self.assertEqual(len(RECORDED_WRITE["post_read_wire_hex"]), 2)
        for packets in RECORDED_WRITE["post_read_wire_hex"]:
            pages = LayerPages(0x80)
            for packet in packets:
                pages.add(decode_input(bytes.fromhex(packet)))
            self.assertEqual(pages.assemble(), REFERENCE.table)

    def test_unexpected_response_stops_after_first_page(self):
        device, transport = self.make_transport("unexpected_response")
        with self.assertRaises(ProtocolError):
            transport.write_identical_default(PLAN, "OUI")
        self.assertEqual(device.write_count, 1)

    def test_checkpoint_failure_before_write_prevents_output(self):
        journal = []
        def fail_checkpoint():
            if journal and journal[-1]["phase"] == "identical_default_write":
                raise OSError("Disque fictif indisponible avant l'envoi")
        device, transport = self.make_transport(checkpoint=fail_checkpoint)
        transport.journal = journal
        with self.assertRaises(OSError):
            transport.write_identical_default(PLAN, "OUI")
        self.assertEqual(device.write_count, 0)
        self.assertTrue(all(validate_output(frame) in (ReadRequest.IDENTIFICATION, ReadRequest.DEFAULT_LAYER)
                            for frame in device.outputs))

    def test_every_write_is_checkpointed_before_backend_call(self):
        checkpoints = []
        device, transport = self.make_transport()
        transport._checkpoint = lambda: checkpoints.append(
            dict(transport.journal[-1]) if transport.journal else {})
        original_write = device.write
        def checked_write(frame):
            if frame in PLAN.frames:
                self.assertEqual(checkpoints[-1]["wire_hex"], frame.hex())
                self.assertEqual(checkpoints[-1]["delivery"], "attempted")
                self.assertEqual(checkpoints[-1]["phase"], "identical_default_write")
            return original_write(frame)
        device.write = checked_write
        transport.write_identical_default(PLAN, "OUI")
        self.assertEqual(device.write_count, 10)


class IdenticalCliTests(unittest.TestCase):
    def run_cli(self, output, *, fault=None, confirmation="OUI", change_at_prompt=False,
                discovery_valid=True, extra_args=None):
        module = FakeHid()
        module.backend = IdenticalTestDevice(fault=fault)
        metadata = {"vendor_id": 0x2E3C, "product_id": 0xC365, "usage_page": 0xFF1B,
                    "usage": 0x91, "interface_number": 2, "path_sha256": REFERENCE.path_sha256}
        simulated_discovery = ([DeviceChoice(b"FAKE-TEST-ONLY", metadata)], [metadata])
        def answer(prompt):
            if change_at_prompt:
                module.backend.table = bytes([REFERENCE.table[0] ^ 1])+REFERENCE.table[1:]
            if confirmation is KeyboardInterrupt:
                raise KeyboardInterrupt()
            return confirmation
        args = ["--backup", str(REFERENCE_PATH), "--output", str(output)] + (extra_args or [])
        log = io.StringIO()
        # Remplacer la découverte entière : aucun chemin matériel réel utilisé.
        with redirect_stdout(log), redirect_stderr(log):
            if discovery_valid:
                with patch.object(write_identical_test, "discover", return_value=simulated_discovery):
                    code = write_identical_test.main(args, hid_module=module,
                        input_fn=answer, sleeper=lambda seconds: None)
            else:
                code = write_identical_test.main(args, hid_module=module,
                    input_fn=answer, sleeper=lambda seconds: None)
        return code, log.getvalue(), module

    def test_success_full_journal_preview_and_no_other_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)/"new.json"
            code, log, module = self.run_cli(output)
            self.assertEqual(code, 0, log)
            document = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(verify(document))
            data = document["data"]
            self.assertEqual(data["status"], "verified_identical")
            self.assertEqual(data["configuration_write_reports_sent"], 10)
            self.assertEqual(len(data["post_reads"]), 2)
            self.assertEqual(log.count("PAGE "), 10)
            self.assertTrue(module.backend.closed)
            for frame in module.backend.outputs:
                if frame in PLAN.frames:
                    continue
                self.assertIn(validate_output(frame), (ReadRequest.IDENTIFICATION, ReadRequest.DEFAULT_LAYER))

    def test_cancel_or_interrupt_never_sends_write(self):
        for text in ("", "oui", "OUI ", KeyboardInterrupt):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as folder:
                output = Path(folder)/"cancelled.json"
                code, log, module = self.run_cli(output, confirmation=text)
                self.assertEqual(module.backend.write_count, 0)
                data = json.loads(output.read_text(encoding="utf-8"))["data"]
                self.assertIn(data["status"], ("cancelled", "failed"))
                self.assertFalse(data["confirmation_oui"])

    def test_change_during_confirmation_prevents_write(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)/"changed.json"
            code, log, module = self.run_cli(output, change_at_prompt=True)
            self.assertEqual(code, 1, log)
            self.assertEqual(module.backend.write_count, 0)

    def test_bad_reference_or_existing_output_before_any_hid(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder)/"bad.json"
            bad.write_text("{}", encoding="utf-8")
            output = Path(folder)/"result.json"
            code, log, module = self.run_cli(output, extra_args=["--backup", str(bad)])
            self.assertEqual(code, 1, log)
            self.assertEqual(module.device_calls, 0)
            before = output.read_bytes()
            code, log, module = self.run_cli(output)
            self.assertEqual(code, 2, log)
            self.assertEqual(module.device_calls, 0)
            self.assertEqual(output.read_bytes(), before)

    def test_different_device_path_never_opened(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, module = self.run_cli(Path(folder)/"wrong-device.json", discovery_valid=False)
            self.assertEqual(code, 1, log)
            self.assertEqual(module.device_calls, 0)

    def test_partial_failure_is_journaled_not_retried(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)/"partial.json"
            code, log, module = self.run_cli(output, fault="short")
            self.assertEqual(code, 1, log)
            document = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(verify(document))
            data = document["data"]
            self.assertEqual(data["status"], "failed")
            self.assertEqual(data["configuration_write_reports_attempted"], 4)
            self.assertEqual(data["configuration_write_reports_sent"], 3)
            self.assertEqual(data["post_reads"], [])

    def test_changed_post_read_is_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)/"post-mismatch.json"
            code, log, module = self.run_cli(output, fault="changed_after_write")
            self.assertEqual(code, 1, log)
            self.assertEqual(module.backend.write_count, 10)
            data = json.loads(output.read_text(encoding="utf-8"))["data"]
            self.assertEqual(data["status"], "failed")
            self.assertNotIn("identical_post_reads", data)


if __name__ == "__main__":
    unittest.main()
