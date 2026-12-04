"""Phase 4 : PgDn standard temporaire, test physique, restauration contrôlée."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from uuid import uuid4

from backup import utc_now, verify
from identical_reference import DEFAULT_REFERENCE_PATH, load_verified_reference
from protocol.identical import DEFAULT_TABLE_SHA256
from protocol.single_key import (AFTER, BEFORE, KEY_COLUMN, KEY_INDEX, KEY_ROW,
                                 MODIFIED_TABLE_SHA256, build_single_key_plan)
from read_only import _timeout
from single_key_transport import SingleKeyTransport
from transport import TransportError, choose_device, discover
from write_identical_test import _checkpoint


def main(argv=None, *, hid_module=None, input_fn=input, sleeper=None) -> int:
    parser = argparse.ArgumentParser(description="PgDn standard temporaire puis restauration ; aucun accès Fn/reset/firmware.")
    parser.add_argument("--backup", type=Path, default=DEFAULT_REFERENCE_PATH,
                        help="Uniquement le contenu de la sauvegarde déjà validée.")
    parser.add_argument("--output", type=Path, help="Nouveau journal JSON, sans écrasement.")
    parser.add_argument("--device", type=int)
    parser.add_argument("--timeout", type=_timeout, default=3.0)
    args = parser.parse_args(argv)
    session = {"schema_version": 1, "tool_version": "0.4.0",
               "artifact_kind": "tryhard_single_key_test", "status": "in_progress",
               "created_at_utc": utc_now(), "scope": "fixed_pgdn_default_then_restore",
               "confirmation_oui": False, "restoration_required": False,
               "original_sha256": DEFAULT_TABLE_SHA256, "modified_sha256": MODIFIED_TABLE_SHA256,
               "change": {"key": "PgDn", "index": KEY_INDEX, "row_zero_based": KEY_ROW,
                          "column_zero_based": KEY_COLUMN, "before_hex": BEFORE.hex(), "after_hex": AFTER.hex()},
               "reports": [], "verification_reads": [],
               "physical_check": {"status": "not_performed"},
               "warnings": ["ACK probable sans numéro de page : corrélation séquentielle seulement.",
                            "Aucun reset, flash, accès Fn ni restauration après erreur de communication.",
                            "La persistance après débranchement n'est pas testée."]}
    output = args.output or Path(__file__).resolve().parent / "backups" / (
        f"tryhard-single-key-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.json")
    output = output.resolve()
    if output.suffix.lower() != ".json":
        parser.error("Le journal doit avoir l'extension .json.")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        handle = output.open("x+", encoding="utf-8", newline="\n")
    except OSError as exc:
        print(f"ERREUR fichier : {exc}. Aucun accès HID effectué.", file=sys.stderr)
        return 2
    device = None
    transport = None
    code = 1

    def checkpoint():
        if transport is not None:
            session["transport_state"] = transport.state
            session["restoration_required"] = transport.restore_required
        _checkpoint(handle, session)

    try:
        reference = load_verified_reference(args.backup)
        plan = build_single_key_plan(reference.table, reference.document_sha256)
        session["reference_document_sha256"] = reference.document_sha256
        session["planned_apply_frames_hex"] = [frame.hex() for frame in plan.apply_frames]
        session["planned_restore_frames_hex"] = [frame.hex() for frame in plan.restore_frames]
        checkpoint()
        if hid_module is None:
            import hid as hid_module
        session["hidapi_python_version"] = str(getattr(hid_module, "__version__", "unknown"))
        choices, observed = discover(hid_module)
        session["enumeration"] = observed
        choice = choose_device(choices, args.device)
        if choice.metadata.get("path_sha256") != reference.path_sha256:
            raise TransportError("Chemin HID différent de la sauvegarde : aucun appareil ouvert.")
        session["device"] = choice.metadata
        device = hid_module.device()
        device.open_path(choice.path)
        kwargs = {"timeout": args.timeout, "checkpoint": checkpoint}
        if sleeper is not None:
            kwargs["sleeper"] = sleeper
        transport = SingleKeyTransport(device, session["reports"], reference, **kwargs)
        session["verification_reads"] = transport.verification_reads
        print("Vérification de l'identité et de la couche défaut d'origine…")
        session["before_preview"] = transport.verify_current()
        session["status"] = "awaiting_confirmation"
        checkpoint()
        print(f"PgDn : index {KEY_INDEX}, ligne {KEY_ROW}, colonne {KEY_COLUMN} (matrice à partir de zéro).")
        print(f"AVANT : {BEFORE.hex(' ').upper()} ; APRÈS : {AFTER.hex(' ').upper()} (PageDown standard).")
        print("Une seule entrée change ; les autres octets restent identiques. Seule la page 7 diffère.")
        print(f"SHA-256 origine : {DEFAULT_TABLE_SHA256}")
        print(f"SHA-256 temporaire : {MODIFIED_TABLE_SHA256}")
        for page, frame in enumerate(plan.apply_frames):
            print(f"PAGE {page:02d} : {frame.hex(' ')}")
        print("OUI autorise ces dix pages ET les dix pages de restauration exacte de l'origine après le test.")
        confirmation = input_fn("Tapez exactement OUI pour commencer, sinon Entrée pour annuler : ")
        if confirmation != "OUI":
            session["status"] = "cancelled"
            print("Annulé : aucune écriture envoyée.")
            code = 0
        else:
            session.update(confirmation_oui=True, confirmed_at_utc=utc_now(), status="applying")
            checkpoint()
            print("Recontrôle après confirmation, puis modification avec un ACK attendu par page…")
            session["before_write"] = transport.apply_single_key(plan, confirmation)
            session["status"] = "awaiting_physical_check"
            checkpoint()
            print("Modification vérifiée deux fois : seule l'entrée 103 a changé.")
            print("PAUSE : ouvrez un long texte dans un éditeur, placez le curseur en haut et appuyez sur PgDn.")
            print("Vérifiez que PgDn descend d'une page. Revenez ensuite dans ce terminal.")
            print("OK confirme le comportement observé puis restaure. ANNULER restaure sans valider le test physique.")
            try:
                while True:
                    answer = input_fn("Après l'essai physique, tapez OK (ou ANNULER pour restaurer sans validation) : ")
                    if answer in ("OK", "ANNULER"):
                        session["physical_check"] = {"status": "confirmed_by_user" if answer == "OK" else "cancelled_by_user",
                                                     "at_utc": utc_now()}
                        break
                    print("Réponse non reconnue. Tapez OK ou ANNULER ; la restauration reste en attente.")
            except (EOFError, KeyboardInterrupt) as exc:
                session["physical_check"] = {"status": "interrupted", "type": type(exc).__name__, "at_utc": utc_now()}
                print("Pause interrompue : restauration de l'origine autorisée par le OUI initial.")
            session["status"] = "restoring"
            checkpoint()
            print("Restauration exacte de l'origine : dix pages avec ACK, puis deux relectures…")
            transport.restore_original(plan)
            confirmed = session["physical_check"]["status"] == "confirmed_by_user"
            session.update(status="verified_changed_and_restored" if confirmed else "restored_without_physical_confirmation",
                           restored_sha256=DEFAULT_TABLE_SHA256)
            print(f"Origine restaurée et vérifiée deux fois : {DEFAULT_TABLE_SHA256}")
            code = 0 if confirmed else 1
    except (Exception, KeyboardInterrupt) as exc:
        session.update(status="failed", error={"type": type(exc).__name__,
                       "message": str(exc) or "Interrompu par l'utilisateur."})
        print(f"ARRÊT : {session['error']['message']}", file=sys.stderr)
    finally:
        if transport is not None:
            session["transport_state"] = transport.state
            session["restoration_required"] = transport.restore_required
        if device is not None:
            try:
                device.close()
            except Exception as exc:
                session.update(status="failed", close_error={"type": type(exc).__name__, "message": str(exc)})
                code = 1
        session["finished_at_utc"] = utc_now()
        session["batches"] = {}
        for batch in ("apply", "restore"):
            writes = [r for r in session["reports"] if r["phase"] == "single_key_write" and r.get("batch") == batch]
            acks = [r for r in session["reports"] if r.get("disposition") == "probable_write_ack" and r.get("batch") == batch]
            session["batches"][batch] = {"attempted": len(writes),
                                         "sent": sum(r.get("delivery") == "sent" for r in writes),
                                         "probable_acks": len(acks)}
        try:
            with handle:
                checkpoint()
            saved = json.loads(output.read_text(encoding="utf-8"))
            if saved["data"] != session or not verify(saved):
                raise ValueError("Le contrôle d'intégrité du journal a échoué.")
            print(f"STATUT={session['status']}")
            print(f"RESTAURATION_REQUISE={session['restoration_required']}")
            print(f"JSON={output}")
            print(f"SHA256_CONTENU={saved['integrity']['sha256']}")
            print("Renvoyez la sortie complète et ce JSON. Ne relancez pas automatiquement après un échec.")
        except Exception as exc:
            print(f"ERREUR journal local : {exc}", file=sys.stderr)
            code = 2
        if session["restoration_required"]:
            print("ATTENTION : l'origine n'est pas confirmée restaurée. Conservez le journal ; aucun reset ni reprise automatique.", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
