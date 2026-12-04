"""La nouvelle référence H n'autorise ni un état inconnu ni un remplacement silencieux."""

import json
from pathlib import Path
import tempfile
import unittest

from backup import seal
from protocol import LayerPages, ProtocolError, decode_input
from protocol.site_capture import SPARSE_SHA256, sha, trusted_site_plan
from site_reference import load_site_reference, SITE_REFERENCE_SHA256
from site_replay_transport import SiteReplayTransport
from tests.fakes import ROOT
from tests.test_single_key import REFERENCE as DENSE_REFERENCE
from tests.test_site_replay import REFERENCE_PATH, Bus


class SiteReferenceTests(unittest.TestCase):
    def test_fresh_h_backup_raw_reports_match_sparse_capture_exactly(self):
        reference = load_site_reference(REFERENCE_PATH)
        plan = trusted_site_plan()
        self.assertEqual(reference.table, plan.raw_original)
        self.assertEqual(reference.document_sha256, SITE_REFERENCE_SHA256)
        self.assertEqual(sha(reference.table), SPARSE_SHA256)
        self.assertEqual(sum(any(reference.table[i:i+4]) for i in range(0,528,4)), 3)
        changed = [i for i in range(132) if DENSE_REFERENCE.table[4*i:4*i+4] != reference.table[4*i:4*i+4]]
        self.assertEqual(len(changed), 63)
        self.assertTrue(all(reference.table[4*i:4*i+4] == bytes(4) for i in changed))
        self.assertTrue(all(reference.table[4*i:4*i+4] == DENSE_REFERENCE.table[4*i:4*i+4] for i in (81,103,120)))

    def test_old_dense_reference_is_rejected_by_new_loader_and_transport(self):
        with self.assertRaises(ProtocolError):
            load_site_reference(ROOT/"tests/fixtures/verified_layers_h_3_17_03.json")
        bus = Bus()
        with self.assertRaises(ValueError):
            SiteReplayTransport(bus.device(), [], DENSE_REFERENCE, trusted_site_plan())
        self.assertEqual(bus.handles[0].outputs, [])

    def test_altered_resealed_new_reference_still_rejected(self):
        doc = json.loads(REFERENCE_PATH.read_text(encoding="utf-8"))
        doc["data"]["reads"][0]["decoded"]["table_hex"] = "00"*528
        changed = seal(doc["data"])
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"forged.json"
            p.write_text(json.dumps(changed),encoding="utf-8")
            with self.assertRaises(ProtocolError):
                load_site_reference(p)

    def test_unknown_current_table_remains_refused_before_any_write(self):
        bus = Bus()
        bus.table = b"\x01"+bus.table[1:]
        reference = load_site_reference(REFERENCE_PATH)
        transport = SiteReplayTransport(bus.device(), [], reference, trusted_site_plan(),
                                        clock=bus.clock, sleeper=bus.sleep, timeout=.6, quiet_ms=10, allow_apply=True)
        with self.assertRaises(ProtocolError):
            transport.apply("OUI")
        self.assertEqual(bus.batches, [])


if __name__ == "__main__":
    unittest.main()
