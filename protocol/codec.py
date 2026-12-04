"""Décodeurs stricts, sans accès au matériel. Offsets sans report ID."""

import hashlib
import re

from .requests import PAYLOAD_SIZE, REPORT_ID, WIRE_SIZE


class ProtocolError(ValueError):
    """Réponse incompatible avec le format étudié ; aucun repli automatique."""


def decode_input(wire: bytes) -> bytes:
    """hidapi inclut l'identifiant des rapports numérotés dans les entrées.

    Ni ajout/retrait heuristique d'un octet, ni acceptation d'une trame tronquée.
    Le transport conserve toujours le rapport original avant ce contrôle.
    """
    if type(wire) is not bytes or len(wire) != WIRE_SIZE:
        raise ProtocolError(f"Rapport attendu : 64 octets ; reçus : {len(wire)}.")
    if wire[0] != REPORT_ID:
        raise ProtocolError(f"Report ID inattendu : {wire[0]:02X}.")
    return wire[1:]


def _check(payload: bytes, opcode: int) -> None:
    if type(payload) is not bytes or len(payload) != PAYLOAD_SIZE:
        raise ProtocolError("Charge utile attendue : exactement 63 octets.")
    if payload[0] != opcode:
        raise ProtocolError(f"Opcode attendu {opcode:02X}, reçu {payload[0]:02X}.")


def decode_identification(payload: bytes) -> dict:
    """Reproduit la borne exclusive p[4] du site, sans inventer un firmware."""
    _check(payload, 0x0D)
    if payload[3] != 0:
        raise ProtocolError(f"Identification principale : indicateur p[3]={payload[3]:02X} inattendu.")
    end = payload[4]
    if not 5 < end <= PAYLOAD_SIZE:
        raise ProtocolError(f"Identification : borne p[4]={end} invalide.")
    try:
        text = payload[5:end].decode("utf-8", errors="strict").rstrip("\x00")
    except UnicodeDecodeError as exc:
        raise ProtocolError("Identification : texte UTF-8 invalide.") from exc
    fields = text.split(",")
    if len(fields) < 6 or not fields[4] or not fields[5]:
        raise ProtocolError("Identification : produit/version absents selon la borne du site.")
    version = re.sub(r"[\x00-\x08\x0e-\x1f]", "", fields[5]).replace("V", "").replace("_", ".")
    if not version:
        raise ProtocolError("Identification : version vide après normalisation.")
    result = {"text": text, "fields": fields, "product": fields[4],
              "firmware_raw": fields[5], "firmware_display": version,
              "p4": end, "parse_rule": "site_p5_to_p4_exclusive_unconfirmed",
              "trailing_hex": payload[end:].hex()}
    # Une éventuelle autre interprétation est conservée comme diagnostic.
    # Elle ne sert jamais à contourner un échec d'identité ou de décodage.
    if 5 + end <= PAYLOAD_SIZE:
        alternative = payload[5:5 + end].decode("utf-8", errors="replace").rstrip("\x00")
        if alternative != text:
            result["alternative_if_p4_were_length"] = alternative
    return result


def decode_capabilities(payload: bytes) -> dict:
    """Sépare les capacités stables des octets d'état susceptibles de changer."""
    _check(payload, 0x01)
    flags = {"socd": payload[14] == 1}
    for name, mask in (("per_key_calibration", 1), ("custom_light", 2),
                       ("switch_choice", 4), ("poll_rate", 8), ("dead_band", 16),
                       ("music_rhythm", 32), ("nkro_6kro_switch", 128)):
        flags[name] = bool(payload[17] & mask)
    for name, mask in (("high_precision", 1), ("gamepad", 4), ("rs", 8),
                       ("rkrt", 16), ("dks_mouse", 32), ("mds", 64),
                       ("travel_precision", 128)):
        flags[name] = bool(payload[18] & mask)
    return {"flags": flags, "capability_bytes_hex": bytes([payload[14], payload[17], payload[18]]).hex(),
            "state": {"music_active": payload[21] == 1,
                      "six_key_mode": bool(payload[22] & 1)},
            "source_slice_hex": payload[5:23].hex(),
            "optional_reads_enabled": []}


def decode_identification_auxiliary(payload: bytes) -> dict:
    """Rapport complémentaire 0D observé sur le firmware 3.17.03 (preuve H).

    Le sens de ses champs reste inconnu. Seul l'en-tête effectivement observé
    est accepté ; les autres variantes ne sont jamais ignorées silencieusement.
    """
    _check(payload, 0x0D)
    if payload[1:5] != bytes.fromhex("00000132"):
        raise ProtocolError("En-tête du complément d'identification non reconnu.")
    try:
        prefix = payload[5:50].split(b"\x00", 1)[0].decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ProtocolError("Complément d'identification : préfixe UTF-8 invalide.") from exc
    return {"page_indicator": 1, "p4": 50, "text_prefix": prefix,
            "payload_hex": payload.hex(), "interpretation": "opaque_auxiliary_unconfirmed"}


def decode_fn_state(payload: bytes) -> dict:
    _check(payload, 0x0E)
    length = payload[4]
    if length != 22:
        raise ProtocolError(f"Bitmap Fn attendu : 22 colonnes ; reçues : {length}.")
    bitmap = payload[5:27]
    if any(value & 0xC0 for value in bitmap):
        raise ProtocolError("Bitmap Fn : bits hors des six lignes étudiées.")
    return {"bitmap_hex": bitmap.hex(),
            "indices": [22 * row + column for column, value in enumerate(bitmap)
                        for row in range(6) if value & (1 << row)]}


def decode_table(table: bytes) -> dict:
    """Préserve les 132 entrées, même inconnues ou absentes de l'interface."""
    if type(table) is not bytes or len(table) != 528:
        raise ProtocolError("Table de couche attendue : exactement 528 octets.")
    entries = []
    for index in range(132):
        raw = table[4 * index:4 * index + 4]
        entry = {"index": index, "row": index // 22, "column": index % 22,
                 "raw_hex": raw.hex(), "type": raw[0], "bytes": list(raw)}
        if raw == bytes(4):
            entry["interpretation"] = "default_or_unspecified_unconfirmed"
        elif raw[0] == 0:
            entry.update(interpretation="simple_usage", usage=raw[1], code3=raw[2], code4=raw[3])
        elif raw[0] == 0x12:
            entry.update(interpretation="combination", modifier=raw[1], usage=raw[2], code4=raw[3])
        else:
            entry["interpretation"] = "raw_preserved"
        entries.append(entry)
    return {"size": 528, "sha256": hashlib.sha256(table).hexdigest(),
            "table_hex": table.hex(), "entries": entries}
