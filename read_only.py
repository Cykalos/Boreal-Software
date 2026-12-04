"""Outil hors ligne : exécuté sur le clavier uniquement à l'initiative de l'utilisateur."""

import argparse
import json
import math
from pathlib import Path
import sys
from uuid import uuid4
from datetime import datetime

from backup import utc_now, verify, write_reserved
from reader import collect, new_session
from transport import ReadOnlyTransport, TransportError, choose_device, discover


def _timeout(value: str) -> float:
    result = float(value)
    if not math.isfinite(result) or not 0.2 <= result <= 15:
        raise argparse.ArgumentTypeError("Délai requis : entre 0,2 et 15 secondes.")
    return result


def main(argv=None, *, hid_module=None) -> int:
    parser = argparse.ArgumentParser(description="Tryhard : lectures HID autorisées uniquement, sans réseau.")
    parser.add_argument("--list", action="store_true", help="Énumérer seulement ; aucun appareil ouvert.")
    parser.add_argument("--device", type=int, help="Indice d'une interface compatible si plusieurs appareils.")
    parser.add_argument("--output", type=Path, help="Nouveau fichier JSON ; jamais écrasé.")
    parser.add_argument("--timeout", type=_timeout, default=3.0, help="Délai par requête, en secondes (défaut 3).")
    args = parser.parse_args(argv)
    session = new_session()
    output = args.output or (Path(__file__).resolve().parent / "backups" /
                            f"tryhard-read-only-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.json")
    output = output.resolve()
    if output.suffix.lower() != ".json":
        parser.error("Le fichier de résultat doit avoir l'extension .json.")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        # Réserver AVANT l'import natif, l'énumération ou l'ouverture du matériel.
        handle = output.open("x", encoding="utf-8", newline="\n")
    except OSError as exc:
        print(f"ERREUR fichier : {exc}. Aucun accès HID effectué.", file=sys.stderr)
        return 2

    device = None
    code = 1
    try:
        if hid_module is None:
            try:
                import hid as hid_module
            except ImportError as exc:
                raise TransportError("hidapi absent. Exécuter setup_offline.ps1 ; aucun téléchargement automatique.") from exc
        session["hidapi_python_version"] = str(getattr(hid_module, "__version__", "unknown"))
        choices, observed = discover(hid_module)
        session["enumeration"] = observed
        session["compatible_interfaces"] = [choice.metadata for choice in choices]
        for index, choice in enumerate(choices):
            print(f"Interface {index} : 2E3C:C365 FF1B:0091 ; MI={choice.metadata.get('interface_number')}")
        if args.list:
            session.update(status="enumeration_only", finished_at_utc=utc_now())
            print(f"{len(choices)} interface(s) compatible(s). Aucun appareil ouvert.")
            code = 0
        else:
            choice = choose_device(choices, args.device)
            session["device"] = choice.metadata
            print("Lecture seule : aucune modification de configuration, aucun reset ni firmware.")
            device = hid_module.device()
            device.open_path(choice.path)
            transport = ReadOnlyTransport(device, session["reports"], timeout=args.timeout)
            collect(transport, session)
            code = 0
    except (Exception, KeyboardInterrupt) as exc:
        session.update(status="failed", artifact_kind="tryhard_read_only_diagnostic",
                       error={"type": type(exc).__name__, "message": str(exc) or "Interrompu par l'utilisateur."},
                       finished_at_utc=utc_now())
        print(f"ARRÊT : {session['error']['message']}", file=sys.stderr)
    finally:
        if device is not None:
            try:
                device.close()
            except Exception as exc:
                session.update(status="failed", artifact_kind="tryhard_read_only_diagnostic",
                               close_error={"type": type(exc).__name__, "message": str(exc)})
                code = 1
        try:
            with handle:
                document = write_reserved(handle, session)
            saved = json.loads(output.read_text(encoding="utf-8"))
            if saved != document or not verify(saved):
                raise ValueError("Le contrôle de relecture/intégrité du fichier a échoué.")
            print(f"STATUT={session['status']}")
            print(f"JSON={output}")
            print(f"SHA256_CONTENU={saved['integrity']['sha256']}")
            print("Renvoyez la sortie du terminal et ce fichier JSON, même en cas d'échec.")
        except Exception as exc:
            print(f"ERREUR sauvegarde locale : {exc}", file=sys.stderr)
            code = 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
