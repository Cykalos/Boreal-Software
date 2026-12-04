"""Vecteurs PCAPNG/USBPcap SYNTHÉTIQUES ; aucun pilote ni accès au clavier."""

from contextlib import redirect_stdout, redirect_stderr
import ast
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest

import analyze_usb_capture
from backup import verify
from capture_analysis.analyzer import analyze
from capture_analysis.pcap import CaptureError
from tests.test_single_key import PLAN


def option(code, value, endian="<"):
    return struct.pack(endian+"HH", code, len(value)) + value + bytes((-len(value)) % 4)


def block(kind, body, endian="<"):
    body += bytes((-len(body)) % 4)
    length = len(body)+12
    return struct.pack(endian+"II", kind, length)+body+struct.pack(endian+"I", length)


def section(endian="<", resolution=6, offset=0, linktype=249):
    shb = block(0x0A0D0D0A, struct.pack(endian+"IHHq", 0x1A2B3C4D, 1, 0, -1), endian)
    opts = option(9, bytes([resolution]), endian)+option(14, struct.pack(endian+"q", offset), endian)
    return shb+block(1, struct.pack(endian+"HHI", linktype, 0, 65535)+opts, endian)


def usb(data=b"", *, irp=1, endpoint=1, complete=False, bus=1, address=5, transfer=1, stage=0, status=0, declared=None):
    length = 28 if transfer == 2 else 27
    header = struct.pack("<HQIHBHHBBI", length, irp, status, 9, int(complete), bus, address,
                         endpoint, transfer, len(data) if declared is None else declared)
    return header+(bytes([stage]) if transfer == 2 else b"")+data


def epb(raw, ticks, *, endian="<", interface=0, original=None):
    data = struct.pack(endian+"IIIII", interface, ticks >> 32, ticks & 0xFFFFFFFF,
                       len(raw), len(raw) if original is None else original)
    return block(6, data+raw, endian)


def candidate(opcode, selector=0):
    # Forme fictive, utilisée UNIQUEMENT comme données d'un fichier de test.
    return bytes([1, opcode, selector])+bytes(61)


class UsbCaptureTests(unittest.TestCase):
    def parse(self, raw, **kwargs):
        return analyze(io.BytesIO(raw), bus=1, address=5, **kwargs)

    def test_all_urb_events_preserved_but_only_data_sides_counted_as_hid(self):
        out = candidate(0x18)
        raw = section()+epb(usb(out, irp=11), 0)+epb(usb(out, irp=11, complete=True), 1000)
        raw += epb(usb(irp=12, endpoint=0x81), 2000)+epb(usb(out, irp=12, endpoint=0x81, complete=True), 10000)
        raw += epb(usb(out, irp=13), 11000)  # Octets identiques, autre soumission : ne pas dédupliquer.
        result = self.parse(raw)
        rows = result["usb_events"]
        self.assertEqual(len(rows), 5)
        self.assertEqual([r["frame"] for r in rows if r["hid_candidate"]], [1, 4, 5])
        self.assertEqual(rows[1]["urb_submit_frame"], 1)
        self.assertEqual(rows[1]["urb_completion_delay_ms"], 1)
        self.assertEqual(rows[3]["urb_completion_delay_ms"], 8)
        self.assertEqual(rows[3]["delta_hid_ms"], 10)
        self.assertEqual(rows[4]["delta_hid_ms"], 1)

    def test_control_set_report_data_in_setup_and_get_descriptor_inventory(self):
        set_report = struct.pack("<BBHHH", 0x21, 9, 0x0201, 2, 64)
        raw = section()+epb(usb(set_report+candidate(0x55), transfer=2, endpoint=0, stage=0), 0)
        raw += epb(usb(transfer=2, endpoint=0, stage=3, complete=True), 100)
        get_descriptor = struct.pack("<BBHHH", 0x80, 6, 0x0100, 0, 18)
        descriptor = bytes.fromhex("12010002000000403c2e65c3000201020301")
        raw += epb(usb(get_descriptor, irp=2, transfer=2, endpoint=0), 200)
        raw += epb(usb(descriptor, irp=2, transfer=2, endpoint=0, stage=3, complete=True), 300)
        result = self.parse(raw)
        self.assertEqual(result["summary"]["outside_19_18_22_out_frames"], [1])
        self.assertEqual(result["usb_events"][0]["logical_data_hex"], candidate(0x55).hex())
        self.assertEqual(result["usb_events"][0]["control_setup"]["wIndex"], 2)
        self.assertEqual(result["usb_events"][3]["direction"], "IN")
        self.assertEqual(result["inventory"][0]["vid_pid_from_descriptor"], ["2E3C:C365"])

    def test_legacy_control_data_stage_preserved(self):
        setup = struct.pack("<BBHHH", 0x21, 9, 0x201, 2, 64)
        raw = section()+epb(usb(setup, transfer=2, endpoint=0), 0)
        raw += epb(usb(candidate(0x18), transfer=2, endpoint=0, stage=1), 1000)
        raw += epb(usb(transfer=2, endpoint=0, stage=2, complete=True), 2000)
        rows = self.parse(raw)["usb_events"]
        self.assertEqual([r["hid_candidate"] for r in rows], [False, True, False])

    def test_all_endpoints_other_commands_and_tail_are_visible(self):
        raw = section()
        for page, frame in enumerate(PLAN.apply_frames):
            raw += epb(usb(frame, irp=page+1), page*1000)
        raw += epb(usb(candidate(0x18, 2), irp=11), 10000)
        raw += epb(usb(candidate(0x22, 39), irp=12, endpoint=3), 11000)
        raw += epb(usb(candidate(0x55), irp=13, endpoint=4), 12000)
        raw += epb(usb(bytes([2, 0x66, 0x77]), irp=14, endpoint=5), 13000)
        raw += epb(usb(candidate(0x22), irp=15, endpoint=0x83, complete=True), 14000)
        result = self.parse(raw)
        summary = result["summary"]
        self.assertEqual(summary["layer_write_batches"][0]["sha256"],
                         "a675aff670d9e2f172ba6d21f2c00f08dab08cf6ce8f4608aa88714b1b842f8d")
        self.assertEqual(summary["barriers"]["last_default_page_9"], 10)
        self.assertEqual(summary["barriers"]["last_19_18_22_write"], 12)
        self.assertEqual(summary["events_after_barriers"]["last_19_18_22_write"], [13, 14, 15])
        self.assertEqual(summary["outside_19_18_22_out_frames"], [13])
        self.assertEqual(summary["unclassified_data_frames"], [14])

    def test_window_changes_summary_without_discarding_events(self):
        raw = section()+epb(usb(candidate(0x0D)), 0)+epb(usb(candidate(0x55), irp=2), 100)
        result = self.parse(raw, start_frame=2, end_frame=2)
        self.assertEqual(len(result["usb_events"]), 2)
        self.assertEqual(result["summary"]["outside_19_18_22_out_frames"], [2])

    def test_two_endian_sections_binary_resolution_and_time_offset(self):
        raw = section(resolution=0x8A, offset=2)+epb(usb(candidate(0x18)), 1024)
        raw += section(">", resolution=9)+epb(usb(candidate(0x18)), 4000000000, endian=">")
        result = self.parse(raw)
        self.assertEqual([r["timestamp_fraction"] for r in result["usb_events"]], [[3, 1], [4, 1]])
        self.assertEqual([r["section"] for r in result["usb_events"]], [0, 1])

    def test_pcap_nanoseconds_and_non_usb_interface_numbering(self):
        packet = usb(candidate(0x18))
        raw = b"\x4d\x3c\xb2\xa1"+struct.pack("<HHiIII", 2, 4, 0, 0, 65535, 249)
        raw += struct.pack("<IIII", 1, 123456789, len(packet), len(packet))+packet
        result = self.parse(raw)
        self.assertEqual(result["usb_events"][0]["timestamp_fraction"], [1123456789, 1000000000])
        raw = section(linktype=1)+epb(b"ETH", 0)
        raw += block(1, struct.pack("<HHI", 249, 0, 65535))+epb(packet, 1000, interface=1)
        result = self.parse(raw)
        self.assertEqual(result["usb_events"][0]["frame"], 2)
        self.assertEqual(result["diagnostics"]["non_usbpcap_packets_by_linktype"], {"1": 1})

    def test_truncation_and_usb_errors_are_reported(self):
        raw = section()+epb(usb(candidate(0x18)[:10], declared=64), 0)
        raw += epb(usb(candidate(0x18), complete=True, endpoint=0x81, status=0xC0000001), 1000)
        summary = self.parse(raw)["summary"]
        self.assertEqual(summary["truncated_frames"], [1])
        self.assertEqual(summary["usb_error_completion_frames"], [2])
        self.assertEqual(summary["unclassified_data_frames"], [1])

    def test_statistics_drop_counters_and_tail_timestamp(self):
        raw = section()+epb(usb(candidate(0x22)), 0)
        isb = struct.pack("<III", 0, 0, 45000000)+option(5, struct.pack("<Q", 2))
        raw += block(5, isb)
        result = self.parse(raw)
        self.assertEqual(result["diagnostics"]["reported_drops"], 2)
        self.assertEqual(result["summary"]["observed_tail_after_last_family_write_ms"], 45000)

    def test_captured_fn_zero_table_is_an_observation_only(self):
        raw = section()
        # Données d'un fichier fictif, jamais envoyées à un transport.
        for page in range(10):
            count = 24 if page == 9 else 56
            captured = bytes([1, 0x18, 2, 0, page, count])+bytes(58)
            raw += epb(usb(captured, irp=page+1), page*1000)
        summary = self.parse(raw)["summary"]
        self.assertEqual(summary["barriers"]["last_fn_page_9"], 10)
        self.assertEqual(summary["layer_write_batches"][0]["sha256"],
                         "8889eb3cdd3d0ac94711b47ce78b430d8e23a7b31ecc994c56d0c3310c87674a")
        self.assertTrue(summary["layer_write_batches"][0]["all_zero"])

    def test_invalid_and_unsupported_formats_fail_explicitly(self):
        good = section()+epb(usb(candidate(0x18)), 100)
        for raw in (b"abcd", good[:-1], good[:-4]+bytes(4), section()+block(3, struct.pack("<I", 0)),
                    section()+epb(b"BAD", 0), section()+epb(usb(), 0, interface=2)):
            with self.subTest(size=len(raw)), self.assertRaises(CaptureError):
                self.parse(raw)


class CaptureCliTests(unittest.TestCase):
    def test_analyzer_cannot_import_hid_transport_or_execute_processes(self):
        root = Path(__file__).resolve().parents[1]
        files = [root/"analyze_usb_capture.py"]+list((root/"capture_analysis").glob("*.py"))
        forbidden = {"hid", "hidapi", "transport", "identical_transport", "single_key_transport",
                     "persistence_transport", "subprocess", "socket", "http", "urllib", "requests", "ctypes"}
        for path in files:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                    [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                self.assertFalse({name.split('.')[0] for name in names} & forbidden, path)

    def test_cli_outputs_integrity_all_events_and_full_payloads(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            source = folder/"synthetic.pcapng"
            source.write_bytes(section()+epb(usb(candidate(0x55)), 0))
            output = folder/"results"
            log = io.StringIO()
            with redirect_stdout(log), redirect_stderr(log):
                code = analyze_usb_capture.main([str(source), "--bus", "1", "--address", "5", "--output-dir", str(output)])
            self.assertEqual(code, 0, log.getvalue())
            document = json.loads((output/"analysis.json").read_text(encoding="utf-8"))
            self.assertTrue(verify(document))
            self.assertIn(candidate(0x55).hex(), (output/"timeline.txt").read_text(encoding="utf-8"))
            self.assertTrue((output/"usb_events.csv").exists())
            self.assertTrue((output/"hid_reports.csv").exists())
            with redirect_stdout(log), redirect_stderr(log):
                code = analyze_usb_capture.main([str(source), "--list", "--output-dir", str(output)])
            self.assertEqual(code, 2)

    def test_wrong_address_and_bad_file_produce_failure_journal(self):
        for raw in (b"not-a-capture", section()+epb(usb(candidate(0x18)), 0)):
            with self.subTest(raw=raw[:4]), tempfile.TemporaryDirectory() as name:
                folder = Path(name)
                source = folder/"synthetic.pcapng"
                source.write_bytes(raw)
                output = folder/"results"
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    code = analyze_usb_capture.main([str(source), "--bus", "1", "--address", "99", "--output-dir", str(output)])
                self.assertEqual(code, 1)
                document = json.loads((output/"analysis.json").read_text(encoding="utf-8"))
                self.assertTrue(verify(document))
                self.assertEqual(document["data"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
