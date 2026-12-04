"""Chronologie exhaustive d'une adresse USB, interprétation HID prudente."""

from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction
import hashlib
import struct

from .pcap import CaptureError, packets, usbpcap


def seconds(value):
    with localcontext() as context:
        context.prec = 60
        return format(Decimal(value.numerator) / Decimal(value.denominator), ".18f")


def milliseconds(value):
    return round(float(value * 1000), 6)


def analyze(stream, *, bus=None, address=None, start_frame=1, end_frame=None):
    diagnostics = {"reported_drops": 0, "statistics_blocks": 0}
    inventory, rows, active = {}, [], {}
    total, ignored = 0, Counter()
    previous_time = None
    timestamp_regressions = []
    for packet in packets(stream, diagnostics):
        total += 1
        if previous_time is not None and packet.timestamp < previous_time:
            timestamp_regressions.append(packet.number)
        previous_time = packet.timestamp
        if packet.linktype != 249:
            ignored[str(packet.linktype)] += 1
            continue
        row = usbpcap(packet)
        key = (packet.section, packet.interface, row["bus"], row["address"], row["irp_id"])
        if row["completion"]:
            request = active.get(key)
        else:
            request = active.setdefault(key, {"timestamp": packet.timestamp, "frame": packet.number, "setup": None})
        data = bytes.fromhex(row["payload_hex"])
        setup = request["setup"] if request else None
        if row["transfer"] == 2 and row["stage"] == 0 and len(data) >= 8:
            bm_type, b_request, value, index, length = struct.unpack_from("<BBHHH", data)
            setup = {"bmRequestType": bm_type, "bRequest": b_request, "wValue": value,
                     "wIndex": index, "wLength": length}
            if request:
                request["setup"] = setup
            data = data[8:]
        if setup is not None and row["transfer"] == 2:
            row["direction"] = "IN" if setup["bmRequestType"] & 128 else "OUT"
        row["control_setup"] = setup
        row["logical_data_hex"] = data.hex()
        row["urb_submit_frame"] = request["frame"] if request else None
        row["urb_completion_delay_ms"] = (milliseconds(packet.timestamp-request["timestamp"])
                                          if request and row["completion"] else None)
        if row["completion"]:
            active.pop(key, None)

        inv_key = (row["bus"], row["address"])
        inv = inventory.setdefault(inv_key, {"bus": row["bus"], "address": row["address"], "packets": 0,
                                             "endpoints": set(), "vid_pid_from_descriptor": set()})
        inv["packets"] += 1
        inv["endpoints"].add(row["endpoint"])
        # Le descripteur DEVICE n'est identifié que comme réponse GET_DESCRIPTOR.
        if (setup and row["completion"] and row["status"] == "00000000" and setup["bRequest"] == 6
                and setup["wValue"] >> 8 == 1 and len(data) >= 18 and data[:2] == b"\x12\x01"):
            vid, pid = struct.unpack_from("<HH", data, 8)
            inv["vid_pid_from_descriptor"].add(f"{vid:04X}:{pid:04X}")
        if bus is None or (row["bus"], row["address"]) != (bus, address):
            continue
        row.update(frame=packet.number, section=packet.section, interface=packet.interface,
                   timestamp_seconds=seconds(packet.timestamp),
                   timestamp_fraction=[packet.timestamp.numerator, packet.timestamp.denominator],
                   in_analysis_window=packet.number >= start_frame and (end_frame is None or packet.number <= end_frame))
        row["delta_usb_ms"] = milliseconds(packet.timestamp - Fraction(*rows[-1]["timestamp_fraction"])) if rows else None
        row["offset_ms"] = milliseconds(packet.timestamp - Fraction(*rows[0]["timestamp_fraction"])) if rows else 0
        # Un seul côté porte normalement les données : soumission OUT ou fin IN.
        row["data_event"] = (bool(data) and row["transfer"] in (1, 2, 3)
                             and ((row["direction"] == "OUT" and not row["completion"])
                                  or (row["direction"] == "IN" and row["completion"])))
        row["hid_candidate"] = bool(row["data_event"] and len(data) == 64 and data[0] == 1
                                     and not row["truncated"])
        row["opcode"] = f"{data[1]:02X}" if row["hid_candidate"] else None
        row["selector"] = f"{data[2]:02X}" if row["hid_candidate"] else None
        row["page"] = int.from_bytes(data[3:5], "big") if row["opcode"] in ("18", "19") else None
        row["declared_hid_length"] = data[5] if row["hid_candidate"] else None
        row["slot"] = data[2] if row["opcode"] == "22" else None
        row["report_sha256"] = hashlib.sha256(data).hexdigest() if row["data_event"] else None
        rows.append(row)

    devices = []
    for inv in inventory.values():
        inv["endpoints"] = sorted(inv["endpoints"])
        inv["vid_pid_from_descriptor"] = sorted(inv["vid_pid_from_descriptor"])
        devices.append(inv)
    capture_end = diagnostics.pop("observed_end", None)
    diagnostics.update(total_packets=total, non_usbpcap_packets_by_linktype=dict(ignored),
                       timestamp_regression_frames=timestamp_regressions,
                       observed_end_seconds=seconds(capture_end) if capture_end is not None else None,
                       end_time_basis="ISB_and_last_packet" if diagnostics["statistics_blocks"] else "last_packet_only")
    result = {"inventory": devices, "diagnostics": diagnostics, "usb_events": rows,
              "selection": {"bus": bus, "address": address, "start_frame": start_frame, "end_frame": end_frame},
              "interpretation_limits": [
                  "Chaque événement URB est conservé, même sans données, en erreur ou hors fenêtre d'analyse.",
                  "Candidat HID : données de 64 octets commençant par 01 ; l'usage FF1B n'est pas prouvé par cette forme seule.",
                  "Pas de déduplication par contenu. Les données OUT viennent des soumissions, IN des fins de transfert.",
                  "Les délais sont ceux des événements capturés par Windows, pas des mesures électriques.",
                  "Aucun appariement certain entre ACK HID sans numéro de page et pages émises en rafale.",
                  "L'absence de commande supplémentaire dans une capture n'exclut ni pertes non signalées ni capture incomplète."]}
    if bus is not None:
        result["summary"] = summarize(rows, capture_end)
    return result


def summarize(rows, capture_end):
    candidates = [r for r in rows if r["hid_candidate"]]
    previous = previous_out = None
    for row in candidates:
        timestamp = Fraction(*row["timestamp_fraction"])
        row["delta_hid_ms"] = milliseconds(timestamp - Fraction(*previous["timestamp_fraction"])) if previous else None
        row["nearest_preceding_hid_out_frame"] = previous_out["frame"] if previous_out else None
        row["since_nearest_preceding_hid_out_ms"] = (milliseconds(timestamp-Fraction(*previous_out["timestamp_fraction"]))
                                                       if previous_out else None)
        previous = row
        if row["direction"] == "OUT":
            previous_out = row
    window = [r for r in candidates if r["in_analysis_window"]]
    outs = [r for r in window if r["direction"] == "OUT"]
    layer_writes = [r for r in outs if r["opcode"] == "18" and r["selector"] in ("00", "02")]
    family_writes = [r for r in outs if r["opcode"] in ("18", "19", "22")
                     and int(r["selector"], 16) < 128]
    barriers = {}
    for name, selector in (("last_default_page_9", "00"), ("last_fn_page_9", "02")):
        found = [r for r in layer_writes if r["selector"] == selector and r["page"] == 9]
        barriers[name] = found[-1]["frame"] if found else None
    barriers["last_layer_page_9"] = max((v for v in barriers.values() if v is not None), default=None)
    barriers["last_19_18_22_write"] = family_writes[-1]["frame"] if family_writes else None
    for name, frame in barriers.items():
        for row in rows:
            row["after_"+name] = frame is not None and row["frame"] > frame and row["in_analysis_window"]

    batches, partial = [], {}
    for row in layer_writes:
        key = (row["section"], row["interface"], row["endpoint"], row["selector"])
        current = partial.setdefault(key, [])
        if row["page"] == 0 and current:
            batches.append(_layer_batch(current))
            current.clear()
        current.append(row)
        if row["page"] == 9:
            batches.append(_layer_batch(current))
            current.clear()
    batches.extend(_layer_batch(value) for value in partial.values() if value)
    last = family_writes[-1] if family_writes else None
    return {"selected_usb_events": len(rows), "hid_candidate_events": len(candidates),
            "hid_counts_in_window": dict(Counter(r["direction"]+"/"+r["opcode"]+"/"+r["selector"] for r in window)),
            "outside_19_18_22_out_frames": [r["frame"] for r in outs if r["opcode"] not in ("19", "18", "22")],
            "unclassified_data_frames": [r["frame"] for r in rows if r["data_event"] and not r["hid_candidate"] and r["in_analysis_window"]],
            "usb_error_completion_frames": [r["frame"] for r in rows if r["completion"] and r["status"] != "00000000"],
            "truncated_frames": [r["frame"] for r in rows if r["truncated"]],
            "barriers": barriers,
            "events_after_barriers": {name: [r["frame"] for r in rows if r["after_"+name]] for name in barriers},
            "layer_write_batches": batches,
            "advanced_slots_observed": [r["slot"] for r in outs if r["opcode"] == "22"],
            "observed_tail_after_last_family_write_ms": (milliseconds(capture_end-Fraction(*last["timestamp_fraction"]))
                                                          if capture_end is not None and last else None)}


def _layer_batch(rows):
    lengths = [r["declared_hid_length"] for r in rows]
    complete = [r["page"] for r in rows] == list(range(10)) and lengths == [56]*9+[24]
    data = b"".join(bytes.fromhex(r["logical_data_hex"])[6:6+r["declared_hid_length"]] for r in rows) if complete else b""
    return {"selector": rows[0]["selector"], "frames": [r["frame"] for r in rows],
            "pages": [r["page"] for r in rows], "lengths": lengths, "complete_528_bytes": complete,
            "sha256": hashlib.sha256(data).hexdigest() if complete else None,
            "entry_103_hex": data[412:416].hex() if complete else None,
            "all_zero": not any(data) if complete else None}
