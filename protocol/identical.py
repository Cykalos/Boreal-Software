"""Seule écriture autorisée en phase 3 : dix pages défaut connues, inchangées."""

from dataclasses import dataclass
import hashlib

from .requests import RequestBlocked

REFERENCE_DOCUMENT_SHA256 = "24cc9accdbbec61f0a468413eb802e954b2746d99aad55d7c876fe22098ecd54"
DEFAULT_TABLE_SHA256 = "1aab960aadfaa99ad43799ba2791ce304aa1f82e0a9b0388449c9348d4f88dc7"
REFERENCE_FIRMWARE = "V3.17.03"


@dataclass(frozen=True)
class IdenticalDefaultPlan:
    """Valeurs immuables ; revalidation complète avant chaque envoi."""

    reference_document_sha256: str
    reference_table: bytes
    frames: tuple[bytes, ...]


def build_identical_plan(table: bytes, reference_table: bytes,
                         reference_document_sha256: str) -> IdenticalDefaultPlan:
    """Pas d'encodeur général : table ET empreinte de sauvegarde sont épinglées."""
    if (reference_document_sha256 != REFERENCE_DOCUMENT_SHA256
            or type(table) is not bytes or type(reference_table) is not bytes
            or len(table) != 528 or table != reference_table
            or hashlib.sha256(table).hexdigest() != DEFAULT_TABLE_SHA256):
        raise RequestBlocked("Seule la table défaut exacte de la sauvegarde validée est autorisée.")
    frames = []
    for page in range(10):
        data = table[56 * page:56 * (page + 1)]
        payload = bytes([0x18, 0, 0, page, len(data)]) + data
        frames.append(bytes([1]) + payload + bytes(63 - len(payload)))
    return IdenticalDefaultPlan(reference_document_sha256, reference_table, tuple(frames))


def validate_identical_plan(plan: IdenticalDefaultPlan) -> None:
    if type(plan) is not IdenticalDefaultPlan:
        raise RequestBlocked("Plan d'écriture identique requis.")
    expected = build_identical_plan(plan.reference_table, plan.reference_table,
                                    plan.reference_document_sha256)
    if type(plan.frames) is not tuple or plan.frames != expected.frames:
        raise RequestBlocked("Les dix pages ne correspondent pas exactement à la sauvegarde.")
    if any(type(frame) is not bytes for frame in plan.frames):
        raise RequestBlocked("Les rapports doivent être immuables.")


def validate_identical_output(data: bytes, page: int, plan: IdenticalDefaultPlan) -> None:
    """Vérifie table entière, SHA-256, en-tête, page, taille et remplissage."""
    validate_identical_plan(plan)
    if type(page) is not int or page not in range(10):
        raise RequestBlocked("Page d'écriture hors limites.")
    if type(data) is not bytes or data != plan.frames[page]:
        raise RequestBlocked("Rapport bloqué : seule cette page défaut exacte est autorisée.")
