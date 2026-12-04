"""Exception de phase 4 : PgDn standard puis retour exact à la référence."""

from dataclasses import dataclass
import hashlib

from .identical import (DEFAULT_TABLE_SHA256, REFERENCE_DOCUMENT_SHA256,
                        build_identical_plan)
from .requests import RequestBlocked

KEY_INDEX = 103
KEY_ROW, KEY_COLUMN = 4, 15  # Coordonnées de matrice à partir de zéro.
BEFORE = bytes.fromhex("13e72c00")
AFTER = bytes.fromhex("004e0000")
MODIFIED_TABLE_SHA256 = "a675aff670d9e2f172ba6d21f2c00f08dab08cf6ce8f4608aa88714b1b842f8d"


@dataclass(frozen=True)
class SingleKeyPlan:
    reference_document_sha256: str
    original: bytes
    modified: bytes
    apply_frames: tuple[bytes, ...]
    restore_frames: tuple[bytes, ...]


def different_entries(first: bytes, second: bytes) -> list[int]:
    if type(first) is not bytes or type(second) is not bytes or len(first) != 528 or len(second) != 528:
        raise RequestBlocked("Comparaison de deux tables complètes de 528 octets requise.")
    return [index for index in range(132) if first[4*index:4*index+4] != second[4*index:4*index+4]]


def build_single_key_plan(original: bytes, reference_document_sha256: str) -> SingleKeyPlan:
    # Réutiliser la validation épinglée de la référence avant toute construction.
    restore = build_identical_plan(original, original, reference_document_sha256)
    if original[4*KEY_INDEX:4*KEY_INDEX+4] != BEFORE or divmod(KEY_INDEX, 22) != (KEY_ROW, KEY_COLUMN):
        raise RequestBlocked("L'entrée PgDn attendue ne correspond pas à la sauvegarde.")
    modified = original[:4*KEY_INDEX] + AFTER + original[4*KEY_INDEX+4:]
    if (different_entries(original, modified) != [KEY_INDEX]
            or hashlib.sha256(modified).hexdigest() != MODIFIED_TABLE_SHA256):
        raise RequestBlocked("La modification autorisée doit viser uniquement PgDn, indice 103.")
    frames = []
    for page in range(10):
        data = modified[56*page:56*(page+1)]
        payload = bytes([0x18, 0, 0, page, len(data)]) + data
        frames.append(bytes([1]) + payload + bytes(63-len(payload)))
    return SingleKeyPlan(REFERENCE_DOCUMENT_SHA256, original, modified, tuple(frames), restore.frames)


def validate_single_key_plan(plan: SingleKeyPlan) -> None:
    if type(plan) is not SingleKeyPlan:
        raise RequestBlocked("Plan fixe PgDn/restauration requis.")
    expected = build_single_key_plan(plan.original, plan.reference_document_sha256)
    if (type(plan.modified) is not bytes or plan.modified != expected.modified
            or type(plan.apply_frames) is not tuple or plan.apply_frames != expected.apply_frames
            or type(plan.restore_frames) is not tuple or plan.restore_frames != expected.restore_frames
            or any(type(frame) is not bytes for frame in plan.apply_frames + plan.restore_frames)):
        raise RequestBlocked("Plan différent des deux tables exactes autorisées.")


def validate_single_key_output(frame: bytes, page: int, batch: str, plan: SingleKeyPlan) -> None:
    validate_single_key_plan(plan)
    if type(page) is not int or page not in range(10) or batch not in ("apply", "restore"):
        raise RequestBlocked("Lot ou page hors périmètre.")
    expected = plan.apply_frames if batch == "apply" else plan.restore_frames
    if type(frame) is not bytes or frame != expected[page]:
        raise RequestBlocked("Seule cette page exacte du lot PgDn/restauration est autorisée.")
