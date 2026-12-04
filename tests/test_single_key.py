"""Phase 4 simulée de bout en bout, avec ACK H rejoué ; aucun matériel."""

from contextlib import redirect_stdout, redirect_stderr
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backup import verify
from identical_reference import load_verified_reference
from protocol import ProtocolError, ReadRequest, validate_output
from protocol.identical import DEFAULT_TABLE_SHA256
from protocol.requests import RequestBlocked
from protocol.single_key import (AFTER, BEFORE, KEY_INDEX, MODIFIED_TABLE_SHA256,
                                 build_single_key_plan, different_entries,
                                 validate_single_key_output, validate_single_key_plan)
from protocol.write_ack import WRITE_ACK, validate_write_ack
from single_key_transport import SingleKeyTransport
from tests.fakes import Clock, FakeDevice, FakeHid, ROOT, wire
from tests.test_hardware_identification import PRIMARY, AUXILIARY
from transport import DeviceChoice, TransportError
import single_key_test

REFERENCE_PATH = ROOT / "tests/fixtures/verified_layers_h_3_17_03.json"
REFERENCE = load_verified_reference(REFERENCE_PATH)
PLAN = build_single_key_plan(REFERENCE.table, REFERENCE.document_sha256)


class SingleKeyDevice(FakeDevice):
    """Écrit des pages dans une table EN MÉMOIRE et répond par l'ACK nul H."""

    def __init__(self, *, write_fault=None, **kwargs):
        super().__init__(**kwargs)
        self.table = REFERENCE.table
        self.write_count = 0
        self.write_fault = write_fault

    def write(self, frame):
        try:
            request = validate_output(frame)
        except RequestBlocked:
            batch = "apply" if self.write_count < 10 else "restore"
            page = self.write_count % 10
            validate_single_key_output(frame, page, batch, PLAN)
            self.outputs.append(frame)
            self.write_count += 1
            if self.write_fault == "disconnect":
                raise OSError("Déconnexion fictive")
            if self.write_fault == "short":
                return 12
            if self.write_fault != "ignore_apply" and not (self.write_fault == "ignore_restore" and batch == "restore"):
                length = frame[5]
                start = 56 * page
                self.table = self.table[:start] + frame[6:6+length] + self.table[start+length:]
            if self.write_fault == "extra_change" and self.write_count == 10:
                self.table = self.table[:4] + bytes([self.table[4] ^ 1]) + self.table[5:]
            if self.write_fault == "missing_ack":
                return 64
            ack = WRITE_ACK
            if self.write_fault == "bad_header":
                ack = ack[:2] + b"\x01" + ack[3:]
            self.queue.append(ack)
            if self.write_fault == "duplicate_ack":
                self.queue.append(ack)
            return len(frame)
        self.outputs.append(frame)
        if request is ReadRequest.IDENTIFICATION:
            self.queue.extend((PRIMARY, AUXILIARY))
        elif request is ReadRequest.DEFAULT_LAYER:
            for page in range(10):
                data = self.table[56*page:56*(page+1)]
                p = bytes([0x18, 0x80, 0, page, len(data)]) + data
                self.queue.append(wire(p+bytes(63-len(p))))
        else:
            raise AssertionError(f"Commande interdite dans cet essai : {request}")
        return len(frame)


class SingleKeyPlanTests(unittest.TestCase):
    def test_exact_index_coordinates_hash_and_only_page_seven(self):
        self.assertEqual(divmod(KEY_INDEX, 22), (4, 15))
        self.assertEqual(PLAN.original[412:416], BEFORE)
        self.assertEqual(PLAN.modified[412:416], AFTER)
        self.assertEqual(different_entries(PLAN.original, PLAN.modified), [103])
        self.assertEqual([p for p in range(10) if PLAN.apply_frames[p] != PLAN.restore_frames[p]], [7])
        self.assertEqual(len(PLAN.modified), 528)
        for batch, frames in (("apply", PLAN.apply_frames), ("restore", PLAN.restore_frames)):
            for page, frame in enumerate(frames):
                validate_single_key_output(frame, page, batch, PLAN)
                self.assertEqual(frame[:3], bytes([1, 0x18, 0]))

    def test_plan_tampering_and_fn_frames_rejected(self):
        changed = PLAN.modified[:4] + b"\x01" + PLAN.modified[5:]
        fn = PLAN.apply_frames[0][:2] + b"\x02" + PLAN.apply_frames[0][3:]
        for plan in (replace(PLAN, modified=changed), replace(PLAN, original=PLAN.modified),
                     replace(PLAN, apply_frames=(fn,)+PLAN.apply_frames[1:]),
                     replace(PLAN, restore_frames=tuple(reversed(PLAN.restore_frames)))):
            with self.assertRaises(RequestBlocked):
                validate_single_key_plan(plan)
        for batch, frames in (("apply", PLAN.apply_frames), ("restore", PLAN.restore_frames)):
            for page, frame in enumerate(frames):
                for index in range(64):
                    bad = frame[:index] + bytes([frame[index] ^ 1]) + frame[index+1:]
                    with self.assertRaises(RequestBlocked):
                        validate_single_key_output(bad, page, batch, PLAN)

    def test_ack_full_shape_and_nonzero_header_rejected(self):
        validate_write_ack(WRITE_ACK)
        for position in range(2, 64):
            bad = WRITE_ACK[:position]+b"\x01"+WRITE_ACK[position+1:]
            with self.assertRaises(ProtocolError):
                validate_write_ack(bad)
        for bad in (WRITE_ACK[:-1], b"\x02"+WRITE_ACK[1:], b"\x01\x19"+bytes(62)):
            with self.assertRaises(ProtocolError):
                validate_write_ack(bad)


class SingleKeyTransportTests(unittest.TestCase):
    def make_transport(self, fault=None):
        clock = Clock()
        device = SingleKeyDevice(write_fault=fault, clock=clock)
        transport = SingleKeyTransport(device, [], REFERENCE, clock=clock, timeout=0.6,
                                       quiet_ms=10, sleeper=lambda seconds: None)
        return device, transport

    def test_change_then_restore_only_one_entry(self):
        device, transport = self.make_transport()
        transport.apply_single_key(PLAN, "OUI")
        self.assertEqual(device.table, PLAN.modified)
        self.assertEqual(transport.state, "awaiting_physical_check")
        self.assertTrue(transport.restore_required)
        self.assertEqual(len(transport.verification_reads), 2)
        self.assertTrue(all(r["different_from_original"] == [103] for r in transport.verification_reads))
        transport.restore_original(PLAN)
        self.assertEqual(device.table, PLAN.original)
        self.assertEqual(transport.state, "restored")
        self.assertFalse(transport.restore_required)
        self.assertEqual(len(transport.verification_reads), 4)
        self.assertEqual(device.write_count, 20)
        acks = [r for r in transport.journal if r.get("disposition") == "probable_write_ack"]
        self.assertEqual([(r["batch"], r["ack_for_page"]) for r in acks],
                         [(batch, page) for batch in ("apply", "restore") for page in range(10)])
        for i, report in enumerate(transport.journal):
            if report["phase"] == "single_key_write" and report["page"] > 0:
                prior = [r for r in transport.journal[:i] if r.get("disposition") == "probable_write_ack"]
                self.assertEqual(prior[-1]["ack_for_page"], report["page"]-1)

    def test_state_machine_no_restore_first_or_second_apply(self):
        device, transport = self.make_transport()
        with self.assertRaises(RequestBlocked):
            transport.restore_original(PLAN)
        with self.assertRaises(RequestBlocked):
            transport.apply_single_key(PLAN, "oui")
        with self.assertRaises(RequestBlocked):
            transport.write_identical_default(None, "OUI")
        self.assertEqual(device.outputs, [])
        transport.apply_single_key(PLAN, "OUI")
        with self.assertRaises(RequestBlocked):
            transport.apply_single_key(PLAN, "OUI")
        transport.restore_original(PLAN)
        with self.assertRaises(RequestBlocked):
            transport.restore_original(PLAN)

    def test_ack_errors_stop_before_next_page_and_no_blind_restore(self):
        for fault, error in (("missing_ack", TransportError), ("bad_header", ProtocolError),
                             ("duplicate_ack", ProtocolError), ("short", TransportError),
                             ("disconnect", OSError)):
            with self.subTest(fault=fault):
                device, transport = self.make_transport(fault)
                with self.assertRaises(error):
                    transport.apply_single_key(PLAN, "OUI")
                self.assertEqual(device.write_count, 1)
                self.assertTrue(transport.restore_required)
                self.assertEqual(transport.state, "failed")
                with self.assertRaises(RequestBlocked):
                    transport.restore_original(PLAN)
                self.assertEqual(device.write_count, 1)
                if fault in ("bad_header", "duplicate_ack"):
                    self.assertEqual(transport.journal[-1]["disposition"], "potential_write_failure")

    def test_ignored_change_or_other_entry_change_fails_double_read(self):
        for fault in ("ignore_apply", "extra_change"):
            device, transport = self.make_transport(fault)
            with self.assertRaises(ProtocolError):
                transport.apply_single_key(PLAN, "OUI")
            self.assertEqual(device.write_count, 10)
            self.assertFalse(transport.verification_reads[0]["matches_expected"])
            self.assertEqual(transport.state, "failed")

    def test_each_nonzero_ack_header_field_stops_before_next_page(self):
        for offset in (2, 3, 4, 5):  # Octets wire correspondant à p[1..4].
            with self.subTest(offset=offset):
                device, transport = self.make_transport()
                original_write = device.write
                def bad_ack(frame):
                    result = original_write(frame)
                    if device.write_count and frame[1:3] == bytes([0x18, 0]):
                        device.queue.pop()
                        device.queue.append(WRITE_ACK[:offset]+b"\x01"+WRITE_ACK[offset+1:])
                    return result
                device.write = bad_ack
                with self.assertRaisesRegex(ProtocolError, "p\\[1..4\\]"):
                    transport.apply_single_key(PLAN, "OUI")
                self.assertEqual(device.write_count, 1)
                self.assertEqual(transport.journal[-1]["disposition"], "potential_write_failure")

    def test_restore_ack_failure_never_sends_remaining_pages(self):
        device, transport = self.make_transport()
        transport.apply_single_key(PLAN, "OUI")
        device.write_fault = "bad_header"
        with self.assertRaises(ProtocolError):
            transport.restore_original(PLAN)
        self.assertEqual(device.write_count, 11)
        self.assertEqual(transport.state, "failed")
        self.assertTrue(transport.restore_required)
        with self.assertRaises(RequestBlocked):
            transport.restore_original(PLAN)

    def test_restoration_read_must_match_original(self):
        device, transport = self.make_transport("ignore_restore")
        transport.apply_single_key(PLAN, "OUI")
        with self.assertRaises(ProtocolError):
            transport.restore_original(PLAN)
        self.assertEqual(device.write_count, 20)
        self.assertTrue(transport.restore_required)
        self.assertEqual(transport.state, "failed")

    def test_external_change_during_pause_stops_before_restore(self):
        device, transport = self.make_transport()
        transport.apply_single_key(PLAN, "OUI")
        device.table = bytes([device.table[0] ^ 1])+device.table[1:]
        with self.assertRaises(ProtocolError):
            transport.restore_original(PLAN)
        self.assertEqual(device.write_count, 10)

    def test_no_fn_other_reads_or_residual_ack(self):
        device, transport = self.make_transport()
        for req in (ReadRequest.FN_LAYER, ReadRequest.FN_STATE, ReadRequest.CAPABILITIES):
            with self.assertRaises(RequestBlocked):
                transport.exchange(req)
        device.queue.append(WRITE_ACK)
        with self.assertRaises(TransportError):
            transport.apply_single_key(PLAN, "OUI")
        self.assertEqual(device.write_count, 0)


class SingleKeyCliTests(unittest.TestCase):
    def run_cli(self, path, answers=("OUI", "OK"), fault=None, inspect_pause=False,
                valid_discovery=True, backup=REFERENCE_PATH):
        module = FakeHid()
        module.backend = SingleKeyDevice(write_fault=fault)
        metadata = {"path_sha256": REFERENCE.path_sha256, "vendor_id": 0x2E3C,
                    "product_id": 0xC365, "usage_page": 0xFF1B, "usage": 0x91, "interface_number": 2}
        sequence = iter(answers)
        def answer(prompt):
            if "Après l'essai" in prompt and inspect_pause:
                self.assertEqual(module.backend.write_count, 10)
                self.assertEqual(module.backend.table, PLAN.modified)
                document = json.loads(path.read_text(encoding="utf-8"))
                self.assertTrue(verify(document))
                self.assertEqual(document["data"]["status"], "awaiting_physical_check")
                self.assertTrue(document["data"]["restoration_required"])
            value = next(sequence)
            if value in (KeyboardInterrupt, EOFError):
                raise value()
            return value
        log = io.StringIO()
        args = ["--backup", str(backup), "--output", str(path)]
        with redirect_stdout(log), redirect_stderr(log):
            if valid_discovery:
                with patch.object(single_key_test, "discover", return_value=([DeviceChoice(b"FAKE", metadata)], [metadata])):
                    code = single_key_test.main(args, hid_module=module, input_fn=answer, sleeper=lambda seconds: None)
            else:
                code = single_key_test.main(args, hid_module=module, input_fn=answer, sleeper=lambda seconds: None)
        return code, log.getvalue(), module

    def test_full_physical_pause_and_restoration_journal(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"session.json"
            code, log, module = self.run_cli(path, inspect_pause=True)
            self.assertEqual(code, 0, log)
            self.assertEqual(log.count("PAGE "), 10)
            document = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(verify(document))
            data = document["data"]
            self.assertEqual(data["status"], "verified_changed_and_restored")
            self.assertFalse(data["restoration_required"])
            self.assertEqual(data["restored_sha256"], DEFAULT_TABLE_SHA256)
            self.assertEqual(len(data["verification_reads"]), 4)
            self.assertEqual(data["physical_check"]["status"], "confirmed_by_user")
            for batch in ("apply", "restore"):
                self.assertEqual(data["batches"][batch], {"attempted": 10, "sent": 10, "probable_acks": 10})
            self.assertEqual(module.backend.table, PLAN.original)
            self.assertTrue(module.backend.closed)
            for frame in module.backend.outputs:
                if frame in PLAN.apply_frames or frame in PLAN.restore_frames:
                    continue
                self.assertIn(validate_output(frame), (ReadRequest.IDENTIFICATION, ReadRequest.DEFAULT_LAYER))

    def test_cancel_before_apply_sends_no_write(self):
        for answer in ("", "oui", "OUI "):
            with self.subTest(answer=answer), tempfile.TemporaryDirectory() as folder:
                code, log, module = self.run_cli(Path(folder)/"cancel.json", answers=(answer,))
                self.assertEqual(code, 0, log)
                self.assertEqual(module.backend.write_count, 0)

    def test_pause_cancel_or_interruption_still_restores(self):
        for answer in ("ANNULER", KeyboardInterrupt, EOFError):
            with self.subTest(answer=answer), tempfile.TemporaryDirectory() as folder:
                path = Path(folder)/"restore.json"
                code, log, module = self.run_cli(path, answers=("OUI", answer))
                self.assertEqual(code, 1, log)
                self.assertEqual(module.backend.table, PLAN.original)
                data = json.loads(path.read_text(encoding="utf-8"))["data"]
                self.assertEqual(data["status"], "restored_without_physical_confirmation")
                self.assertFalse(data["restoration_required"])

    def test_invalid_pause_answer_does_not_write_until_ok(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, module = self.run_cli(Path(folder)/"session.json", answers=("OUI", "NON", "OK"), inspect_pause=True)
            self.assertEqual(code, 0, log)
            self.assertEqual(module.backend.write_count, 20)

    def test_ack_failure_journal_and_no_physical_prompt(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"bad-ack.json"
            code, log, module = self.run_cli(path, answers=("OUI",), fault="bad_header")
            self.assertEqual(code, 1, log)
            document = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(verify(document))
            data = document["data"]
            self.assertEqual(data["status"], "failed")
            self.assertTrue(data["restoration_required"])
            self.assertEqual(data["batches"]["apply"]["sent"], 1)
            self.assertEqual(data["batches"]["restore"]["sent"], 0)
            self.assertNotIn("PAUSE :", log)

    def test_bad_backup_output_collision_or_device_path_no_open(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder)/"bad.json"
            bad.write_text("{}", encoding="utf-8")
            output = Path(folder)/"result.json"
            code, log, module = self.run_cli(output, backup=bad)
            self.assertEqual(code, 1, log)
            self.assertEqual(module.device_calls, 0)
            code, log, module = self.run_cli(output)
            self.assertEqual(code, 2, log)
            self.assertEqual(module.device_calls, 0)
            code, log, module = self.run_cli(Path(folder)/"device.json", valid_discovery=False)
            self.assertEqual(code, 1, log)
            self.assertEqual(module.device_calls, 0)


if __name__ == "__main__":
    unittest.main()
