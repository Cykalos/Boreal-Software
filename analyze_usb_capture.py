"""Analyse hors ligne d'un PCAPNG/PCAP USBPcap ; aucun accès au clavier."""

import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4

from backup import seal, utc_now
from capture_analysis.analyzer import analyze


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyse locale USBPcap : tous les événements, rapports HID, délais et trames finales.")
    parser.add_argument("capture", type=Path)
    parser.add_argument("--list", action="store_true", help="Lister bus/adresses et VID:PID si descripteurs présents.")
    parser.add_argument("--bus", type=int)
    parser.add_argument("--address", type=int)
    parser.add_argument("--start-frame", type=int, default=1, help="Début de la fenêtre étudiée ; les autres événements restent exportés.")
    parser.add_argument("--end-frame", type=int)
    parser.add_argument("--output-dir", type=Path, help="Nouveau dossier de résultats uniquement.")
    args = parser.parse_args(argv)
    if args.list and (args.bus is not None or args.address is not None):
        parser.error("Choisir --list ou --bus B --address A.")
    if not args.list and (args.bus is None or args.address is None or not 0 <= args.bus <= 65535 or not 0 <= args.address <= 65535):
        parser.error("Indiquer --list ou les deux paramètres --bus B --address A.")
    if args.start_frame < 1 or (args.end_frame is not None and args.end_frame < args.start_frame):
        parser.error("Fenêtre de numéros de trames invalide.")
    folder = (args.output_dir or Path(__file__).resolve().parent / "captures" /
              f"analyse-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}").resolve()
    try:
        folder.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        print(f"ERREUR dossier : {exc}. Aucun fichier existant écrasé.", file=sys.stderr)
        return 2
    data = {"schema_version": 1, "artifact_kind": "tryhard_usb_capture_analysis", "tool_version": "0.1.0",
            "created_at_utc": utc_now(), "status": "in_progress", "capture_name": args.capture.name}
    code = 1
    try:
        with args.capture.open("rb") as stream:
            source_sha = hashlib.file_digest(stream, "sha256").hexdigest()
            stream.seek(0)
            data["source_sha256"] = source_sha
            data["analysis"] = analyze(stream, bus=args.bus, address=args.address,
                                       start_frame=args.start_frame, end_frame=args.end_frame)
            stream.seek(0)
            if hashlib.file_digest(stream, "sha256").hexdigest() != source_sha:
                raise ValueError("La capture a changé pendant l'analyse ; arrêter la capture avant analyse.")
        result = data["analysis"]
        for device in result["inventory"]:
            print(f"BUS={device['bus']} ADRESSE={device['address']} VID_PID={','.join(device['vid_pid_from_descriptor']) or 'non_capturé'} "
                  f"PAQUETS={device['packets']} ENDPOINTS={','.join(device['endpoints'])}")
        if args.list:
            data["status"] = "inventory_only"
        elif not result["usb_events"]:
            raise ValueError("Aucun événement pour ce bus et cette adresse. Vérifier le filtre USB.")
        else:
            summary = result["summary"]
            issues = (summary["truncated_frames"] or summary["usb_error_completion_frames"]
                      or result["diagnostics"]["reported_drops"] or result["diagnostics"]["timestamp_regression_frames"])
            data["status"] = "analyzed_with_warnings" if issues else "analyzed"
            print("RÉSUMÉ=" + json.dumps(summary, ensure_ascii=True))
        code = 0
    except Exception as exc:
        data.update(status="failed", error={"type": type(exc).__name__, "message": str(exc)})
        print(f"ARRÊT analyse : {exc}", file=sys.stderr)
    try:
        data["finished_at_utc"] = utc_now()
        document = seal(data)
        with (folder/"analysis.json").open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        rows = data.get("analysis", {}).get("usb_events", [])
        fields = ["frame", "section", "interface", "timestamp_seconds", "offset_ms", "delta_usb_ms", "delta_hid_ms",
                  "bus", "address", "endpoint", "direction", "completion", "irp_id", "urb_submit_frame",
                  "urb_completion_delay_ms", "transfer", "stage", "status", "urb_function", "data_event",
                  "hid_candidate", "opcode", "selector", "page", "slot", "declared_hid_length",
                  "in_analysis_window", "after_last_default_page_9", "after_last_fn_page_9", "after_last_layer_page_9",
                  "after_last_19_18_22_write", "nearest_preceding_hid_out_frame", "since_nearest_preceding_hid_out_ms",
                  "truncated", "payload_hex", "logical_data_hex", "raw_packet_hex"]
        for name, selected in (("usb_events.csv", rows), ("hid_reports.csv", [r for r in rows if r["hid_candidate"]])):
            with (folder/name).open("x", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(selected)
        with (folder/"timeline.txt").open("x", encoding="utf-8", newline="\n") as handle:
            handle.write("Ordre du fichier ; delta USB entre événements sélectionnés ; HEX = données complètes de l'événement.\n")
            for row in rows:
                kind = "COMPLETE" if row["completion"] else "SUBMIT"
                flags = ",".join(k.removeprefix("after_") for k,v in row.items() if k.startswith("after_") and v)
                handle.write(f"#{row['frame']:06d} +{row['offset_ms']:.6f}ms Δ={row['delta_usb_ms']}ms "
                             f"{row['direction']} EP={row['endpoint']} {kind} IRP={row['irp_id']} "
                             f"STATUS={row['status']} HID={row['hid_candidate']} OP={row['opcode']} "
                             f"SEL={row['selector']} PAGE={row['page']} SLOT={row['slot']} APRÈS={flags} "
                             f"HEX={row['payload_hex']}\n")
        print(f"STATUT={data['status']}")
        print(f"DOSSIER={folder}")
        print(f"SHA256_CONTENU={document['integrity']['sha256']}")
        print("Aucun accès HID, réseau ni exécution de commande capturée. Conservez aussi la capture originale.")
    except OSError as exc:
        print(f"ERREUR résultats : {exc}", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
