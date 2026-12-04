"""Premier essai utilisateur : réécrire exactement la table défaut validée."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from backup import seal, utc_now, verify
from identical_reference import DEFAULT_REFERENCE_PATH, load_verified_reference
from identical_transport import IdenticalDefaultTransport
from protocol.identical import DEFAULT_TABLE_SHA256, build_identical_plan
from read_only import _timeout
from transport import TransportError, choose_device, discover


def _checkpoint(handle, session: dict) -> None:
    """Réécrit uniquement le nouveau journal réservé par ce lancement."""
    document = seal(session)
    handle.seek(0)
    json.dump(document, handle, ensure_ascii=False, indent=2, allow_nan=False)
    handle.write("\n")
    handle.truncate()
    handle.flush()
    os.fsync(handle.fileno())


def main(argv=None, *, hid_module=None, input_fn=input, sleeper=None) -> int:
    parser = argparse.ArgumentParser(description="Essai limité : dix pages défaut identiques à la sauvegarde validée.")
    parser.add_argument("--backup", type=Path, default=DEFAULT_REFERENCE_PATH,
                        help="Même contenu JSON approuvé uniquement ; pas de référence alternative.")
    parser.add_argument("--output", type=Path, help="Nouveau journal JSON ; aucun écrasement.")
    parser.add_argument("--device", type=int, help="Indice de l'interface compatible.")
    parser.add_argument("--timeout", type=_timeout, default=3.0)
    args = parser.parse_args(argv)
    session = {"schema_version": 1, "tool_version": "0.3.1",
               "artifact_kind": "tryhard_identical_write_test", "status": "in_progress",
               "created_at_utc": utc_now(), "scope": "identical_default_layer_only",
               "expected_default_sha256": DEFAULT_TABLE_SHA256,
               "confirmation_oui": False, "restoration_ready": False,
               "reports": [], "post_reads": [],
               "warnings": ["Un ACK probable nul est exigé par page ; les relectures restent nécessaires.",
                            "Arrêt sans reprise ni restauration automatique si une page échoue.",
                            "La persistance après débranchement n'est pas vérifiée par cet essai."]}
    output = args.output or Path(__file__).resolve().parent / "backups" / (
        f"tryhard-identical-test-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.json")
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
    code = 1
    try:
        reference = load_verified_reference(args.backup)
        plan = build_identical_plan(reference.table, reference.table, reference.document_sha256)
        session["reference_document_sha256"] = reference.document_sha256
        session["planned_frames_hex"] = [frame.hex() for frame in plan.frames]
        _checkpoint(handle, session)
        if hid_module is None:
            import hid as hid_module
        session["hidapi_python_version"] = str(getattr(hid_module, "__version__", "unknown"))
        choices, observed = discover(hid_module)
        session["enumeration"] = observed
        choice = choose_device(choices, args.device)
        if choice.metadata.get("path_sha256") != reference.path_sha256:
            raise TransportError("Chemin HID différent de la sauvegarde : appareil non ouvert.")
        session["device"] = choice.metadata
        device = hid_module.device()
        device.open_path(choice.path)
        kwargs = {"timeout": args.timeout, "checkpoint": lambda: _checkpoint(handle, session)}
        if sleeper is not None:
            kwargs["sleeper"] = sleeper  # Injection réservée aux tests hors matériel.
        transport = IdenticalDefaultTransport(device, session["reports"], reference, **kwargs)
        print("Vérification du produit, du firmware et de la couche défaut actuelle…")
        session["before_preview"] = transport.verify_current()
        session["status"] = "awaiting_confirmation"
        _checkpoint(handle, session)
        print(f"SHA-256 défaut vérifié : {DEFAULT_TABLE_SHA256}")
        print("Voici les dix rapports HID complets qui seraient envoyés (report ID inclus) :")
        for page, frame in enumerate(plan.frames):
            print(f"PAGE {page:02d} : {frame.hex(' ')}")
        print("Ces dix pages réécrivent uniquement la couche défaut, sans modifier un seul octet.")
        print("Aucune commande Fn, reset, firmware ou autre fonction ne sera envoyée.")
        confirmation = input_fn("Tapez exactement OUI pour envoyer ces dix pages, sinon Entrée pour annuler : ")
        if confirmation != "OUI":
            session["status"] = "cancelled"
            print("Annulé : aucune page d'écriture envoyée.")
            code = 0
        else:
            session.update(confirmation_oui=True, confirmed_at_utc=utc_now(), status="confirmed_rechecking")
            _checkpoint(handle, session)
            print("Nouvelle vérification après confirmation, puis envoi unique des dix pages…")
            session["before_write"] = transport.write_identical_default(plan, confirmation)
            session["status"] = "written_verifying"
            _checkpoint(handle, session)
            for repeat in (1, 2):
                print(f"Relecture défaut {repeat}/2…")
                decoded = transport.read_default()
                session["post_reads"].append({"repeat": repeat, "decoded": decoded})
                _checkpoint(handle, session)
            session.update(status="verified_identical", identical_post_reads=True)
            print("Les deux relectures sont identiques octet par octet à la sauvegarde.")
            code = 0
    except (Exception, KeyboardInterrupt) as exc:
        session.update(status="failed", error={"type": type(exc).__name__,
                       "message": str(exc) or "Interrompu par l'utilisateur."})
        print(f"ARRÊT : {session['error']['message']}", file=sys.stderr)
    finally:
        if device is not None:
            try:
                device.close()
            except Exception as exc:
                session.update(status="failed", close_error={"type": type(exc).__name__, "message": str(exc)})
                code = 1
        writes = [entry for entry in session["reports"] if entry["phase"] == "identical_default_write"]
        session.update(finished_at_utc=utc_now(), configuration_write_reports_attempted=len(writes),
                       configuration_write_reports_sent=sum(entry.get("delivery") == "sent" for entry in writes))
        try:
            with handle:
                _checkpoint(handle, session)
            saved = json.loads(output.read_text(encoding="utf-8"))
            if saved["data"] != session or not verify(saved):
                raise ValueError("Échec de vérification du journal enregistré.")
            print(f"STATUT={session['status']}")
            print(f"PAGES_ECRITURE_ENVOYEES={session['configuration_write_reports_sent']}/10")
            print(f"JSON={output}")
            print(f"SHA256_CONTENU={saved['integrity']['sha256']}")
            print("Renvoyez la sortie complète et ce JSON, même en cas d'échec. Ne relancez pas automatiquement.")
        except Exception as exc:
            print(f"ERREUR journal local : {exc}", file=sys.stderr)
            code = 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
