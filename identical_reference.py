"""Chargement de l'unique sauvegarde approuvée, avant tout accès HID."""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from backup import verify
from protocol import LayerPages, ProtocolError, decode_input, validate_output
from protocol.identical import (DEFAULT_TABLE_SHA256, REFERENCE_DOCUMENT_SHA256,
                                REFERENCE_FIRMWARE, build_identical_plan)
from protocol.requests import EXPECTED_PRODUCT, PRODUCT_ID, USAGE, USAGE_PAGE, VENDOR_ID

DEFAULT_REFERENCE_PATH = Path(__file__).resolve().parent / "backups" / "tryhard-read-only-20261113-113949-b0e946b3.json"


@dataclass(frozen=True)
class VerifiedReference:
    table: bytes
    document_sha256: str
    path_sha256: str
    product: str
    firmware_raw: str


def load_verified_reference(path: Path) -> VerifiedReference:
    document = json.loads(path.read_text(encoding="utf-8"))
    if not verify(document) or document["integrity"]["sha256"] != REFERENCE_DOCUMENT_SHA256:
        raise ProtocolError("Référence refusée : ce n'est pas le contenu JSON précisément validé.")
    data = document["data"]
    if data["status"] != "verified_layers" or data["artifact_kind"] != "tryhard_read_only_backup":
        raise ProtocolError("Référence non validée.")
    device = data["device"]
    if tuple(device[key] for key in ("vendor_id", "product_id", "usage_page", "usage")) != (
            VENDOR_ID, PRODUCT_ID, USAGE_PAGE, USAGE):
        raise ProtocolError("L'identité USB de référence ne correspond pas au Tryhard.")
    for name in ("identification", "final_identification"):
        if (data[name]["product"] != EXPECTED_PRODUCT
                or data[name]["firmware_raw"] != REFERENCE_FIRMWARE):
            raise ProtocolError("Produit ou firmware de référence incorrect.")
    for report in data["reports"]:
        raw = bytes.fromhex(report["wire_hex"])
        if len(raw) != report["size"] or hashlib.sha256(raw).hexdigest() != report["sha256"]:
            raise ProtocolError("Rapport brut de référence corrompu.")
        if report["direction"] == "OUT":
            validate_output(raw)
    # Reconstruire depuis les entrées HID, pas seulement depuis le résumé JSON.
    defaults = []
    for read in data["reads"]:
        pages = LayerPages(0x80 if read["layer"] == "default" else 0x82)
        for report in data["reports"]:
            if report["transaction"] == read["transaction"] and report["direction"] == "IN":
                payload = decode_input(bytes.fromhex(report["wire_hex"]))
                if payload[0] == 0x18:
                    pages.add(payload)
        table = pages.assemble()
        if (table.hex() != read["decoded"]["table_hex"]
                or hashlib.sha256(table).hexdigest() != read["decoded"]["sha256"]):
            raise ProtocolError("Données brutes et décodées de référence différentes.")
        if read["layer"] == "default":
            defaults.append(table)
    if len(defaults) != 2 or defaults[0] != defaults[1]:
        raise ProtocolError("Il faut deux lectures défaut identiques dans la référence.")
    build_identical_plan(defaults[0], defaults[1], REFERENCE_DOCUMENT_SHA256)
    if hashlib.sha256(defaults[0]).hexdigest() != DEFAULT_TABLE_SHA256:
        raise ProtocolError("Empreinte défaut de référence incorrecte.")
    return VerifiedReference(defaults[0], REFERENCE_DOCUMENT_SHA256,
                             device["path_sha256"], EXPECTED_PRODUCT, REFERENCE_FIRMWARE)
