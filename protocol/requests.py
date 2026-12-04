"""Seules les requêtes de lecture explicitement autorisées sont encodables."""

from enum import Enum
from types import MappingProxyType

REPORT_ID = 0x01
PAYLOAD_SIZE = 63
WIRE_SIZE = 64
VENDOR_ID = 0x2E3C
PRODUCT_ID = 0xC365
USAGE_PAGE = 0xFF1B
USAGE = 0x0091
EXPECTED_PRODUCT = "SXZ66KEYHEARGB"


class ReadRequest(Enum):
    IDENTIFICATION = "identification"
    CAPABILITIES = "capabilities"
    DEFAULT_LAYER = "default_layer"
    FN_LAYER = "fn_layer"
    FN_STATE = "fn_state"


# Trames complètes et immuables. Aucun constructeur générique d'opcode.
# Aucune extension de cette liste depuis un fichier, le CLI ou les capacités.
_OUTPUTS = MappingProxyType({
    ReadRequest.IDENTIFICATION: bytes([1, 0x0D]) + bytes(62),
    ReadRequest.CAPABILITIES: bytes([1, 0x01]) + bytes(62),
    ReadRequest.DEFAULT_LAYER: bytes([1, 0x18, 0x80]) + bytes(61),
    ReadRequest.FN_LAYER: bytes([1, 0x18, 0x82]) + bytes(61),
    ReadRequest.FN_STATE: bytes([1, 0x0E]) + bytes(62),
})


class RequestBlocked(ValueError):
    """Trame absente de la liste blanche, donc interdite d'envoi."""


def encode_request(request: ReadRequest) -> bytes:
    """Retourne les 64 octets hidapi, identifiant de rapport compris."""
    if type(request) is not ReadRequest:
        raise RequestBlocked("Seule une requête ReadRequest explicite est acceptée.")
    return _OUTPUTS[request]


def validate_output(data: bytes) -> ReadRequest:
    """Compare TOUS les octets, y compris les octets réservés et le report ID.

    Tout reset, flash, bootloader, écriture, commande inconnue ou lecture
    optionnelle non implémentée échoue ici, avant l'appel système hidapi.
    """
    if type(data) is not bytes:
        raise RequestBlocked("La trame de sortie doit être une valeur bytes immuable.")
    for request, allowed in _OUTPUTS.items():
        if data == allowed:
            return request
    raise RequestBlocked("Trame bloquée : elle ne correspond à aucune lecture autorisée.")
