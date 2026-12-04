"""Acquittement probable H : ID 01, opcode 18 et 62 octets nuls."""

from .codec import ProtocolError, decode_input

WRITE_ACK = bytes([1, 0x18]) + bytes(62)


def validate_write_ack(wire: bytes) -> None:
    payload = decode_input(wire)
    if payload[0] != 0x18:
        raise ProtocolError("Opcode inattendu pendant l'attente de l'ACK d'écriture.")
    if any(payload[1:5]):
        raise ProtocolError("Échec potentiel : réponse 18 avec p[1..4] non nuls.")
    if wire != WRITE_ACK:
        raise ProtocolError("Échec potentiel : réponse 18 différente de l'ACK nul observé.")
