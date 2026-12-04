"""Trames de référence, décodeurs stricts, pages incomplètes et contradictoires."""

import unittest

from protocol import (LayerPages, ProtocolError, ReadRequest, decode_capabilities,
                      decode_fn_state, decode_identification, decode_input,
                      decode_table, encode_request, validate_output)
from protocol.requests import RequestBlocked
from tests.fakes import VECTORS, capabilities, identity, layer_frames, wire


class RequestTests(unittest.TestCase):
    def test_reference_requests(self):
        for request, name in ((ReadRequest.CAPABILITIES, "capabilities"),
                              (ReadRequest.DEFAULT_LAYER, "read_default"),
                              (ReadRequest.FN_LAYER, "read_fn")):
            with self.subTest(request=request):
                expected = bytes([VECTORS[name][0]["reportId"]]) + bytes(VECTORS[name][0]["payload"])
                self.assertEqual(encode_request(request), expected)
        self.assertEqual(encode_request(ReadRequest.IDENTIFICATION), bytes([1, 13])+bytes(62))
        self.assertEqual(encode_request(ReadRequest.FN_STATE), bytes([1, 14])+bytes(62))

    def test_no_strings_bytes_or_foreign_enum_as_request(self):
        for value in ("identification", b"\x0d", 13, None):
            with self.assertRaises(RequestBlocked):
                encode_request(value)

    def test_every_single_byte_mutation_must_be_whitelisted_exactly(self):
        allowed = {encode_request(request) for request in ReadRequest}
        for source in allowed:
            for position in range(64):
                for value in range(256):
                    mutated = source[:position] + bytes([value]) + source[position+1:]
                    if mutated in allowed:
                        self.assertIn(encode_request(validate_output(mutated)), allowed)
                    else:
                        with self.assertRaises(RequestBlocked):
                            validate_output(mutated)

    def test_all_original_synthetic_writes_blocked(self):
        for name in ("write_default_synthetic", "write_fn_synthetic", "read_preset"):
            for frame in VECTORS[name]:
                with self.assertRaises(RequestBlocked):
                    validate_output(bytes([1])+bytes(frame["payload"]))

    def test_forbidden_and_optional_families_blocked(self):
        # Données d'essai rejetées, pas des constructeurs de commandes exécutables.
        for prefix in ([0x14, 0, 0, 0, 1, 1], [0x21, 0, 0, 0, 0x18, 6],
                       [0x26, 0], [0x22, 0x80], [0x24, 2], [0x19, 0x80],
                       [0x21, 0, 0, 0, 0, 0x12], [0xFF], [7, 1], [0x0A]):
            payload = bytes(prefix) + bytes(63-len(prefix))
            with self.assertRaises(RequestBlocked):
                validate_output(bytes([1])+payload)
        for value in (bytes(63), bytes(65), bytearray(encode_request(ReadRequest.IDENTIFICATION))):
            with self.assertRaises(RequestBlocked):
                validate_output(value)


class DecoderTests(unittest.TestCase):
    def test_identification_source_rule(self):
        decoded = decode_identification(decode_input(identity()))
        self.assertEqual(decoded["product"], "SXZ66KEYHEARGB")
        self.assertEqual(decoded["firmware_raw"], "V1_2_3")
        self.assertEqual(decoded["firmware_display"], "1.2.3")

    def test_identification_corruptions(self):
        original = bytearray(decode_input(identity()))
        for index, value in ((0, 1), (3, 1), (4, 4), (4, 64), (5, 255)):
            p = original.copy()
            p[index] = value
            with self.subTest(index=index, value=value), self.assertRaises(ProtocolError):
                decode_identification(bytes(p))
        p = bytearray(63)
        p[0], p[4] = 13, 7
        p[5:7] = b"ab"
        with self.assertRaises(ProtocolError):
            decode_identification(bytes(p))

    def test_caps_bits_are_not_conflated_with_state(self):
        decoded = decode_capabilities(decode_input(capabilities(0x9F, 0xDD, 1, 1)))
        self.assertTrue(decoded["flags"]["socd"])
        self.assertTrue(decoded["flags"]["poll_rate"])
        self.assertFalse(decoded["flags"]["music_rhythm"])
        self.assertTrue(decoded["flags"]["travel_precision"])
        self.assertTrue(decoded["state"]["six_key_mode"])
        self.assertEqual(decoded["optional_reads_enabled"], [])
        self.assertEqual(decoded["capability_bytes_hex"], "019fdd")

    def test_fn_bitmap(self):
        p = bytearray(63)
        p[0], p[4], p[5], p[26] = 14, 22, 0x21, 2
        self.assertEqual(decode_fn_state(bytes(p))["indices"], [0, 110, 43])
        p[5] = 0x80
        with self.assertRaises(ProtocolError):
            decode_fn_state(bytes(p))
        p[4] = 23
        with self.assertRaises(ProtocolError):
            decode_fn_state(bytes(p))

    def test_input_framing_never_guessed(self):
        for data in (bytes(63), bytes(65), bytes(64), bytes([2])+bytes(63)):
            with self.assertRaises(ProtocolError):
                decode_input(data)

    def test_unknown_types_and_invisible_slots_preserved(self):
        table = bytearray(528)
        table[-4:] = bytes.fromhex("feffabcd")
        table[4:8] = bytes.fromhex("12010400")
        decoded = decode_table(bytes(table))
        self.assertEqual(len(decoded["entries"]), 132)
        self.assertEqual(decoded["entries"][-1]["raw_hex"], "feffabcd")
        self.assertEqual(decoded["entries"][1]["usage"], 4)
        self.assertEqual(decoded["table_hex"], table.hex())
        with self.assertRaises(ProtocolError):
            decode_table(bytes(527))


class PageTests(unittest.TestCase):
    def test_reassembly_out_of_order_both_layers(self):
        for selector, name in ((0x80, "write_default_synthetic"), (0x82, "write_fn_synthetic")):
            pages = LayerPages(selector)
            for item in reversed(layer_frames(selector)):
                pages.add(decode_input(item))
            expected = b"".join(bytes(frame["payload"][5:5+frame["payload"][4]]) for frame in VECTORS[name])
            self.assertEqual(pages.assemble(), expected)
            self.assertEqual(pages.missing, [])

    def test_missing_page_not_hidden_by_final_page(self):
        pages = LayerPages(0x80)
        for item in layer_frames()[:2]+layer_frames()[3:]:
            pages.add(decode_input(item))
        self.assertFalse(pages.complete)
        self.assertEqual(pages.missing, [2])
        with self.assertRaises(ProtocolError):
            pages.assemble()

    def test_duplicate_same_or_conflicting(self):
        pages = LayerPages(0x80)
        original = decode_input(layer_frames()[0])
        pages.add(original)
        pages.add(original)
        self.assertEqual(pages.duplicates, 1)
        changed = bytearray(original)
        changed[5] ^= 1
        with self.assertRaises(ProtocolError):
            pages.add(bytes(changed))

    def test_bad_layer_length_page_and_framing(self):
        original = bytearray(decode_input(layer_frames()[0]))
        for index, value in ((0, 1), (1, 0x82), (2, 1), (3, 10), (4, 58)):
            p = original.copy()
            p[index] = value
            with self.subTest(index=index), self.assertRaises(ProtocolError):
                LayerPages(0x80).add(bytes(p))
        with self.assertRaises(ProtocolError):
            LayerPages(0x80).add(bytes(original[:-1]))
        with self.assertRaises(ProtocolError):
            LayerPages(0)


if __name__ == "__main__":
    unittest.main()
