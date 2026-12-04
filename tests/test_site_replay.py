"""Rejeu capturé et cycle USB simulés uniquement, sans chargement HID natif."""

from collections import Counter, deque
from contextlib import redirect_stdout, redirect_stderr
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backup import verify
from protocol import ProtocolError
from protocol.requests import RequestBlocked, validate_output
from protocol.site_capture import (CAPTURE_PATH, CAPTURE_SHA256, ORIGINAL_SEQUENCE_SHA256,
                                   MODIFIED_SEQUENCE_SHA256, assemble_advanced, assemble_macros,
                                   load_site_plan, sha, validate_site_frame, validate_site_plan)
from site_replay_transport import SiteReplayTransport
import site_apply_persistence_test as cli
from tests.fakes import Clock
from tests.fakes import ROOT
from site_reference import load_site_reference
REFERENCE_PATH = ROOT / "tests/fixtures/verified_layers_after_site_h_3_17_03.json"
REFERENCE = load_site_reference(REFERENCE_PATH)
from transport import DeviceChoice, TransportError

PLAN = load_site_plan()
READS = {r.label: r for r in PLAN.reads}


class Bus:
    """Stockage fictif ; les autres sections doivent être vides pour autoriser le test."""
    def __init__(self, *, fault=None, restore_only=False, modified=False):
        self.clock = Clock()
        self.table = PLAN.raw_expected if modified else PLAN.raw_original
        self.fault, self.restore_only = fault, restore_only
        self.present = True
        self.handles = []
        self.batches = []
        self.metadata = {"vendor_id": 0x2E3C, "product_id": 0xC365, "usage_page": 0xFF1B,
                         "usage": 0x91, "interface_number": 2, "path_sha256": REFERENCE.path_sha256}

    def discover(self, _):
        return ([DeviceChoice(b"FAKE-SITE", self.metadata)], [self.metadata]) if self.present else ([], [])

    def device(self):
        if self.handles:
            assert self.handles[-1].closed
        backend = Device(self)
        self.handles.append(backend)
        return backend

    def sleep(self, seconds):
        self.clock.value += seconds


class Device:
    def __init__(self, bus):
        self.bus, self.clock = bus, bus.clock
        self.queue = deque()
        self.closed = False
        self.outputs = []
        self.batch = None
        self.index = 0
        self.deferred = []
        self.nonblocking = False
        self.read_frames = {r.frame: r for r in PLAN.reads}

    def open_path(self, path):
        assert not self.closed

    def close(self):
        self.closed = True

    def set_nonblocking(self, value):
        if self.bus.fault == "nonblocking_unavailable":
            return -1
        self.nonblocking = bool(value)
        return 0

    def read(self, size, timeout_ms):
        assert not self.closed
        if timeout_ms == 0:
            assert self.nonblocking, "read(..., 0) bloquerait avec le vrai binding hidapi."
        if self.queue:
            self.clock.value += 0.00001
            return list(self.queue.popleft())
        self.clock.value += timeout_ms/1000
        return []

    def write(self, frame):
        assert not self.closed
        self.outputs.append(frame)
        if self.batch is None and frame == PLAN.original[0]:
            self.batch = "restore" if self.bus.restore_only or len(self.bus.handles) == 2 else "apply"
            self.bus.batches.append({"variant": self.batch, "frames": []})
        if self.batch is not None:
            wanted = PLAN.modified if self.batch == "apply" else PLAN.original
            assert frame == wanted[self.index], "Sortie qui ne suit pas exactement la capture."
            self.bus.batches[-1]["frames"].append(frame)
            fault = self.bus.fault
            if fault == "short":
                return 12
            if fault == "disconnect":
                raise OSError("Déconnexion fictive")
            op = frame[1]
            ack = READS["capabilities"].responses[0] if op == 1 else bytes([1, op])+bytes(62)
            if fault == "bad_ack" or fault == f"bad_ack_{op:02x}":
                ack = ack[:2]+b"\x01"+ack[3:]
            if not (fault == "missing_ack" and self.index == 110):
                if fault == "delayed_all":
                    self.deferred.append(ack)
                else:
                    self.queue.append(ack)
            if fault == "duplicate_ack":
                self.queue.append(ack)
            self.index += 1
            if self.index == 111:
                self.queue.extend(self.deferred)
                self.deferred.clear()
                self.bus.table = PLAN.raw_expected if self.batch == "apply" else PLAN.raw_original
                self.index, self.batch = 0, None
            return 64
        request = self.read_frames.get(frame)
        assert request is not None, "Requête hors de la capture."
        responses = list(request.responses)
        if request.label == "default":
            responses = [w[:6]+self.bus.table[56*int.from_bytes(w[3:5], 'big'):56*int.from_bytes(w[3:5], 'big')+w[5]]+w[6+w[5]:]
                         for w in responses]
        if request.label == "identity" and self.bus.fault == "identity":
            responses[0] = responses[0].replace(b"SXZ66KEYHEARGB", b"XXX66KEYHEARGB")
        if request.label == "capabilities" and self.bus.fault == "duplicate_capabilities":
            responses.append(responses[0])
        if request.label in ("fn", "macro_0", "advanced") and self.bus.fault == request.label:
            w = responses[0]
            responses[0] = w[:6]+b"\x01"+w[7:]
        self.queue.extend(responses)
        return 64


class Monitor:
    def __init__(self, bus, path, **kwargs):
        self.bus = bus

    def start(self):
        assert self.bus.handles[0].closed

    def stop(self):
        return {"observation_method": "SYNTHETIC_TEST_ONLY", "completed_absence_seconds": [11],
                "cycle_observed_at_least_10s": True}


class SitePlanTests(unittest.TestCase):
    def test_capture_pin_sparse_vs_effective_and_only_one_changed_frame(self):
        self.assertEqual(PLAN.source_sha256, CAPTURE_SHA256)
        self.assertEqual(len(PLAN.original), 111)
        self.assertEqual(sha(b"".join(PLAN.original)), ORIGINAL_SEQUENCE_SHA256)
        self.assertEqual(sha(b"".join(PLAN.modified)), MODIFIED_SEQUENCE_SHA256)
        self.assertEqual([i for i in range(111) if PLAN.original[i] != PLAN.modified[i]], [58])
        self.assertEqual(PLAN.source_seqs[58], 492)
        self.assertEqual([i for i in range(528//4) if any(PLAN.overrides_original[i*4:i*4+4])], [81, 103, 120])
        self.assertEqual(sum(any(PLAN.captured_before_apply_readback[i:i+4]) for i in range(0, 528, 4)), 66)
        self.assertEqual(PLAN.overrides_modified[412:416], bytes(4))
        self.assertEqual(PLAN.raw_expected[412:416].hex(), "00000000")
        self.assertEqual(PLAN.offsets_ms[-1], 208.1)
        self.assertEqual([(s, w[1]) for s,w in zip(PLAN.source_seqs, PLAN.original) if w[1] == 1], [(390, 1)])

    def test_read_backups_are_empty_and_advanced_read_and_write_lengths_differ(self):
        for i in range(10):
            self.assertEqual(assemble_macros(READS[f"macro_{i}"].responses, i), bytes(256))
        self.assertEqual(assemble_advanced(READS["advanced"].responses), bytes(1600))
        self.assertTrue(all(w[5] == 50 for w in PLAN.original if w[1] == 0x22))
        self.assertTrue(all(w[5] == 40 for w in READS["advanced"].responses))

    def test_plan_tampering_and_every_byte_of_each_frame_rejected(self):
        for bad in (replace(PLAN, offsets_ms=(1,)+PLAN.offsets_ms[1:]), replace(PLAN, original=PLAN.modified),
                    replace(PLAN, reads=PLAN.reads[:-1]), replace(PLAN, source_sha256="0"*64)):
            with self.assertRaises(RequestBlocked):
                validate_site_plan(bad)
        for variant, frames in (("apply", PLAN.modified), ("restore", PLAN.original)):
            for index, frame in enumerate(frames):
                for offset in range(64):
                    bad = frame[:offset]+bytes([frame[offset] ^ 1])+frame[offset+1:]
                    with self.assertRaises(RequestBlocked):
                        validate_site_frame(bad, index, variant, PLAN)

    def test_changed_capture_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"changed.txt"
            path.write_bytes(CAPTURE_PATH.read_bytes()+b"\n")
            with self.assertRaises(RequestBlocked):
                load_site_plan(path)

    def test_old_read_only_whitelist_is_not_extended(self):
        for frame in PLAN.original:
            if frame[1] != 1:
                with self.assertRaises(RequestBlocked):
                    validate_output(frame)


class SiteTransportTests(unittest.TestCase):
    def transport(self, bus, allow=True):
        return SiteReplayTransport(bus.device(), [], REFERENCE, PLAN, clock=bus.clock, sleeper=bus.sleep,
                                   quiet_ms=10, timeout=0.6, allow_apply=allow)

    def test_complete_batch_without_ack_wait_and_exact_restore(self):
        bus = Bus()
        transport = self.transport(bus)
        transport.apply("OUI")
        self.assertEqual(bus.batches[0]["frames"], list(PLAN.modified))
        self.assertTrue(transport.restore_required)
        self.assertEqual(transport.state, "awaiting_usb_cycle")
        self.assertEqual(transport.batch_results[0]["acks"], {"19": 50, "18": 20, "22": 40})
        # Aucun OUT de lecture après le dernier 22 avant fermeture.
        self.assertEqual(transport._device.outputs[-1], PLAN.modified[-1])
        transport._device.close()
        recovered = self.transport(bus, allow=False)
        state = recovered.verify_state("after_reconnect")
        self.assertEqual(state["table_state"], "modified")
        recovered.restore("OUI")
        self.assertEqual(bus.batches[1]["frames"], list(PLAN.original))
        self.assertEqual(bus.table, PLAN.raw_original)
        self.assertFalse(recovered.restore_required)

    def test_nonempty_sections_block_before_any_write(self):
        for fault in ("fn", "macro_0", "advanced", "identity"):
            with self.subTest(fault=fault):
                bus = Bus(fault=fault)
                transport = self.transport(bus)
                with self.assertRaises(ProtocolError):
                    transport.apply("OUI")
                self.assertEqual(bus.batches, [])

    def test_bad_ack_short_disconnect_and_duplicate_never_retry(self):
        for fault in ("bad_ack", "short", "disconnect", "duplicate_ack"):
            with self.subTest(fault=fault):
                bus = Bus(fault=fault)
                transport = self.transport(bus)
                with self.assertRaises((ProtocolError, TransportError, OSError)):
                    transport.apply("OUI")
                self.assertEqual(len(bus.batches[0]["frames"]), 1)
                self.assertTrue(transport.restore_required)
                self.assertEqual(transport.state, "failed")
                with self.assertRaises(RequestBlocked):
                    transport.apply("OUI")

    def test_missing_last_ack_fails_without_restore_or_repetition(self):
        bus = Bus(fault="missing_ack")
        transport = self.transport(bus)
        with self.assertRaises(TransportError):
            transport.apply("OUI")
        self.assertEqual(len(bus.batches[0]["frames"]), 111)
        self.assertTrue(transport.restore_required)

    def test_all_acks_can_arrive_after_last_out_without_blocking_sends(self):
        bus = Bus(fault="delayed_all")
        transport = self.transport(bus)
        transport.apply("OUI")
        self.assertEqual(bus.batches[0]["frames"], list(PLAN.modified))
        batch_reports = [r for r in transport.journal if r.get("batch") == "apply"]
        last_out = max(i for i,r in enumerate(batch_reports) if r["direction"] == "OUT")
        first_in = min(i for i,r in enumerate(batch_reports) if r["direction"] == "IN")
        self.assertGreater(first_in, last_out)

    def test_bad_layer_or_advanced_ack_stops_before_next_frame(self):
        for op in (0x18, 0x22):
            with self.subTest(op=op):
                bus = Bus(fault=f"bad_ack_{op:02x}")
                transport = self.transport(bus)
                with self.assertRaises(ProtocolError):
                    transport.apply("OUI")
                first = next(i for i,w in enumerate(PLAN.modified) if w[1] == op)
                self.assertEqual(len(bus.batches[0]["frames"]), first+1)
                self.assertTrue(transport.restore_required)

    def test_nonblocking_mode_failure_stops_before_first_batch_output(self):
        bus = Bus(fault="nonblocking_unavailable")
        transport = self.transport(bus)
        with self.assertRaises(TransportError):
            transport.apply("OUI")
        self.assertEqual(bus.batches, [])
        self.assertEqual(transport.batch_results[0]["sent"], 0)

    def test_restoration_only_cannot_apply_or_send_other_commands(self):
        bus = Bus(restore_only=True, modified=True)
        transport = self.transport(bus, allow=False)
        with self.assertRaises(RequestBlocked):
            transport.apply("OUI")
        for label in ("resetKeyboard", "macro_10", "sendRaw"):
            with self.assertRaises(RequestBlocked):
                transport.read_empty(label)
        self.assertEqual(transport._device.outputs, [])

    def test_identical_duplicate_capabilities_do_not_change_the_safety_gate(self):
        bus = Bus(fault="duplicate_capabilities")
        transport = self.transport(bus)
        snapshot = transport.verify_state("duplicate_caps", "original")
        self.assertEqual(snapshot["table_state"], "original")
        self.assertEqual(bus.batches, [])


class SiteCliTests(unittest.TestCase):
    def run_cli(self, folder, *, persists=True, missing=False, restore_only=False, dry_run=False,
                after_cycle_fault=None, answers=("OUI", "OK")):
        bus = Bus(restore_only=restore_only, modified=restore_only)
        output = Path(folder)/"run.json"
        sequence = iter(answers)
        def answer(prompt):
            if "Après rebranchement" in prompt:
                self.assertTrue(bus.handles[0].closed)
                document = json.loads(output.read_text(encoding="utf-8"))
                self.assertTrue(verify(document))
                self.assertTrue(document["data"]["restoration_required"])
                bus.clock.value += 11
                bus.present = not missing
                if not persists:
                    bus.table = PLAN.raw_original
                bus.fault = after_cycle_fault
            value = next(sequence)
            if value in (EOFError, KeyboardInterrupt):
                raise value()
            return value
        args = ["--backup", str(REFERENCE_PATH), "--output", str(output), "--reconnect-timeout", "1"]
        if restore_only:
            args.append("--restore-only")
        if dry_run:
            args.append("--dry-run")
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream), patch.object(cli, "discover", bus.discover):
            code = cli.main(args, hid_module=bus, clock=bus.clock, sleeper=bus.sleep,
                            input_fn=answer, monitor_factory=Monitor)
        document = json.loads(output.read_text(encoding="utf-8"))
        self.assertTrue(verify(document))
        return code, stream.getvalue(), bus, document["data"]

    def test_full_cycle_persistent_and_nonpersistent_both_replay_origin(self):
        for persists in (True, False):
            with self.subTest(persists=persists), tempfile.TemporaryDirectory() as folder:
                code, log, bus, data = self.run_cli(folder, persists=persists)
                self.assertEqual(code, 0, log[-1500:])
                self.assertIs(data["persistence_survived"], persists)
                self.assertFalse(data["restoration_required"])
                self.assertEqual([b["frames"] for b in bus.batches], [list(PLAN.modified), list(PLAN.original)])
                self.assertEqual(len(bus.handles), 2)
                self.assertTrue(all(h.closed for h in bus.handles))
                self.assertEqual(bus.table, PLAN.raw_original)
                for r in data["reports"]:
                    self.assertEqual(sha(bytes.fromhex(r["wire_hex"])), r["sha256"])

    def test_missing_device_leaves_recovery_command_without_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, missing=True)
            self.assertEqual(code, 1, log[-1500:])
            self.assertEqual(data["status"], "device_not_found_restore_required")
            self.assertTrue(data["restoration_required"])
            self.assertEqual(len(bus.batches), 1)
            self.assertIn("--restore-only", log)

    def test_restore_only_uses_original_frames_and_dry_run_never_opens(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, restore_only=True, answers=("OUI",))
            self.assertEqual(code, 0, log[-1500:])
            self.assertEqual(data["status"], "restored_only_verified")
            self.assertEqual([b["frames"] for b in bus.batches], [list(PLAN.original)])
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, dry_run=True, answers=())
            self.assertEqual(code, 0, log[-1500:])
            self.assertEqual(data["status"], "planned_only")
            self.assertEqual(bus.handles, [])

    def test_cancel_before_write(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, answers=("",))
            self.assertEqual(code, 0, log[-1500:])
            self.assertEqual(data["status"], "cancelled")
            self.assertEqual(bus.batches, [])

    def test_interrupted_closed_pause_and_restore_failure_keep_recovery_flag(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, answers=("OUI", EOFError))
            self.assertEqual(code, 1, log[-1500:])
            self.assertTrue(data["restoration_required"])
            self.assertEqual(len(bus.handles), 1)
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, after_cycle_fault="bad_ack")
            self.assertEqual(code, 1, log[-1500:])
            self.assertTrue(data["restoration_required"])
            self.assertEqual(len(bus.batches), 2)
            self.assertEqual(len(bus.batches[1]["frames"]), 1)


if __name__ == "__main__":
    unittest.main()
