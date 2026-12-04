"""Rejeu en mémoire de l'essai utilisateur H du 13 novembre 2026 à 13:02."""

from collections import deque
import json
import unittest

from protocol import LayerPages, ReadRequest, decode_input, validate_output
from protocol.single_key import different_entries
from protocol.write_ack import WRITE_ACK
from single_key_transport import SingleKeyTransport
from tests.fakes import Clock, ROOT
from tests.test_single_key import REFERENCE, PLAN

HARDWARE = json.loads((ROOT / "tests/fixtures/single_key_h_3_17_03.json").read_text(encoding="utf-8"))


class RecordedSingleKeyDevice:
    """Aucune bibliothèque HID : sorties comparées, réponses enregistrées rejouées."""

    def __init__(self, clock):
        self.clock = clock
        self.queue = deque()
        self.next_exchange = 0

    def write(self, frame):
        expected = HARDWARE["exchanges"][self.next_exchange]
        if bytes(frame).hex() != expected["out_wire_hex"]:
            raise AssertionError("Sortie différente du scénario matériel enregistré.")
        self.next_exchange += 1
        self.queue.extend(bytes.fromhex(value) for value in expected["in_wire_hex"])
        return len(frame)

    def read(self, size, timeout_ms):
        self.clock.value += 0.001 if self.queue else timeout_ms / 1000
        return list(self.queue.popleft()) if self.queue else []


class RecordedSingleKeyTests(unittest.TestCase):
    def test_complete_hardware_exchange_sequence_replayed_offline(self):
        clock = Clock()
        device = RecordedSingleKeyDevice(clock)
        transport = SingleKeyTransport(device, [], REFERENCE, clock=clock,
                                       quiet_ms=10, timeout=0.6, sleeper=lambda seconds: None)
        transport.verify_current()
        transport.apply_single_key(PLAN, "OUI")
        self.assertEqual(transport.state, "awaiting_physical_check")
        transport.restore_original(PLAN)
        self.assertEqual(device.next_exchange, len(HARDWARE["exchanges"]))
        self.assertEqual(device.next_exchange, 30)
        self.assertEqual(transport.state, "restored")
        self.assertFalse(transport.restore_required)
        acks = [r for r in transport.journal if r.get("disposition") == "probable_write_ack"]
        self.assertEqual(len(acks), 20)
        self.assertTrue(all(bytes.fromhex(r["wire_hex"]) == WRITE_ACK for r in acks))

    def test_hardware_table_changes_and_user_confirmation_preserved(self):
        self.assertEqual(HARDWARE["provenance"]["physical_check"]["status"], "confirmed_by_user")
        self.assertEqual(HARDWARE["status"], "verified_changed_and_restored")
        self.assertFalse(HARDWARE["restoration_required"])
        tables = []
        for exchange in HARDWARE["exchanges"]:
            if exchange["batch"] is not None:
                continue
            request = validate_output(bytes.fromhex(exchange["out_wire_hex"]))
            self.assertIn(request, (ReadRequest.IDENTIFICATION, ReadRequest.DEFAULT_LAYER))
            if request is ReadRequest.DEFAULT_LAYER:
                pages = LayerPages(0x80)
                for report in exchange["in_wire_hex"]:
                    pages.add(decode_input(bytes.fromhex(report)))
                tables.append(pages.assemble())
        self.assertEqual(tables, [PLAN.original, PLAN.original, PLAN.modified, PLAN.modified,
                                  PLAN.modified, PLAN.original, PLAN.original])
        self.assertEqual(different_entries(tables[0], tables[2]), [103])
        self.assertEqual(tables[2][412:416].hex(), "004e0000")
        self.assertEqual(tables[-1][412:416].hex(), "13e72c00")


if __name__ == "__main__":
    unittest.main()
