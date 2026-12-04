"""Nouvelle référence H après Appliquer, épinglée sans modifier les anciens outils."""

import json
from pathlib import Path

from backup import verify
from identical_reference import VerifiedReference
from protocol import LayerPages, ProtocolError, decode_input, validate_output
from protocol.identical import REFERENCE_FIRMWARE
from protocol.requests import EXPECTED_PRODUCT, PRODUCT_ID, USAGE, USAGE_PAGE, VENDOR_ID
from protocol.site_capture import SPARSE_SHA256, sha, trusted_site_plan

DEFAULT_SITE_REFERENCE_PATH = Path(__file__).resolve().parent/"backups/tryhard-read-only-20261113-161222-45c9ff33.json"
SITE_REFERENCE_SHA256 = "14dcf9fc034692cb598dcd97a18a0174a0d7b40be278af4fcfc4162e3a41b69f"


def load_site_reference(path=DEFAULT_SITE_REFERENCE_PATH):
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not verify(document) or document["integrity"]["sha256"] != SITE_REFERENCE_SHA256:
        raise ProtocolError("Référence site refusée : seule la nouvelle sauvegarde H précise est autorisée.")
    data = document["data"]
    if data["status"] != "verified_layers" or data["artifact_kind"] != "tryhard_read_only_backup":
        raise ProtocolError("Sauvegarde site non validée.")
    device = data["device"]
    if tuple(device[k] for k in ("vendor_id", "product_id", "usage_page", "usage")) != (VENDOR_ID, PRODUCT_ID, USAGE_PAGE, USAGE):
        raise ProtocolError("Identité USB de référence incompatible.")
    for key in ("identification", "final_identification"):
        if (data[key]["product"], data[key]["firmware_raw"]) != (EXPECTED_PRODUCT, REFERENCE_FIRMWARE):
            raise ProtocolError("Produit/firmware incompatible dans la référence site.")
    for report in data["reports"]:
        raw = bytes.fromhex(report["wire_hex"])
        if len(raw) != report["size"] or len(raw) != 64 or sha(raw) != report["sha256"]:
            raise ProtocolError("Rapport brut de référence site corrompu.")
        if report["direction"] == "OUT":
            validate_output(raw)  # Ancienne liste blanche de lecture uniquement, aucune écriture.
    tables = {"default": [], "fn": []}
    for reading in data["reads"]:
        layer = reading["layer"]
        if layer not in tables:
            raise ProtocolError("Section de référence inconnue.")
        pages = LayerPages(0x80 if layer == "default" else 0x82)
        for report in data["reports"]:
            if report["transaction"] == reading["transaction"] and report["direction"] == "IN":
                payload = decode_input(bytes.fromhex(report["wire_hex"]))
                if payload[0] == 0x18:
                    pages.add(payload)
        table = pages.assemble()
        if table.hex() != reading["decoded"]["table_hex"] or sha(table) != reading["decoded"]["sha256"]:
            raise ProtocolError("Table brute et résumé de référence site contradictoires.")
        tables[layer].append(table)
    for layer in tables:
        if len(tables[layer]) != 2 or tables[layer][0] != tables[layer][1]:
            raise ProtocolError("Deux lectures identiques sont requises pour chaque couche de référence site.")
    original = tables["default"][0]
    if sha(original) != SPARSE_SHA256 or original != trusted_site_plan().raw_original or any(tables["fn"][0]):
        raise ProtocolError("La nouvelle référence ne correspond pas exactement aux surcharges d'origine capturées.")
    return VerifiedReference(original, SITE_REFERENCE_SHA256, device["path_sha256"], EXPECTED_PRODUCT, REFERENCE_FIRMWARE)
