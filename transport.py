"""Transport HID limité à cinq requêtes de lecture exactes. Aucun import réseau."""

import hashlib
import math
import time
from dataclasses import dataclass

from protocol import (LayerPages, ProtocolError, ReadRequest, decode_input,
                      decode_identification_auxiliary, encode_request, validate_output)
from protocol.requests import PRODUCT_ID, USAGE, USAGE_PAGE, VENDOR_ID


class TransportError(RuntimeError):
    """Échec d'échange : arrêt immédiat, jamais de reset ni de nouvel essai."""


@dataclass(frozen=True)
class DeviceChoice:
    path: bytes
    metadata: dict


def discover(hid_module) -> tuple[list[DeviceChoice], list[dict]]:
    """Énumère sans ouvrir d'appareil ; aucun repli vers une interface clavier."""
    choices, observed = [], []
    devices = sorted(hid_module.enumerate(VENDOR_ID, PRODUCT_ID),
                     key=lambda info: repr(info.get("path")))
    for info in devices:
        path = info.get("path")
        metadata = {key: info.get(key) for key in (
            "vendor_id", "product_id", "usage_page", "usage", "interface_number",
            "manufacturer_string", "product_string", "release_number", "bus_type")}
        # Ni numéro de série ni chemin Windows personnel dans les fichiers partagés.
        if isinstance(path, bytes):
            metadata["path_sha256"] = hashlib.sha256(path).hexdigest()
        observed.append(metadata)
        if (info.get("vendor_id") == VENDOR_ID and info.get("product_id") == PRODUCT_ID
                and info.get("usage_page") == USAGE_PAGE and info.get("usage") == USAGE
                and info.get("bus_type") in (None, 1)
                and isinstance(path, bytes) and path):
            choices.append(DeviceChoice(path, metadata))
    return choices, observed


def choose_device(choices: list[DeviceChoice], index: int | None = None) -> DeviceChoice:
    if not choices:
        raise TransportError("Aucune interface 2E3C:C365 / FF1B:0091. Aucun autre périphérique ouvert.")
    if index is None:
        if len(choices) != 1:
            raise TransportError("Plusieurs claviers compatibles. Utilisez --list puis --device N.")
        return choices[0]
    if type(index) is not int or not 0 <= index < len(choices):
        raise TransportError("Indice --device invalide pour les interfaces détectées.")
    return choices[index]


class ReadOnlyTransport:
    """Un unique point d'envoi, contrôlé au plus près de hidapi.write().

    write() est ici l'envoi USB OUT d'une QUESTION de lecture. Il ne peut
    transporter aucune commande de modification de la configuration.
    """

    def __init__(self, device, journal: list[dict], timeout: float = 3.0,
                 quiet_ms: int = 100, clock=time.monotonic, drain_ms: int | None = None):
        if not math.isfinite(timeout) or not 0.2 <= timeout <= 15:
            raise ValueError("Le délai doit être compris entre 0,2 et 15 secondes.")
        if not 1 <= quiet_ms <= 200:
            raise ValueError("Fenêtre de silence invalide.")
        if drain_ms is not None and not 1 <= drain_ms <= quiet_ms:
            raise ValueError("Fenêtre de vidage invalide.")
        # Vidage avant requête : un rapport résiduel tardif reste détecté
        # (arrêt) par l'échange suivant ; seul le délai d'attente change.
        self.drain_ms = quiet_ms if drain_ms is None else drain_ms
        self._device = device
        self.journal = journal
        self.timeout = timeout
        self.quiet_ms = quiet_ms
        self._clock = clock
        self._started = clock()
        self._transaction = 0
        self._count = 0

    def _record(self, direction: str, wire: bytes, phase: str, **extra) -> dict:
        entry = {"transaction": self._transaction, "direction": direction,
                 "phase": phase, "elapsed_ms": round((self._clock() - self._started) * 1000, 3),
                 "size": len(wire), "wire_hex": wire.hex(),
                 "sha256": hashlib.sha256(wire).hexdigest(), **extra}
        self.journal.append(entry)
        return entry

    def _read(self, deadline: float, phase: str) -> bytes | None:
        remaining = deadline - self._clock()
        if remaining <= 0:
            raise TransportError("Délai d'échange dépassé ; aucun nouvel essai automatique.")
        window = self.drain_ms if phase.startswith("before") else self.quiet_ms
        raw = self._device.read(4096, max(1, min(window, math.ceil(remaining * 1000))))
        if not raw:
            return None
        wire = bytes(raw)
        self._record("IN", wire, phase)
        self._count += 1
        if self._count > 256:
            raise TransportError("Trop de rapports dans un échange ; lecture arrêtée.")
        # Validation APRÈS journalisation : même une réponse inconnue est conservée.
        decode_input(wire)
        return wire

    def exchange(self, request: ReadRequest) -> list[bytes]:
        wire = encode_request(request)
        expected = validate_output(wire)
        self._transaction += 1
        self._count = 0
        deadline = self._clock() + self.timeout

        # Un tampon non vide peut appartenir à une ancienne transaction.
        # Seul l'état 01 spontané est toléré ; pas de vidage silencieux des pages.
        while True:
            stale = self._read(deadline, "before_request")
            if stale is None:
                break
            if decode_input(stale)[0] != 0x01:
                raise TransportError("Rapport résiduel non corrélable avant la requête. Arrêt.")

        # Double contrôle : une trame complète exacte, et le type demandé.
        if validate_output(wire) is not expected:
            raise TransportError("Requête altérée avant envoi.")
        outgoing = self._record("OUT", wire, "request", request=request.value, delivery="attempted")
        sent = self._device.write(wire)
        outgoing["bytes_sent"] = sent
        if sent != len(wire):
            outgoing["delivery"] = "short_or_failed"
            raise TransportError(f"Envoi incomplet de la requête : {sent}/64 octets.")
        outgoing["delivery"] = "sent"

        selector = {ReadRequest.DEFAULT_LAYER: 0x80, ReadRequest.FN_LAYER: 0x82}.get(request)
        pages = LayerPages(selector) if selector is not None else None
        opcode = {ReadRequest.IDENTIFICATION: 0x0D, ReadRequest.CAPABILITIES: 1,
                  ReadRequest.FN_STATE: 0x0E}.get(request, 0x18)
        result: list[bytes] = []
        completed = False
        auxiliary: bytes | None = None
        while True:
            received = self._read(deadline, "after_complete" if completed else "response")
            if received is None:
                if completed:
                    return result
                continue
            payload = decode_input(received)
            if payload[0] == 1 and opcode != 1:
                self.journal[-1]["disposition"] = "unsolicited_state"
                continue
            if payload[0] != opcode:
                raise ProtocolError(f"Réponse inattendue {payload[0]:02X} pour {request.value}.")
            if request is ReadRequest.IDENTIFICATION and payload[3] == 1:
                # Ce complément 0D ne remplace pas l'identité p[3]=00 et
                # ne termine jamais à lui seul l'échange. En-tête strict H.
                decode_identification_auxiliary(payload)
                if auxiliary is not None and auxiliary != received:
                    raise ProtocolError("Compléments d'identification contradictoires.")
                auxiliary = received
                self.journal[-1]["disposition"] = "identification_auxiliary_page_1"
                continue
            if pages is not None:
                pages.add(payload)
                completed = pages.complete
            elif completed:
                if received != result[0]:
                    raise ProtocolError("Réponses simples contradictoires dans un même échange.")
            else:
                completed = True
            result.append(received)

