"""Lecteur strict PCAP/PCAPNG pour LINKTYPE_USBPCAP (249), sans dépendance."""

from dataclasses import dataclass
from fractions import Fraction
import struct


class CaptureError(ValueError):
    """Capture non prise en charge, tronquée ou structure incohérente."""


@dataclass(frozen=True)
class Packet:
    number: int
    section: int
    interface: int
    linktype: int
    timestamp: Fraction
    captured_length: int
    original_length: int
    data: bytes


def _read(stream, count):
    if count < 0 or count > 64 * 1024 * 1024:
        raise CaptureError("Taille de bloc hors limites (maximum 64 Mio).")
    data = stream.read(count)
    if len(data) != count:
        raise CaptureError(f"Fichier tronqué à l'octet {stream.tell()}.")
    return data


def _options(data, endian):
    offset = 0
    while offset < len(data):
        if len(data) - offset < 4:
            raise CaptureError("En-tête d'option PCAPNG tronqué.")
        code, size = struct.unpack_from(endian + "HH", data, offset)
        offset += 4
        if code == 0:
            if size != 0:
                raise CaptureError("Fin d'options invalide.")
            return
        padded = (size + 3) & ~3
        if offset + padded > len(data):
            raise CaptureError("Valeur d'option PCAPNG tronquée.")
        yield code, data[offset:offset+size]
        offset += padded


def _end(diagnostics, timestamp):
    diagnostics["observed_end"] = max(timestamp, diagnostics.get("observed_end", timestamp))


def packets(stream, diagnostics):
    """Garde les numéros de paquets du fichier, sans tri par timestamp."""
    magic = _read(stream, 4)
    pcap_magics = {b"\xd4\xc3\xb2\xa1": ("<", 10**6), b"\xa1\xb2\xc3\xd4": (">", 10**6),
                   b"\x4d\x3c\xb2\xa1": ("<", 10**9), b"\xa1\xb2\x3c\x4d": (">", 10**9)}
    if magic in pcap_magics:
        diagnostics["format"] = "pcap"
        endian, resolution = pcap_magics[magic]
        major, minor, _, _, snaplen, network = struct.unpack(endian + "HHiIII", _read(stream, 20))
        if (major, minor) != (2, 4) or network >> 16:
            raise CaptureError("Version ou indicateurs PCAP non pris en charge.")
        number = 0
        while header := stream.read(16):
            if len(header) != 16:
                raise CaptureError("En-tête de paquet PCAP tronqué.")
            seconds, subseconds, captured, original = struct.unpack(endian + "IIII", header)
            if subseconds >= resolution or captured > original or (snaplen and captured > snaplen):
                raise CaptureError("Longueurs ou timestamp PCAP invalides.")
            number += 1
            timestamp = Fraction(seconds) + Fraction(subseconds, resolution)
            _end(diagnostics, timestamp)
            yield Packet(number, 0, 0, network, timestamp, captured, original, _read(stream, captured))
        return
    if magic != b"\x0a\x0d\x0d\x0a":
        raise CaptureError("Format attendu : PCAPNG ou PCAP non compressé.")
    diagnostics["format"] = "pcapng"
    endian, section, number, interfaces = None, -1, 0, []
    while magic:
        if len(magic) != 4:
            raise CaptureError("Type de bloc tronqué.")
        if magic == b"\x0a\x0d\x0d\x0a":
            prefix = _read(stream, 8)
            bom = prefix[4:]
            if bom not in (b"\x4d\x3c\x2b\x1a", b"\x1a\x2b\x3c\x4d"):
                raise CaptureError("Byte-order magic PCAPNG invalide.")
            endian = "<" if bom[0] == 0x4D else ">"
            length = struct.unpack(endian + "I", prefix[:4])[0]
            if length < 28 or length % 4:
                raise CaptureError("Taille SHB invalide.")
            tail = _read(stream, length-12)
            body = bom + tail[:-4]
            if struct.unpack(endian + "I", tail[-4:])[0] != length:
                raise CaptureError("Tailles SHB contradictoires.")
            if struct.unpack_from(endian + "HH", body, 4) != (1, 0):
                raise CaptureError("Version PCAPNG autre que 1.0.")
            section += 1
            interfaces = []
        else:
            if endian is None:
                raise CaptureError("Bloc sans section.")
            block_type = struct.unpack(endian + "I", magic)[0]
            length = struct.unpack(endian + "I", _read(stream, 4))[0]
            if length < 12 or length % 4:
                raise CaptureError("Taille de bloc PCAPNG invalide.")
            tail = _read(stream, length-8)
            if struct.unpack(endian + "I", tail[-4:])[0] != length:
                raise CaptureError("Tailles de bloc contradictoires.")
            body = tail[:-4]
            if block_type == 1:
                if len(body) < 8:
                    raise CaptureError("IDB tronqué.")
                linktype, _, snaplen = struct.unpack_from(endian + "HHI", body)
                denominator, offset = 10**6, 0
                options = dict(_options(body[8:], endian))
                if 9 in options:
                    if len(options[9]) != 1:
                        raise CaptureError("if_tsresol invalide.")
                    value = options[9][0]
                    denominator = (2 ** (value & 127)) if value & 128 else (10 ** value)
                if 14 in options:
                    if len(options[14]) != 8:
                        raise CaptureError("if_tsoffset invalide.")
                    offset = struct.unpack(endian + "q", options[14])[0]
                interfaces.append((linktype, snaplen, denominator, offset))
            elif block_type == 6:
                if len(body) < 20:
                    raise CaptureError("EPB tronqué.")
                interface, high, low, captured, original = struct.unpack_from(endian + "IIIII", body)
                if interface >= len(interfaces):
                    raise CaptureError("EPB référant une interface absente.")
                linktype, snaplen, denominator, offset = interfaces[interface]
                padded = (captured+3) & ~3
                if captured > original or (snaplen and captured > snaplen) or len(body) < 20+padded:
                    raise CaptureError("Données EPB tronquées ou longueurs incohérentes.")
                for code, value in _options(body[20+padded:], endian):
                    if code == 4 and len(value) == 8:
                        diagnostics["reported_drops"] += struct.unpack(endian + "Q", value)[0]
                number += 1
                timestamp = Fraction((high << 32) | low, denominator) + offset
                _end(diagnostics, timestamp)
                yield Packet(number, section, interface, linktype, timestamp, captured, original, body[20:20+captured])
            elif block_type == 5:
                if len(body) < 12:
                    raise CaptureError("ISB tronqué.")
                interface, high, low = struct.unpack_from(endian + "III", body)
                if interface >= len(interfaces):
                    raise CaptureError("ISB référant une interface absente.")
                _, _, denominator, offset = interfaces[interface]
                _end(diagnostics, Fraction((high << 32) | low, denominator) + offset)
                diagnostics["statistics_blocks"] += 1
                for code, value in _options(body[12:], endian):
                    if code in (5, 7) and len(value) == 8:
                        diagnostics["reported_drops"] += struct.unpack(endian + "Q", value)[0]
            elif block_type in (2, 3):
                raise CaptureError("Bloc de paquets ancien/sans timestamp non pris en charge : réenregistrer en PCAPNG EPB.")
        magic = stream.read(4)


def usbpcap(packet):
    """Le pseudo-en-tête USBPcap est little-endian, même dans une section BE."""
    raw = packet.data
    if len(raw) < 27:
        raise CaptureError(f"Paquet {packet.number} : en-tête USBPcap tronqué.")
    size, irp, status, function, info, bus, device, endpoint, transfer, declared = struct.unpack_from("<HQIHBHHBBI", raw)
    if size < 27 or size > len(raw):
        raise CaptureError(f"Paquet {packet.number} : longueur d'en-tête USBPcap invalide.")
    return {"header_length": size, "irp_id": f"{irp:016x}", "status": f"{status:08x}",
            "urb_function": f"{function:04x}", "info": info, "bus": bus, "address": device,
            "endpoint": f"{endpoint:02x}", "direction": "IN" if endpoint & 128 else "OUT",
            "transfer": transfer, "stage": raw[27] if transfer == 2 and size >= 28 else None,
            "completion": bool(info & 1), "declared_data_length": declared,
            "payload_hex": raw[size:size+declared].hex(), "trailing_hex": raw[size+declared:].hex(),
            "truncated": len(raw)-size < declared or packet.captured_length < packet.original_length,
            "raw_packet_hex": raw.hex()}
