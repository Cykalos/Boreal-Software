"""Rejeu du seul Appliquer capturé : surcharge PgDn supprimée, cycle USB, restauration."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

from backup import utc_now, verify
from persistence_test import ReconnectNotFound, _reconnect_timeout
from protocol.site_capture import CAPTURE_PATH, SPARSE_SHA256, load_site_plan, sha
from read_only import _timeout
from site_replay_transport import SiteReplayTransport
from site_reference import DEFAULT_SITE_REFERENCE_PATH, load_site_reference
from transport import TransportError, choose_device, discover
from usb_cycle import UsbCycleMonitor
from write_identical_test import _checkpoint


def main(argv=None, *, hid_module=None, input_fn=input, sleeper=time.sleep,
         clock=time.monotonic, monitor_factory=UsbCycleMonitor):
    parser = argparse.ArgumentParser(description="Rejeu capturé strict, PgDn natif puis restauration exacte ; aucun reset/firmware.")
    parser.add_argument("--capture", type=Path, default=CAPTURE_PATH)
    parser.add_argument("--backup", type=Path, default=DEFAULT_SITE_REFERENCE_PATH)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--device", type=int)
    parser.add_argument("--timeout", type=_timeout, default=3.0)
    parser.add_argument("--reconnect-timeout", type=_reconnect_timeout, default=15.0)
    parser.add_argument("--restore-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Afficher et journaliser les plans sans charger HID ni ouvrir le clavier.")
    args = parser.parse_args(argv)
    output = (args.output or Path(__file__).resolve().parent/"backups"/
              f"tryhard-site-apply-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.json").resolve()
    if output.suffix.lower() != ".json":
        parser.error("Le journal doit être un nouveau fichier .json.")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        handle = output.open("x+", encoding="utf-8", newline="\n")
    except OSError as exc:
        print(f"ERREUR fichier : {exc}. Aucun accès HID.", file=sys.stderr)
        return 2
    recovery = (f'& "{Path(sys.executable).resolve()}" "{Path(__file__).resolve()}" --restore-only'
                f' --capture "{args.capture.resolve()}" --backup "{args.backup.resolve()}"')
    session = {"schema_version": 1, "tool_version": "0.5.1", "artifact_kind": "tryhard_captured_site_apply_test",
               "created_at_utc": utc_now(), "status": "in_progress", "confirmation_oui": False,
               "mode": "restore_only" if args.restore_only else "apply_cycle_restore",
               "dry_run": args.dry_run, "restoration_required": args.restore_only and not args.dry_run,
               "persistence_survived": None, "reports": [], "verification_reads": [], "batches": [],
               "connections": [], "enumerations": [], "recovery_command_powershell": recovery,
               "warnings": ["18/80 renvoie ici les surcharges stockées, sans développer les valeurs natives.",
                            "Rejeu isolé de 111 OUT issus de la capture, dont un heartbeat au milieu.",
                            "ACK probables comptés par famille, sans appariement certain à une page.",
                            "Timing JavaScript visé, non garanti par Windows/hidapi ; aucune reprise automatique.",
                            "Intention et plan persistés avant la rafale ; rapports persistés en fin ou sur exception.",
                            "Aucun reset, flash, bootloader, changement de profil ni autre fonction."]}
    device = transport = monitor = None
    started = clock()
    session["run_started_monotonic_seconds"] = started
    code = 1

    def checkpoint():
        if transport is not None:
            session.update(transport_state=transport.state, restoration_required=transport.restore_required)
        _checkpoint(handle, session)

    def choose(reference, reconnect=False):
        deadline = clock() + (args.reconnect_timeout if reconnect else 0)
        while True:
            choices, metadata = discover(hid_module)
            session["enumerations"].append({"phase": "reconnect" if reconnect else "initial", "at_utc": utc_now(), "devices": metadata})
            checkpoint()
            if not reconnect:
                candidate = choose_device(choices, args.device)
                if candidate.metadata.get("path_sha256") != reference.path_sha256:
                    raise TransportError("Chemin différent de l'origine : aucun appareil ouvert. Utiliser le même port USB.")
                return candidate
            matches = [c for c in choices if c.metadata.get("path_sha256") == reference.path_sha256]
            if matches:
                return choose_device(matches)
            if clock() >= deadline:
                raise ReconnectNotFound("Clavier d'origine introuvable ; arrêt, restauration seule requise.")
            sleeper(min(0.5, deadline-clock()))

    def open_device(reference, plan, epoch, reconnect=False):
        nonlocal device, transport
        choice = choose(reference, reconnect)
        session["connections"].append({"epoch": epoch, "device": choice.metadata, "open_attempt_at_utc": utc_now()})
        checkpoint()
        device = hid_module.device()
        device.open_path(choice.path)
        new = SiteReplayTransport(device, session["reports"], reference, plan, checkpoint=checkpoint,
                                  clock=clock, sleeper=sleeper, timeout=args.timeout, connection_epoch=epoch,
                                  run_started=started, allow_apply=not args.restore_only and epoch == 0)
        new.restore_required = session["restoration_required"]
        new.verification_reads = session["verification_reads"]
        new.batch_results = session["batches"]
        transport = new
        session["connections"][-1]["opened_at_utc"] = utc_now()
        checkpoint()

    def close_device():
        nonlocal device
        if device is not None:
            device.close()
            device = None
            session["connections"][-1]["closed_at_utc"] = utc_now()
            checkpoint()

    try:
        plan = load_site_plan(args.capture)
        reference = load_site_reference(args.backup)
        if reference.table != plan.raw_original:
            raise ValueError("Sauvegarde brute différente des surcharges d'origine capturées.")
        session.update(capture_sha256=plan.source_sha256, reference_document_sha256=reference.document_sha256,
                       table_semantics={"read_18_80": "raw_stored_table_not_always_expanded", "write_18_00": "override_table"},
                       original_readback_sha256=sha(plan.raw_original), expected_readback_sha256=sha(plan.raw_expected),
                       original_overrides_hex=plan.overrides_original.hex(), modified_overrides_hex=plan.overrides_modified.hex(),
                       planned_apply_hex=[f.hex() for f in plan.modified], planned_restore_hex=[f.hex() for f in plan.original],
                       source_seqs=list(plan.source_seqs), offsets_ms=list(plan.offsets_ms),
                       captured_read_whitelist=[{"label": r.label, "wire_hex": r.frame.hex()} for r in plan.reads])
        checkpoint()
        print("Capture vérifiée ; index 103 : surcharge 13 E7 2C 00 vers 00 00 00 00 (défaut firmware).")
        print("Une seule trame diffère : position 58, séquence source 492, page défaut 7, octets wire 26..28.")
        print(f"État brut requis : {sha(plan.raw_original)} ; relecture modifiée attendue : {sha(plan.raw_expected)}.")
        print("La relecture attendue garde 00 00 00 00 à l'index 103 ; elle ne développe pas PageDown en 00 4E 00 00.")
        variants = [("RESTAURATION", plan.original)] if args.restore_only else [("APPLICATION", plan.modified), ("RESTAURATION", plan.original)]
        for label, frames in variants:
            print(f"{label} : 111 OUT ; SHA-256 concaténé = {sha(b''.join(frames))}")
            for index, frame in enumerate(frames):
                print(f"{label} {index:03d} SEQ={plan.source_seqs[index]} T={plan.offsets_ms[index]:.3f}ms : {frame.hex(' ')}")
        if args.dry_run:
            session["status"] = "planned_only"
            print("Simulation des plans uniquement : aucun chargement HID, aucune énumération ni ouverture.")
            code = 0
        else:
            if hid_module is None:
                import hid as hid_module
            open_device(reference, plan, 0)
            print("Vérification et sauvegarde courantes : identité, capacités, défaut/Fn doubles, macros et avancé vides…")
            session["before_preview"] = transport.verify_state("before_preview", None if args.restore_only else "original")
            session["status"] = "awaiting_confirmation"
            checkpoint()
            print(f"Commande de restauration seule en cas d'arrêt :\n{recovery}")
            print("OUI autorise les plans affichés : application puis restauration exacte, ou restauration seule selon le mode.")
            answer = input_fn("Tapez exactement OUI pour envoyer, sinon Entrée pour annuler : ")
            if answer != "OUI":
                session["status"] = "cancelled"
                code = 0
            else:
                session.update(confirmation_oui=True, confirmed_at_utc=utc_now())
                checkpoint()
                if not args.restore_only:
                    print("Recontrôle courant puis rejeu capturé sans attente d'ACK par page…")
                    session["before_apply"] = transport.apply(answer)
                    print("111 OUT envoyés, 110 ACK probables reçus. Aucune relecture ni heartbeat ajouté avant débranchement.")
                    close_device()
                    session.update(status="awaiting_usb_cycle", hid_closed_before_pause=True)
                    checkpoint()
                    monitor = monitor_factory(hid_module, reference.path_sha256, clock=clock)
                    monitor.start()
                    print("Débranchez, attendez au moins 10 secondes (environ 11 pour l'échantillonnage), rebranchez au même port.")
                    while True:
                        cycle_answer = input_fn("Après rebranchement, tapez OK (ou ANNULER pour restaurer sans conclure) : ")
                        if cycle_answer in ("OK", "ANNULER"):
                            break
                    session["usb_cycle"] = monitor.stop()
                    monitor = None
                    session["usb_cycle"]["user_answer"] = cycle_answer
                    session["status"] = "reconnecting"
                    checkpoint()
                    open_device(reference, plan, 1, reconnect=True)
                    session["after_reconnect"] = transport.verify_state("after_reconnect")
                    valid_cycle = session["usb_cycle"]["cycle_observed_at_least_10s"] and cycle_answer == "OK"
                    if valid_cycle:
                        session["persistence_survived"] = session["after_reconnect"]["table_state"] == "modified"
                    print(f"Après cycle : {session['after_reconnect']['table_state']} ; persistance = {session['persistence_survived']}")
                session["status"] = "restoring"
                checkpoint()
                print("Rejeu EXACT des 111 OUT d'origine, puis contrôle complet de restauration…")
                session["after_restore"] = transport.restore("OUI")
                session["restored_sha256"] = SPARSE_SHA256
                if args.restore_only:
                    session["status"], code = "restored_only_verified", 0
                else:
                    session["status"] = ("persisted_and_restored" if session["persistence_survived"] is True else
                                         "not_persisted_and_restored" if valid_cycle else "cycle_not_verified_and_restored")
                    code = 0 if valid_cycle else 1
                print(f"Origine brute restaurée et vérifiée deux fois : {SPARSE_SHA256}")
    except (Exception, KeyboardInterrupt) as exc:
        session.update(status="device_not_found_restore_required" if isinstance(exc, ReconnectNotFound) else "failed",
                       error={"type": type(exc).__name__, "message": str(exc) or "Interrompu par l'utilisateur."})
        print(f"ARRÊT : {session['error']['message']}", file=sys.stderr)
    finally:
        if monitor is not None:
            try:
                session["usb_cycle"] = monitor.stop()
            except Exception as exc:
                session["monitor_close_error"] = {"type": type(exc).__name__, "message": str(exc)}
        try:
            close_device()
        except Exception as exc:
            session.update(status="failed", close_error={"type": type(exc).__name__, "message": str(exc)})
            code = 1
        session["finished_at_utc"] = utc_now()
        try:
            with handle:
                checkpoint()
            doc = json.loads(output.read_text(encoding="utf-8"))
            if not verify(doc) or doc["data"] != session:
                raise ValueError("Intégrité du journal incorrecte.")
            print(f"STATUT={session['status']}")
            print(f"PERSISTANCE={session['persistence_survived']}")
            print(f"RESTAURATION_REQUISE={session['restoration_required']}")
            for batch in session["batches"]:
                print(f"LOT_{batch['variant'].upper()}_OUT={batch['sent']}/111 ACK={batch['acks']} "
                      f"DERNIER_OUT_MS={batch.get('last_out_offset_ms')} RETARD_MAX_MS={batch.get('max_lateness_ms')}")
            print(f"JSON={output}")
            print(f"SHA256_CONTENU={doc['integrity']['sha256']}")
            print("Renvoyez toute la sortie et ce JSON. Ne relancez pas automatiquement l'essai.")
        except Exception as exc:
            print(f"ERREUR journal : {exc}", file=sys.stderr)
            code = 2
        if session["restoration_required"]:
            print(f"Origine non confirmée restaurée. Rebrancher au même port puis utiliser uniquement :\n{recovery}", file=sys.stderr)
            print("La reprise refuse une table effective inconnue ou des données Fn/macros/avancé non vides.", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
