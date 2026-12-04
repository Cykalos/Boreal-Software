"""Essai de persistance de PgDn après débranchement USB, puis restauration."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

from backup import utc_now, verify
from identical_reference import DEFAULT_REFERENCE_PATH, load_verified_reference
from persistence_transport import PersistenceTransport
from protocol.identical import DEFAULT_TABLE_SHA256
from protocol.single_key import BEFORE, AFTER, KEY_INDEX, MODIFIED_TABLE_SHA256, build_single_key_plan
from read_only import _timeout
from transport import TransportError, choose_device, discover
from usb_cycle import UsbCycleMonitor
from write_identical_test import _checkpoint


class ReconnectNotFound(TransportError):
    """Délai d'énumération dépassé ; aucune commande de reprise envoyée."""


def _reconnect_timeout(value):
    seconds = float(value)
    if not 1 <= seconds <= 30:
        raise argparse.ArgumentTypeError("Le délai de reconnexion doit être entre 1 et 30 secondes.")
    return seconds


def main(argv=None, *, hid_module=None, input_fn=input, sleeper=time.sleep,
         clock=time.monotonic, monitor_factory=UsbCycleMonitor) -> int:
    parser = argparse.ArgumentParser(description="Persistance de PgDn après coupure USB puis restauration ; sans Fn/reset/firmware.")
    parser.add_argument("--backup", type=Path, default=DEFAULT_REFERENCE_PATH,
                        help="Sauvegarde d'origine validée uniquement.")
    parser.add_argument("--output", type=Path, help="Nouveau journal JSON, sans écrasement.")
    parser.add_argument("--device", type=int)
    parser.add_argument("--timeout", type=_timeout, default=3.0)
    parser.add_argument("--reconnect-timeout", type=_reconnect_timeout, default=15.0)
    parser.add_argument("--restore-only", action="store_true",
                        help="Relire puis restaurer l'origine ; ne jamais appliquer PgDn standard.")
    args = parser.parse_args(argv)
    recovery_command = (f'& "{Path(sys.executable).resolve()}" "{Path(__file__).resolve()}"'
                        f' --backup "{args.backup.resolve()}" --restore-only')
    session = {"schema_version": 1, "tool_version": "0.4.1", "artifact_kind": "tryhard_persistence_test",
               "status": "in_progress", "created_at_utc": utc_now(),
               "mode": "restore_only" if args.restore_only else "persistence_test",
               "confirmation_oui": False, "restoration_required": bool(args.restore_only),
               "original_sha256": DEFAULT_TABLE_SHA256, "modified_sha256": MODIFIED_TABLE_SHA256,
               "change": {"key": "PgDn", "index": KEY_INDEX, "row_zero_based": 4,
                          "column_zero_based": 15, "before_hex": BEFORE.hex(), "after_hex": AFTER.hex()},
               "reports": [], "verification_reads": [], "enumerations": [],
               "persistence_survived": None, "recovery_command_powershell": recovery_command,
               "warnings": ["ACK probable sans numéro de page : corrélation séquentielle seulement.",
                            "Présence USB échantillonnée ; alimentation électrique non mesurée.",
                            "Aucun accès Fn, reset, firmware ni reprise automatique d'un envoi en échec."]}
    output = (args.output or Path(__file__).resolve().parent / "backups" /
              f"tryhard-persistence-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.json").resolve()
    if output.suffix.lower() != ".json":
        parser.error("Le journal doit avoir l'extension .json.")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        handle = output.open("x+", encoding="utf-8", newline="\n")
    except OSError as exc:
        print(f"ERREUR fichier : {exc}. Aucun accès HID effectué.", file=sys.stderr)
        return 2
    device = transport = monitor = None
    code = 1
    started = clock()

    def checkpoint():
        if transport is not None:
            session["transport_state"] = transport.state
            session["restoration_required"] = transport.restore_required
        _checkpoint(handle, session)

    def select_initial(reference):
        choices, observed = discover(hid_module)
        session["enumerations"].append({"phase": "initial", "at_utc": utc_now(), "devices": observed})
        checkpoint()
        choice = choose_device(choices, args.device)
        if choice.metadata.get("path_sha256") != reference.path_sha256:
            raise TransportError("Chemin HID différent de la sauvegarde : aucun appareil ouvert. Utilisez le même port USB.")
        return choice

    def wait_reconnect(reference):
        deadline = clock() + args.reconnect_timeout
        while True:
            choices, observed = discover(hid_module)
            session["enumerations"].append({"phase": "reconnect", "at_utc": utc_now(), "devices": observed})
            checkpoint()
            matched = [c for c in choices if c.metadata.get("path_sha256") == reference.path_sha256]
            if matched:
                return choose_device(matched, None)
            remaining = deadline - clock()
            if remaining <= 0:
                raise ReconnectNotFound("Clavier d'origine non retrouvé après rebranchement. Aucun nouvel appareil ouvert.")
            sleeper(min(0.5, remaining))

    def open_transport(choice, reference, epoch, allow_apply=False):
        nonlocal device, transport
        session.setdefault("connections", []).append({"epoch": epoch, "device": choice.metadata,
                                                      "open_attempted_at_utc": utc_now()})
        checkpoint()
        device = hid_module.device()
        device.open_path(choice.path)
        new_transport = PersistenceTransport(device, session["reports"], reference, timeout=args.timeout,
                                             checkpoint=checkpoint, sleeper=sleeper, clock=clock,
                                             run_started=started, connection_epoch=epoch, allow_apply=allow_apply)
        new_transport.verification_reads = session["verification_reads"]
        new_transport.restore_required = session["restoration_required"]
        transport = new_transport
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
        reference = load_verified_reference(args.backup)
        plan = build_single_key_plan(reference.table, reference.document_sha256)
        session.update(reference_document_sha256=reference.document_sha256,
                       planned_apply_frames_hex=[] if args.restore_only else [f.hex() for f in plan.apply_frames],
                       planned_restore_frames_hex=[f.hex() for f in plan.restore_frames])
        checkpoint()
        if hid_module is None:
            import hid as hid_module
        session["hidapi_python_version"] = str(getattr(hid_module, "__version__", "unknown"))
        open_transport(select_initial(reference), reference, 0, allow_apply=not args.restore_only)
        if args.restore_only:
            print("Restauration seule : lecture de l'identité et double lecture de la couche défaut…")
            session["recovery_inspection"] = transport.inspect_known_state(plan, "restore_only_inspection")
            print(f"État reconnu : {transport.known_table}. Aucune nouvelle modification de PgDn n'est autorisée.")
            if transport.known_table == "modified":
                for page, frame in enumerate(plan.restore_frames):
                    print(f"RESTAURATION PAGE {page:02d} : {frame.hex(' ')}")
            session["status"] = "awaiting_restore_confirmation"
            checkpoint()
            confirmation = input_fn("Tapez exactement OUI pour restaurer/vérifier l'origine, sinon Entrée pour annuler : ")
            if confirmation != "OUI":
                session["status"] = "cancelled"
                code = 0
            else:
                session["confirmation_oui"] = True
                session["restore_action"] = transport.restore_known_state(plan, confirmation)
                session.update(status="restored_only_verified", restored_sha256=DEFAULT_TABLE_SHA256)
                code = 0
        else:
            print("Vérification de l'identité et de la table d'origine…")
            session["before_preview"] = transport.verify_current()
            print(f"SHA-256 origine : {DEFAULT_TABLE_SHA256}")
            print(f"PgDn, index 103 (ligne 4, colonne 15) : {BEFORE.hex(' ').upper()} → {AFTER.hex(' ').upper()}.")
            print("Une seule entrée change ; seule la page 7 diffère.")
            print(f"SHA-256 temporaire : {MODIFIED_TABLE_SHA256}")
            for page, frame in enumerate(plan.apply_frames):
                print(f"PAGE {page:02d} : {frame.hex(' ')}")
            print("OUI autorise la modification puis la restauration exacte de l'origine après rebranchement.")
            print(f"Si une reprise est nécessaire, commande de restauration seule :\n{recovery_command}")
            session["status"] = "awaiting_confirmation"
            checkpoint()
            confirmation = input_fn("Tapez exactement OUI pour commencer, sinon Entrée pour annuler : ")
            if confirmation != "OUI":
                session["status"] = "cancelled"
                code = 0
            else:
                session.update(confirmation_oui=True, confirmed_at_utc=utc_now(), status="applying")
                checkpoint()
                session["before_write"] = transport.apply_single_key(plan, confirmation)
                print("Modification vérifiée deux fois ; 10 ACK reçus, seule l'entrée 103 a changé.")
                transport.state = "waiting_usb_cycle"
                close_device()  # L'ancien handle ne sera jamais réutilisé.
                session.update(status="awaiting_usb_cycle", hid_closed_before_pause=True)
                checkpoint()
                monitor = monitor_factory(hid_module, reference.path_sha256, clock=clock)
                monitor.start()
                print("Débranchez le clavier USB, attendez AU MOINS 10 secondes, puis rebranchez-le au même port.")
                print("Attendez environ 11 secondes pour tenir compte de l'échantillonnage de présence USB.")
                while True:
                    answer = input_fn("Après rebranchement, tapez OK (ou ANNULER pour restaurer sans valider le cycle) : ")
                    if answer in ("OK", "ANNULER"):
                        break
                    print("Tapez OK après rebranchement, ou ANNULER ; aucune commande HID pendant cette pause.")
                session["usb_cycle"] = monitor.stop()
                monitor = None
                session["usb_cycle"].update(user_answer=answer, confirmed_at_utc=utc_now())
                session["status"] = "reconnecting"
                checkpoint()
                open_transport(wait_reconnect(reference), reference, 1)
                print("Nouveau canal ouvert : contrôle d'identité et deux relectures de la couche défaut…")
                session["after_reconnect"] = transport.inspect_known_state(plan)
                valid_cycle = session["usb_cycle"]["cycle_observed_at_least_10s"] and answer == "OK"
                if valid_cycle:
                    session["persistence_survived"] = transport.known_table == "modified"
                    print("Modification conservée après le cycle USB." if session["persistence_survived"]
                          else "Modification non conservée : la table d'origine est déjà présente.")
                else:
                    print("Cycle USB d'au moins 10 secondes non confirmé : résultat de persistance indéterminé.")
                session["status"] = "restoring"
                checkpoint()
                session["restore_action"] = transport.restore_known_state(plan, "OUI")
                session.update(status=("persisted_and_restored" if session["persistence_survived"] is True
                                      else "not_persisted_original_verified" if valid_cycle
                                      else "cycle_not_verified_and_restored"), restored_sha256=DEFAULT_TABLE_SHA256)
                code = 0 if valid_cycle else 1
        if session.get("restored_sha256"):
            print(f"Origine vérifiée deux fois : {DEFAULT_TABLE_SHA256}")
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
        session["batches"] = {}
        for batch in ("apply", "restore"):
            writes = [r for r in session["reports"] if r["phase"] == "single_key_write" and r.get("batch") == batch]
            acks = [r for r in session["reports"] if r.get("disposition") == "probable_write_ack" and r.get("batch") == batch]
            session["batches"][batch] = {"attempted": len(writes), "sent": sum(r.get("delivery") == "sent" for r in writes),
                                         "probable_acks": len(acks)}
        try:
            with handle:
                checkpoint()
            saved = json.loads(output.read_text(encoding="utf-8"))
            if saved["data"] != session or not verify(saved):
                raise ValueError("Contrôle d'intégrité du journal échoué.")
            print(f"STATUT={session['status']}")
            print(f"PERSISTANCE={session['persistence_survived']}")
            print(f"RESTAURATION_REQUISE={session['restoration_required']}")
            print(f"JSON={output}")
            print(f"SHA256_CONTENU={saved['integrity']['sha256']}")
            print("Renvoyez la sortie complète et ce JSON. Ne relancez pas automatiquement l'essai.")
        except Exception as exc:
            print(f"ERREUR journal local : {exc}", file=sys.stderr)
            code = 2
        if session["restoration_required"]:
            print("ORIGINE NON CONFIRMÉE RESTAURÉE. Rebranchez au même port puis lancez uniquement :", file=sys.stderr)
            print(recovery_command, file=sys.stderr)
            print("La restauration seule refuse toute table autre que les deux états exacts connus.", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
