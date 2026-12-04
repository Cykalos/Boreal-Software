"""Cycle USB et reprise SYNTHÉTIQUES, sans charger le backend HID natif."""

from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from backup import verify
import persistence_test
from persistence_transport import PersistenceTransport
from protocol import ProtocolError, ReadRequest, validate_output
from protocol.requests import RequestBlocked
from tests.fakes import Clock, FakeDevice
from tests.test_single_key import SingleKeyDevice, REFERENCE, REFERENCE_PATH, PLAN
from transport import DeviceChoice
from usb_cycle import UsbCycleMonitor


class Bus:
    __version__ = "SYNTHETIC-PERSISTENCE-ONLY"

    def __init__(self, clock, *, restore_only=False, modified=False, fault=None):
        self.clock = clock
        self.table = PLAN.modified if modified else PLAN.original
        self.restore_only = restore_only
        self.fault = fault
        self.present = True
        self.handles = []
        self.metadata = {"path_sha256": REFERENCE.path_sha256, "vendor_id": 0x2E3C,
                         "product_id": 0xC365, "usage_page": 0xFF1B, "usage": 0x91, "interface_number": 2}

    def discover(self, _):
        return ([DeviceChoice(b"FAKE", self.metadata)], [self.metadata]) if self.present else ([], [])

    def device(self):
        if self.handles:
            assert self.handles[-1].closed, "L'ancien handle doit être fermé avant toute réouverture."
        backend = SharedDevice(self)
        self.handles.append(backend)
        return backend


class SharedDevice(SingleKeyDevice):
    def __init__(self, bus):
        FakeDevice.__init__(self, clock=bus.clock)
        self.bus = bus
        # Le second handle et le mode reprise ne peuvent envoyer que le lot origine.
        self.write_count = 10 if bus.handles or bus.restore_only else 0
        self.write_fault = ("bad_header" if bus.fault == "apply_bad_header" and not bus.handles
                            else bus.fault if bus.handles else None)

    @property
    def table(self):
        return self.bus.table

    @table.setter
    def table(self, value):
        self.bus.table = value

    def write(self, frame):
        assert not self.closed
        result = super().write(frame)
        if self.bus.fault == "wrong_identity" and len(self.bus.handles) == 2 and frame[1] == 0x0D:
            self.queue[0] = self.queue[0].replace(b"SXZ66KEYHEARGB", b"XXX66KEYHEARGB")
        return result


class FakeMonitor:
    """Rapport de cycle inventé pour les tests, sans attente réelle."""
    def __init__(self, bus, path_sha256, *, clock):
        self.bus = bus
        self.stopped = False

    def start(self):
        assert self.bus.handles[-1].closed

    def stop(self):
        self.stopped = True
        return {"observation_method": "SYNTHETIC_TEST_ONLY", "events": [],
                "cycle_observed_at_least_10s": self.bus.valid_cycle,
                "completed_absence_seconds": [11.0] if self.bus.valid_cycle else [], "monitor_error": None}


class PersistenceCliTests(unittest.TestCase):
    def run_cli(self, folder, *, survives=True, valid_cycle=True, missing=False, changed_path=False,
                restore_only=False, modified=False, unknown=False, fault=None,
                answers=("OUI", "OK"), backup=REFERENCE_PATH, preexisting=False):
        clock = Clock()
        bus = Bus(clock, restore_only=restore_only, modified=modified, fault=fault)
        if restore_only and unknown:
            bus.table = bytes([bus.table[0] ^ 1])+bus.table[1:]
        bus.valid_cycle = valid_cycle
        output = Path(folder)/"persistence.json"
        if preexisting:
            output.write_text("KEEP", encoding="utf-8")
        sequence = iter(answers)

        def answer(prompt):
            if "Après rebranchement" in prompt:
                self.assertTrue(bus.handles[0].closed)
                saved = json.loads(output.read_text(encoding="utf-8"))
                self.assertTrue(verify(saved))
                self.assertTrue(saved["data"]["hid_closed_before_pause"])
                self.assertTrue(saved["data"]["restoration_required"])
                self.assertEqual(bus.table, PLAN.modified)
                clock.value += 11
                if not survives:
                    bus.table = PLAN.original
                if unknown:
                    bus.table = bytes([bus.table[0] ^ 1])+bus.table[1:]
                bus.present = not missing
                if changed_path:
                    bus.metadata = dict(bus.metadata, path_sha256="0" * 64)
            value = next(sequence)
            if value in (EOFError, KeyboardInterrupt):
                raise value()
            return value

        args = ["--backup", str(backup), "--output", str(output), "--reconnect-timeout", "1"]
        if restore_only:
            args.append("--restore-only")
        def sleep(seconds):
            clock.value += seconds
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream), patch.object(persistence_test, "discover", bus.discover):
            code = persistence_test.main(args, hid_module=bus, input_fn=answer, sleeper=sleep,
                                         clock=clock, monitor_factory=FakeMonitor)
        if preexisting:
            self.assertEqual(output.read_text(encoding="utf-8"), "KEEP")
            data = None
        else:
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(verify(saved))
            data = saved["data"]
            for report in data["reports"]:
                self.assertEqual(hashlib.sha256(bytes.fromhex(report["wire_hex"])).hexdigest(), report["sha256"])
            # Liste exhaustive : identification, lecture défaut et dix pages de l'un des deux lots fixes.
            for backend in bus.handles:
                self.assertTrue(backend.closed)
                for frame in backend.outputs:
                    if frame[1:3] == bytes([0x18, 0]):
                        self.assertIn(frame, PLAN.apply_frames + PLAN.restore_frames)
                    else:
                        self.assertIn(validate_output(frame), (ReadRequest.IDENTIFICATION, ReadRequest.DEFAULT_LAYER))
        return code, stream.getvalue(), bus, data

    def test_persists_reopens_new_handle_then_10_ack_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder)
            self.assertEqual(code, 0, log)
            self.assertEqual(data["status"], "persisted_and_restored")
            self.assertTrue(data["persistence_survived"])
            self.assertFalse(data["restoration_required"])
            self.assertEqual(bus.table, PLAN.original)
            self.assertEqual(len(bus.handles), 2)
            self.assertEqual(log.count("PAGE "), 10)
            for batch in ("apply", "restore"):
                self.assertEqual(data["batches"][batch], {"attempted": 10, "sent": 10, "probable_acks": 10})
            self.assertEqual([r["classification"] for r in data["verification_reads"] if r["batch"] == "after_reconnect"],
                             ["modified", "modified"])
            first_max = max(r["transaction"] for r in data["reports"] if r["connection_epoch"] == 0)
            second_min = min(r["transaction"] for r in data["reports"] if r["connection_epoch"] == 1)
            self.assertGreater(second_min, first_max)
            times = [r["elapsed_ms"] for r in data["reports"]]
            self.assertEqual(times, sorted(times))

    def test_not_persisted_original_verified_without_unnecessary_write(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, survives=False)
            self.assertEqual(code, 0, log)
            self.assertEqual(data["status"], "not_persisted_original_verified")
            self.assertFalse(data["persistence_survived"])
            self.assertFalse(data["restoration_required"])
            self.assertEqual(data["batches"]["restore"]["attempted"], 0)
            self.assertEqual(data["restore_action"], "already_original_no_write")

    def test_cycle_not_observed_or_cancelled_is_inconclusive_but_restores(self):
        for valid, answers in ((False, ("OUI", "OK")), (True, ("OUI", "ANNULER"))):
            with self.subTest(valid=valid), tempfile.TemporaryDirectory() as folder:
                code, log, bus, data = self.run_cli(folder, valid_cycle=valid, answers=answers)
                self.assertEqual(code, 1, log)
                self.assertEqual(data["status"], "cycle_not_verified_and_restored")
                self.assertIsNone(data["persistence_survived"])
                self.assertFalse(data["restoration_required"])
                self.assertEqual(bus.table, PLAN.original)

    def test_missing_reconnected_device_stops_without_opening_another(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, missing=True)
            self.assertEqual(code, 1, log)
            self.assertEqual(data["status"], "device_not_found_restore_required")
            self.assertTrue(data["restoration_required"])
            self.assertEqual(len(bus.handles), 1)
            self.assertEqual(data["batches"]["restore"]["attempted"], 0)
            self.assertIn("--restore-only", log)
            self.assertIn("--restore-only", data["recovery_command_powershell"])

    def test_restore_only_modified_never_applies_change(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, restore_only=True, modified=True, answers=("OUI",))
            self.assertEqual(code, 0, log)
            self.assertEqual(data["status"], "restored_only_verified")
            self.assertEqual(data["batches"]["apply"]["attempted"], 0)
            self.assertEqual(data["batches"]["restore"]["probable_acks"], 10)
            self.assertEqual(bus.table, PLAN.original)
            self.assertFalse(data["restoration_required"])

    def test_restore_only_original_just_verifies(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, restore_only=True, answers=("OUI",))
            self.assertEqual(code, 0, log)
            self.assertEqual(data["restore_action"], "already_original_no_write")
            self.assertEqual(data["batches"]["apply"]["attempted"], 0)
            self.assertEqual(data["batches"]["restore"]["attempted"], 0)

    def test_restore_only_unknown_table_refuses_without_confirmation_or_write(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, restore_only=True, unknown=True, answers=())
            self.assertEqual(code, 1, log)
            self.assertEqual(data["error"]["type"], "ProtocolError")
            self.assertTrue(data["restoration_required"])
            self.assertFalse(data["confirmation_oui"])
            self.assertEqual(data["batches"]["apply"]["attempted"], 0)
            self.assertEqual(data["batches"]["restore"]["attempted"], 0)

    def test_changed_usb_path_does_not_select_another_device(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, changed_path=True)
            self.assertEqual(code, 1, log)
            self.assertEqual(data["status"], "device_not_found_restore_required")
            self.assertEqual(len(bus.handles), 1)

    def test_apply_ack_failure_never_reaches_unplug_pause_or_restores(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, fault="apply_bad_header", answers=("OUI",))
            self.assertEqual(code, 1, log)
            self.assertEqual(data["error"]["type"], "ProtocolError")
            self.assertTrue(data["restoration_required"])
            self.assertEqual(data["batches"]["apply"]["attempted"], 1)
            self.assertEqual(data["batches"]["restore"]["attempted"], 0)
            self.assertNotIn("hid_closed_before_pause", data)

    def test_unknown_table_or_identity_after_replug_blocks_restoration(self):
        for kwargs in ({"unknown": True}, {"fault": "wrong_identity"}):
            with self.subTest(kwargs=kwargs), tempfile.TemporaryDirectory() as folder:
                code, log, bus, data = self.run_cli(folder, **kwargs)
                self.assertEqual(code, 1, log)
                self.assertEqual(data["status"], "failed")
                self.assertTrue(data["restoration_required"])
                self.assertEqual(data["batches"]["restore"]["attempted"], 0)

    def test_restore_ack_failure_stops_after_one_page(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, fault="bad_header")
            self.assertEqual(code, 1, log)
            self.assertTrue(data["restoration_required"])
            self.assertEqual(data["batches"]["restore"]["attempted"], 1)

    def test_interrupt_closed_pause_leaves_recovery_command(self):
        for interruption in (EOFError, KeyboardInterrupt):
            with self.subTest(interruption=interruption), tempfile.TemporaryDirectory() as folder:
                code, log, bus, data = self.run_cli(folder, answers=("OUI", interruption))
                self.assertEqual(code, 1, log)
                self.assertTrue(data["restoration_required"])
                self.assertEqual(len(bus.handles), 1)
                self.assertEqual(data["batches"]["restore"]["attempted"], 0)
                self.assertIn("--restore-only", log)

    def test_confirmation_cancel_and_file_collision(self):
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, answers=("",))
            self.assertEqual(code, 0, log)
            self.assertFalse(data["restoration_required"])
            self.assertEqual(data["batches"]["apply"]["attempted"], 0)
        with tempfile.TemporaryDirectory() as folder:
            code, log, bus, data = self.run_cli(folder, preexisting=True)
            self.assertEqual(code, 2)
            self.assertEqual(bus.handles, [])

    def test_restore_only_transport_blocks_application_even_with_oui(self):
        clock = Clock()
        bus = Bus(clock, restore_only=True, modified=True)
        backend = bus.device()
        transport = PersistenceTransport(backend, [], REFERENCE, clock=clock, sleeper=lambda _: None)
        with self.assertRaises(RequestBlocked):
            transport.apply_single_key(PLAN, "OUI")
        self.assertEqual(backend.outputs, [])

    def test_table_changes_again_before_restore_are_blocked(self):
        for originally_modified in (True, False):
            with self.subTest(originally_modified=originally_modified):
                clock = Clock()
                bus = Bus(clock, restore_only=True, modified=originally_modified)
                backend = bus.device()
                transport = PersistenceTransport(backend, [], REFERENCE, clock=clock, sleeper=lambda _: None)
                transport.inspect_known_state(PLAN)
                bus.table = PLAN.original if originally_modified else PLAN.modified
                with self.assertRaisesRegex(ProtocolError, "Table modifiée|État changé"):
                    transport.restore_known_state(PLAN, "OUI")
                self.assertEqual(transport.state, "failed")
                self.assertTrue(transport.restore_required)
                self.assertTrue(all(frame[1:3] != bytes([0x18, 0]) for frame in backend.outputs))


class UsbCycleMonitorTests(unittest.TestCase):
    def observe(self, events, error=None):
        clock = Clock()
        bus = Bus(clock)
        monitor = UsbCycleMonitor(bus, REFERENCE.path_sha256, clock=clock)
        with patch("usb_cycle.discover", bus.discover):
            for instant, present in events:
                clock.value, bus.present = instant, present
                monitor._sample()
            monitor._error = error
            report = monitor.stop()
        self.assertEqual(bus.handles, [])
        return report

    def test_requires_observed_full_absence_at_least_ten_seconds(self):
        for events, valid in (([(0, True), (1, False), (12, True)], True),
                              ([(0, True), (30, True)], False),
                              ([(0, True), (1, False), (10.9, True)], False),
                              ([(0, True), (1, False), (20, False)], False),
                              ([(0, True), (1, False), (12, True), (13, False), (24, True)], False)):
            with self.subTest(events=events):
                report = self.observe(events)
                self.assertEqual(report["cycle_observed_at_least_10s"], valid)

    def test_enumeration_error_makes_result_inconclusive(self):
        report = self.observe([(0, True), (1, False), (12, True)], {"type": "OSError", "message": "fictif"})
        self.assertFalse(report["cycle_observed_at_least_10s"])

    def test_background_monitor_observes_cycle_and_joins_before_return(self):
        clock = Clock()
        bus = Bus(clock)
        observed = threading.Event()
        sample_count = 0
        def discover(_):
            nonlocal sample_count
            sample_count += 1
            if sample_count == 2:
                clock.value, bus.present = 1, False
            elif sample_count >= 3:
                clock.value, bus.present = 12, True
                observed.set()
            return bus.discover(bus)
        monitor = UsbCycleMonitor(bus, REFERENCE.path_sha256, clock=clock, interval=0.001)
        with patch("usb_cycle.discover", discover):
            monitor.start()
            try:
                completed = observed.wait(timeout=2)
            finally:
                report = monitor.stop()
        self.assertTrue(completed)
        self.assertFalse(monitor._thread.is_alive())
        self.assertTrue(report["cycle_observed_at_least_10s"])
        self.assertEqual(bus.handles, [])


if __name__ == "__main__":
    unittest.main()
