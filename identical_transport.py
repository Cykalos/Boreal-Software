"""Exception étroite de phase 3 ; ReadOnlyTransport reste inchangé."""

import hashlib
import time

from identical_reference import VerifiedReference
from protocol import LayerPages, ProtocolError, ReadRequest, decode_identification, decode_input, decode_table
from protocol.identical import (DEFAULT_TABLE_SHA256, REFERENCE_DOCUMENT_SHA256,
                                REFERENCE_FIRMWARE, IdenticalDefaultPlan,
                                validate_identical_output, validate_identical_plan)
from protocol.requests import EXPECTED_PRODUCT, RequestBlocked
from protocol.write_ack import validate_write_ack
from transport import ReadOnlyTransport, TransportError


class IdenticalDefaultTransport(ReadOnlyTransport):
    """N'autorise que 0D, 18/80 et un unique lot de dix pages défaut épinglées.

    Aucune lecture Fn, aucune calibration/capacité, aucun reset/flash. Une fois
    le lot commencé, même un échec interdit de le retenter sur cette instance.
    """

    def __init__(self, device, journal, reference: VerifiedReference, *,
                 checkpoint=lambda: None, sleeper=time.sleep, **kwargs):
        super().__init__(device, journal, **kwargs)
        self.reference = reference
        self._checkpoint = checkpoint
        self._sleep = sleeper
        self._write_started = False

    def _record(self, *args, **kwargs):
        event = super()._record(*args, **kwargs)
        # Le rapport sortant est persisté AVANT son envoi au clavier.
        self._checkpoint()
        return event

    def exchange(self, request):
        if request not in (ReadRequest.IDENTIFICATION, ReadRequest.DEFAULT_LAYER):
            raise RequestBlocked("Cet essai n'autorise que les lectures 0D et 18/80.")
        return super().exchange(request)

    def verify_current(self) -> dict:
        if (self.reference.document_sha256 != REFERENCE_DOCUMENT_SHA256
                or self.reference.product != EXPECTED_PRODUCT
                or self.reference.firmware_raw != REFERENCE_FIRMWARE):
            raise RequestBlocked("Référence incompatible avec l'essai autorisé.")
        identity = decode_identification(decode_input(self.exchange(ReadRequest.IDENTIFICATION)[0]))
        if (identity["product"] != self.reference.product
                or identity["firmware_raw"] != self.reference.firmware_raw):
            raise ProtocolError("Produit ou firmware courant différent de la sauvegarde.")
        decoded = self.read_default()
        return {"identification": identity, "layer": decoded}

    def read_default(self) -> dict:
        pages = LayerPages(0x80)
        for report in self.exchange(ReadRequest.DEFAULT_LAYER):
            pages.add(decode_input(report))
        table = pages.assemble()
        if (table != self.reference.table
                or hashlib.sha256(table).hexdigest() != DEFAULT_TABLE_SHA256):
            raise ProtocolError("Couche défaut courante différente de la sauvegarde : arrêt.")
        return decode_table(table)

    def _assert_write_silence(self, batch: str) -> None:
        """Un ACK résiduel ne peut pas être attribué à la page suivante."""
        deadline = self._clock() + self.timeout
        self._count = 0
        while True:
            report = self._read(deadline, "before_write_page")
            if report is None:
                return
            payload = decode_input(report)
            if payload[0] == 1:
                self.journal[-1]["disposition"] = "unsolicited_state"
            else:
                disposition = "potential_write_failure" if payload[0] == 0x18 and any(payload[1:5]) else "unattributed_write_response"
                self.journal[-1].update(disposition=disposition, batch=batch)
                self._checkpoint()
                raise ProtocolError("Réponse résiduelle avant écriture : corrélation impossible, arrêt.")

    def _await_write_ack(self, page: int, batch: str) -> None:
        """Un seul envoi en vol ; ACK nul obligatoire puis silence avant la suite."""
        deadline = self._clock() + self.timeout
        self._count = 0
        received_ack = False
        while True:
            report = self._read(deadline, "write_ack")
            if report is None:
                if received_ack:
                    return
                continue
            payload = decode_input(report)
            if payload[0] == 1:
                self.journal[-1]["disposition"] = "unsolicited_state"
                continue
            entry = self.journal[-1]
            entry.update(batch=batch, ack_for_page=page)
            try:
                validate_write_ack(report)
                if received_ack:
                    raise ProtocolError("ACK dupliqué : corrélation avec une page suivante interdite.")
            except ProtocolError:
                entry["disposition"] = "potential_write_failure"
                self._checkpoint()
                raise
            received_ack = True
            entry["disposition"] = "probable_write_ack"
            self._checkpoint()

    def write_identical_default(self, plan: IdenticalDefaultPlan, confirmation: str) -> dict:
        if type(confirmation) is not str or confirmation != "OUI":
            raise RequestBlocked("Confirmation exacte OUI requise ; aucun envoi d'écriture.")
        if self._write_started:
            raise RequestBlocked("Un seul lot est autorisé ; aucun nouvel essai automatique.")
        validate_identical_plan(plan)
        if plan.reference_table != self.reference.table:
            raise RequestBlocked("Plan différent de la référence chargée.")
        # Relecture après la saisie : un changement pendant l'attente annule le lot.
        checked = self.verify_current()
        self._checkpoint()
        self._write_started = True
        for page, frame in enumerate(plan.frames):
            self._assert_write_silence("identical")
            validate_identical_output(frame, page, plan)
            self._transaction += 1
            event = self._record("OUT", frame, "identical_default_write", page=page,
                                 request="identical_default_page", delivery="attempted")
            sent = self._device.write(frame)
            event["bytes_sent"] = sent
            event["delivery"] = "sent" if sent == 64 else "short_or_failed"
            self._checkpoint()
            if sent != 64:
                raise TransportError(f"Page {page} : envoi incomplet ({sent}/64), sans reprise.")
            self._await_write_ack(page, "identical")
        self._sleep(0.5)
        self._assert_write_silence("identical")
        self._checkpoint()
        return checked
