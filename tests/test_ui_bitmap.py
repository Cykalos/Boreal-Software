"""Lecture 0E simulée : format capturé, sauvegarde enrichie et échec non bloquant."""
import json
from collections import deque
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from protocol import ReadRequest,encode_request
from protocol.codec import decode_fn_state
from transport import ReadOnlyTransport
from offline_app.ui_reads import collect_fn_bitmap
from offline_app.storage import write_document,read_document
from tests.fakes import Clock,ROOT

FIXTURE=json.loads((ROOT/"assets/demo_fn_bitmap.json").read_text(encoding="utf-8"))
WIRE=bytes.fromhex(FIXTURE["wire_hex"])
EXPECTED=[22,23,24,25,26,27,28,29,30,31,32,33,34,36,52,53,54,58,68,69,74,75,76,81,100,102,103,111,120,123,124,125]

class BitmapDevice:
    def __init__(self,reply=WIRE,fault=None):self.reply=reply;self.fault=fault;self.queue=deque();self.clock=Clock();self.outputs=[];self.closed=False
    def write(self,wire):
        assert wire==encode_request(ReadRequest.FN_STATE)
        self.outputs.append(wire)
        if self.fault=="disconnect":raise OSError("Déconnexion simulée")
        if self.fault!="silence":self.queue.append(self.reply)
        return 64
    def read(self,size,timeout):
        if self.queue:self.clock.value+=.001;return list(self.queue.popleft())
        self.clock.value+=timeout/1000;return []
    def close(self):self.closed=True

class BitmapTests(unittest.TestCase):
    def test_complete_column_major_index_list_matches_captured_bitmap(self):
        self.assertEqual(FIXTURE["decoded"]["bitmap_hex"],"02220a0a020202020e0e2e0212203638000000000000")
        decoded=decode_fn_state(WIRE[1:])
        self.assertEqual(sorted(decoded["indices"]),EXPECTED)
        self.assertTrue({31,53,75}<=set(decoded["indices"]))
    def run_read(self,folder,device):
        backup=Path(folder)/"connection.json"
        write_document(backup,{"artifact_kind":"boreal_connection_backup","snapshot":{"opaque":"preserved"},"reports":[]})
        service=SimpleNamespace(root=Path(folder),last_backup=backup,state=object(),_open=lambda:device)
        with patch("offline_app.ui_reads.ReadOnlyTransport",side_effect=lambda dev,journal:ReadOnlyTransport(dev,journal,clock=device.clock)):
            result=collect_fn_bitmap(service)
        return service,result,read_document(backup)
    def test_valid_read_raw_and_decoded_saved_in_connection_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            device=BitmapDevice();service,result,saved=self.run_read(folder,device)
            self.assertEqual(sorted(result["indices"]),EXPECTED)
            self.assertEqual(saved["snapshot"],{"opaque":"preserved"})
            self.assertEqual(saved["fn_bitmap"]["decoded"],FIXTURE["decoded"])
            self.assertEqual([r["wire_hex"] for r in saved["fn_bitmap"]["reports"] if r["direction"]=="IN"],[WIRE.hex()])
            self.assertEqual(device.outputs,[encode_request(ReadRequest.FN_STATE)])
            self.assertTrue(device.closed)
    def test_bad_length_header_and_reserved_bits_are_nonblocking(self):
        examples=[]
        for position,value in ((5,21),(2,1),(6,0x80)):
            changed=bytearray(WIRE);changed[position]=value;examples.append(bytes(changed))
        examples.append(WIRE[:-1])
        for reply in examples:
            with self.subTest(reply=reply[:8].hex()),tempfile.TemporaryDirectory() as folder:
                device=BitmapDevice(reply);service,result,saved=self.run_read(folder,device)
                self.assertEqual(result["indices"],[])
                self.assertEqual(saved["fn_bitmap"]["status"],"unavailable")
                self.assertTrue(result["warning"]);self.assertIsNotNone(service.state);self.assertTrue(device.closed)
                self.assertTrue(saved["fn_bitmap"]["reports"])
    def test_timeout_and_disconnect_are_nonblocking_and_journaled(self):
        for fault in ("silence","disconnect"):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as folder:
                device=BitmapDevice(fault=fault);service,result,saved=self.run_read(folder,device)
                self.assertEqual(result["indices"],[]);self.assertTrue(result["warning"])
                self.assertIsNotNone(service.state);self.assertEqual(saved["fn_bitmap"]["status"],"unavailable")

if __name__=="__main__":unittest.main()
