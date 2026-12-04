"""Rejeu en mémoire des deux réponses 0D réelles ; aucun clavier ouvert."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import read_only
from backup import verify
from protocol import (ProtocolError, ReadRequest, decode_identification,
                      decode_identification_auxiliary, decode_input, validate_output)
from tests.fakes import Clock, FakeDevice, FakeHid, ROOT
from transport import ReadOnlyTransport, TransportError

FIXTURE = json.loads((ROOT / "tests/fixtures/identification_h_3_17_03.json").read_text(encoding="utf-8"))
PRIMARY, AUXILIARY = [bytes.fromhex(value) for value in FIXTURE["response_wire_hex"]]


class RecordedIdentificationDevice(FakeDevice):
    """Seule l'identification est H ; les autres réponses restent synthétiques."""

    def __init__(self, responses=None, **kwargs):
        super().__init__(**kwargs)
        self.identification_responses = [PRIMARY, AUXILIARY] if responses is None else responses

    def write(self, data):
        if validate_output(data) is ReadRequest.IDENTIFICATION:
            self.outputs.append(bytes(data))
            self.queue.extend(self.identification_responses)
            return len(data)
        return super().write(data)


class HardwareIdentificationTests(unittest.TestCase):
    def make_transport(self, responses=None):
        clock = Clock()
        device = RecordedIdentificationDevice(responses, clock=clock)
        return device, ReadOnlyTransport(device, [], clock=clock, timeout=0.6, quiet_ms=10)

    def test_recorded_bytes_and_firmware(self):
        for wire, expected in zip((PRIMARY, AUXILIARY), FIXTURE["response_sha256"]):
            self.assertEqual(hashlib.sha256(wire).hexdigest(), expected)
        identity = decode_identification(decode_input(PRIMARY))
        self.assertEqual(identity["product"], "SXZ66KEYHEARGB")
        self.assertEqual(identity["firmware_raw"], "V3.17.03")
        self.assertEqual(identity["firmware_display"], "3.17.03")
        self.assertEqual(identity["p4"], 50)

    def test_auxiliary_is_opaque_and_keeps_all_bytes(self):
        result = decode_identification_auxiliary(decode_input(AUXILIARY))
        self.assertEqual(result["text_prefix"], "Oct 27 2025,16:53:31")
        self.assertEqual(bytes.fromhex(result["payload_hex"]), AUXILIARY[1:])
        self.assertEqual(result["interpretation"], "opaque_auxiliary_unconfirmed")

    def test_replay_identification_pair_no_extra_request(self):
        device, transport = self.make_transport()
        result = transport.exchange(ReadRequest.IDENTIFICATION)
        self.assertEqual(result, [PRIMARY])
        self.assertEqual(device.outputs, [bytes.fromhex(FIXTURE["request_wire_hex"])])
        self.assertEqual(transport.journal[-1]["disposition"], "identification_auxiliary_page_1")
        self.assertEqual([entry["wire_hex"] for entry in transport.journal if entry["direction"] == "IN"],
                         FIXTURE["response_wire_hex"])

    def test_auxiliary_can_arrive_first_without_replacing_identity(self):
        _, transport = self.make_transport([AUXILIARY, PRIMARY])
        self.assertEqual(transport.exchange(ReadRequest.IDENTIFICATION), [PRIMARY])

    def test_duplicate_auxiliary_is_preserved(self):
        _, transport = self.make_transport([PRIMARY, AUXILIARY, AUXILIARY])
        self.assertEqual(transport.exchange(ReadRequest.IDENTIFICATION), [PRIMARY])
        self.assertEqual(sum(entry.get("disposition") == "identification_auxiliary_page_1"
                             for entry in transport.journal), 2)

    def test_conflicting_primary_still_fails(self):
        other = bytearray(PRIMARY)
        other[6] ^= 1
        _, transport = self.make_transport([PRIMARY, AUXILIARY, bytes(other)])
        with self.assertRaisesRegex(ProtocolError, "simples contradictoires"):
            transport.exchange(ReadRequest.IDENTIFICATION)

    def test_conflicting_auxiliary_still_fails(self):
        other = bytearray(AUXILIARY)
        other[6] ^= 1
        _, transport = self.make_transport([PRIMARY, AUXILIARY, bytes(other)])
        with self.assertRaisesRegex(ProtocolError, "Compléments.*contradictoires"):
            transport.exchange(ReadRequest.IDENTIFICATION)

    def test_auxiliary_alone_never_completes_exchange(self):
        device, transport = self.make_transport([AUXILIARY])
        with self.assertRaises(TransportError):
            transport.exchange(ReadRequest.IDENTIFICATION)
        self.assertEqual(len(device.outputs), 1)

    def test_unobserved_auxiliary_header_rejected(self):
        for index, value in ((2, 1), (3, 1), (5, 49)):
            other = bytearray(AUXILIARY)
            other[index] = value
            _, transport = self.make_transport([PRIMARY, bytes(other)])
            with self.subTest(index=index), self.assertRaises(ProtocolError):
                transport.exchange(ReadRequest.IDENTIFICATION)

    def test_residual_auxiliary_not_accepted_for_another_request(self):
        device, transport = self.make_transport()
        device.queue.append(AUXILIARY)
        with self.assertRaises(TransportError):
            transport.exchange(ReadRequest.CAPABILITIES)
        self.assertEqual(device.outputs, [])

    def test_cli_mixed_replay_preserves_auxiliary_in_both_identifications(self):
        # Bout en bout simulé : identification H rejouée + couches/capacités M.
        # Le résultat temporaire n'est jamais présenté comme une nouvelle capture.
        module = FakeHid()
        module.backend = RecordedIdentificationDevice()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "simulated.json"
            log = io.StringIO()
            with redirect_stdout(log), redirect_stderr(log):
                code = read_only.main(["--output", str(output)], hid_module=module)
            self.assertEqual(code, 0, log.getvalue())
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(verify(saved))
            self.assertEqual(saved["data"]["tool_version"], "0.2.1")
            for name in ("identification", "final_identification"):
                identity = saved["data"][name]
                self.assertEqual(identity["firmware_display"], "3.17.03")
                self.assertEqual(len(identity["auxiliary_reports"]), 1)
                self.assertEqual(identity["auxiliary_reports"][0]["payload_hex"], AUXILIARY[1:].hex())
            self.assertEqual(len(module.backend.outputs), 8)
            self.assertTrue(module.backend.closed)


if __name__ == "__main__":
    unittest.main()
