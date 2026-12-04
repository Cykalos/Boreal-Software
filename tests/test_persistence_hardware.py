"""Rejeu local de l'essai H non persistant ; aucun appareil HID ouvert."""

from collections import deque
import hashlib
import json
import unittest

from persistence_transport import PersistenceTransport
from protocol import LayerPages, ReadRequest, decode_input, validate_output
from protocol.single_key import different_entries
from protocol.write_ack import WRITE_ACK
from tests.fakes import Clock, ROOT
from tests.test_single_key import REFERENCE, PLAN


HARDWARE = json.loads((ROOT / "tests/fixtures/persistence_h_3_17_03.json").read_text(encoding="utf-8"))


class RecordedPersistenceDevice:
    """Un handle fictif distinct pour chaque époque de connexion enregistrée."""

    def __init__(self, clock, epoch):
        self.clock = clock
        self.exchanges = [e for e in HARDWARE["exchanges"] if e["connection_epoch"] == epoch]
        self.next_exchange = 0
        self.queue = deque()
        self.closed = False

    def write(self, frame):
        if self.closed:
            raise AssertionError("Réutilisation d'un handle fermé.")
        expected = self.exchanges[self.next_exchange]
        if bytes(frame).hex() != expected["out_wire_hex"]:
            raise AssertionError("Sortie différente de l'essai de persistance enregistré.")
        self.next_exchange += 1
        self.queue.extend(bytes.fromhex(value) for value in expected["in_wire_hex"])
        return len(frame)

    def read(self, size, timeout_ms):
        if self.closed:
            raise AssertionError("Lecture sur un handle fermé.")
        self.clock.value += 0.001 if self.queue else timeout_ms / 1000
        return list(self.queue.popleft()) if self.queue else []

    def close(self):
        self.closed = True


class RecordedPersistenceTests(unittest.TestCase):
    def test_actual_non_persistence_replayed_across_two_handles(self):
        clock = Clock()
        journal = []
        first_device = RecordedPersistenceDevice(clock, 0)
        first = PersistenceTransport(first_device, journal, REFERENCE, allow_apply=True,
                                     connection_epoch=0, run_started=0, clock=clock,
                                     quiet_ms=10, timeout=0.6, sleeper=lambda _: None)
        first.verify_current()
        first.apply_single_key(PLAN, "OUI")
        self.assertEqual(first_device.next_exchange, 16)
        self.assertTrue(first.restore_required)
        self.assertEqual([r["different_from_original"] for r in first.verification_reads], [[103], [103]])
        first_device.close()
        clock.value += HARDWARE["provenance"]["usb_cycle"]["completed_absence_seconds"][0]

        second_device = RecordedPersistenceDevice(clock, 1)
        second = PersistenceTransport(second_device, journal, REFERENCE, connection_epoch=1,
                                      run_started=0, clock=clock, quiet_ms=10, timeout=0.6,
                                      sleeper=lambda _: None)
        result = second.inspect_known_state(PLAN)
        self.assertEqual(result["table_state"], "original")
        self.assertEqual(second.restore_known_state(PLAN, "OUI"), "already_original_no_write")
        self.assertEqual(second_device.next_exchange, 6)
        self.assertEqual(second.state, "restored")
        self.assertFalse(second.restore_required)
        self.assertEqual(len(second.verification_reads), 4)
        self.assertTrue(all(r["different_from_original"] == [] for r in second.verification_reads))
        acks = [r for r in journal if r.get("disposition") == "probable_write_ack"]
        self.assertEqual([r["ack_for_page"] for r in acks], list(range(10)))
        self.assertTrue(all(bytes.fromhex(r["wire_hex"]) == WRITE_ACK for r in acks))
        self.assertFalse(any(r.get("batch") == "restore" for r in journal))
        self.assertEqual([r["transaction"] for r in journal if r["direction"] == "OUT"], list(range(1, 23)))
        second_device.close()

    def test_recorded_cycle_and_tables_support_scoped_non_persistence_finding(self):
        provenance = HARDWARE["provenance"]
        self.assertEqual(provenance["source_content_sha256"],
                         "7c28cc5eb6084db4b0f1b6c1593c7e9abcd50673ea005e05c9f1d4ddec964cb3")
        self.assertEqual(HARDWARE["status"], "not_persisted_original_verified")
        self.assertIs(HARDWARE["persistence_survived"], False)
        self.assertIs(HARDWARE["restoration_required"], False)
        cycle = provenance["usb_cycle"]
        self.assertEqual([e["present"] for e in cycle["events"]], [True, False, True])
        duration = cycle["events"][2]["monotonic_seconds"] - cycle["events"][1]["monotonic_seconds"]
        self.assertEqual(cycle["completed_absence_seconds"], [duration])
        self.assertGreaterEqual(duration, 10)
        self.assertIsNone(cycle["monitor_error"])
        self.assertEqual(cycle["user_answer"], "OK")
        self.assertLess(provenance["connections"][0]["closed_at_utc"],
                        provenance["connections"][1]["open_attempted_at_utc"])
        tables = []
        for exchange in HARDWARE["exchanges"]:
            if exchange["batch"] is not None:
                self.assertEqual(exchange["batch"], "apply")
                continue
            request = validate_output(bytes.fromhex(exchange["out_wire_hex"]))
            self.assertIn(request, (ReadRequest.IDENTIFICATION, ReadRequest.DEFAULT_LAYER))
            if request is ReadRequest.DEFAULT_LAYER:
                pages = LayerPages(0x80)
                for report in exchange["in_wire_hex"]:
                    pages.add(decode_input(bytes.fromhex(report)))
                tables.append(pages.assemble())
        self.assertEqual(tables, [PLAN.original, PLAN.original, PLAN.modified, PLAN.modified] + [PLAN.original] * 4)
        self.assertEqual(different_entries(tables[0], tables[2]), [103])
        self.assertEqual(tables[-1][412:416].hex(), "13e72c00")
        self.assertEqual(hashlib.sha256(tables[-1]).hexdigest(),
                         "1aab960aadfaa99ad43799ba2791ce304aa1f82e0a9b0388449c9348d4f88dc7")


if __name__ == "__main__":
    unittest.main()
