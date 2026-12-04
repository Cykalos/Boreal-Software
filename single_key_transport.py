"""Deux lots fixes autorisés, dans l'ordre : PgDn standard puis référence."""

import hashlib

from identical_transport import IdenticalDefaultTransport
from protocol import LayerPages, ProtocolError, ReadRequest, decode_table
from protocol import decode_input, decode_identification
from protocol.requests import RequestBlocked
from protocol.single_key import (KEY_INDEX, MODIFIED_TABLE_SHA256, SingleKeyPlan,
                                 different_entries, validate_single_key_output,
                                 validate_single_key_plan)
from protocol.identical import DEFAULT_TABLE_SHA256
from transport import TransportError


class SingleKeyTransport(IdenticalDefaultTransport):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.state = "ready"
        self.restore_required = False
        self.verification_reads = []

    def _double_read(self, expected: bytes, batch: str, plan: SingleKeyPlan) -> list[dict]:
        readings = []
        for repeat in (1, 2):
            pages = LayerPages(0x80)
            for report in self.exchange(ReadRequest.DEFAULT_LAYER):
                pages.add(decode_input(report))
            actual = pages.assemble()
            decoded = decode_table(actual)
            # Conserver le résultat même si son contenu est incorrect.
            event = {"batch": batch, "repeat": repeat, "decoded": decoded,
                     "different_from_original": different_entries(plan.original, actual),
                     "matches_expected": actual == expected}
            self.verification_reads.append(event)
            self._checkpoint()
            wanted_diff = [KEY_INDEX] if batch == "apply" else []
            wanted_sha = MODIFIED_TABLE_SHA256 if batch == "apply" else DEFAULT_TABLE_SHA256
            if (actual != expected or event["different_from_original"] != wanted_diff
                    or hashlib.sha256(actual).hexdigest() != wanted_sha):
                raise ProtocolError(f"Relecture {batch} {repeat}/2 incorrecte : arrêt de l'essai.")
            readings.append(event)
        return readings

    def _send_single_batch(self, plan: SingleKeyPlan, batch: str) -> None:
        if (batch == "apply" and self.state != "applying") or (batch == "restore" and self.state != "restoring"):
            raise RequestBlocked("Envoi interdit dans l'état courant de l'essai.")
        frames = plan.apply_frames if batch == "apply" else plan.restore_frames
        for page, frame in enumerate(frames):
            self._assert_write_silence(batch)
            validate_single_key_output(frame, page, batch, plan)
            self._transaction += 1
            # Dès la première tentative, un état modifié ou partiel est possible.
            self.restore_required = True
            event = self._record("OUT", frame, "single_key_write", batch=batch, page=page,
                                 request=f"single_key_{batch}_page", delivery="attempted")
            sent = self._device.write(frame)
            event["bytes_sent"] = sent
            event["delivery"] = "sent" if sent == 64 else "short_or_failed"
            self._checkpoint()
            if sent != 64:
                raise TransportError(f"Lot {batch}, page {page} : envoi incomplet {sent}/64 ; aucune reprise.")
            self._await_write_ack(page, batch)
        self._sleep(0.5)
        self._assert_write_silence(batch)

    def apply_single_key(self, plan: SingleKeyPlan, confirmation: str) -> dict:
        if self.state != "ready" or type(confirmation) is not str or confirmation != "OUI":
            raise RequestBlocked("Application unique requise, après confirmation exacte OUI.")
        validate_single_key_plan(plan)
        if plan.original != self.reference.table:
            raise RequestBlocked("Référence différente du plan PgDn.")
        checked = self.verify_current()  # Identité et couche origine après OUI.
        self.verification_reads.clear()
        self.state = "applying"
        self._checkpoint()
        try:
            self._send_single_batch(plan, "apply")
            self._double_read(plan.modified, "apply", plan)
        except (Exception, KeyboardInterrupt):
            self.state = "failed"
            self._checkpoint()
            raise
        self.state = "awaiting_physical_check"
        self._checkpoint()
        return checked

    def restore_original(self, plan: SingleKeyPlan) -> None:
        if self.state != "awaiting_physical_check":
            raise RequestBlocked("Restauration autorisée seulement après application contrôlée et vérifiée.")
        validate_single_key_plan(plan)
        # Pas de nouvelle autorisation : OUI couvre explicitement les deux lots.
        self.state = "restoring"
        self._checkpoint()
        try:
            identity = decode_identification(decode_input(self.exchange(ReadRequest.IDENTIFICATION)[0]))
            if (identity["product"] != self.reference.product
                    or identity["firmware_raw"] != self.reference.firmware_raw):
                raise ProtocolError("Identité différente avant restauration.")
            pages = LayerPages(0x80)
            for report in self.exchange(ReadRequest.DEFAULT_LAYER):
                pages.add(decode_input(report))
            if pages.assemble() != plan.modified:
                raise ProtocolError("Table modifiée par une autre action avant restauration ; arrêt.")
            self._send_single_batch(plan, "restore")
            self._double_read(plan.original, "restore", plan)
        except (Exception, KeyboardInterrupt):
            self.state = "failed"
            self._checkpoint()
            raise
        self.state = "restored"
        self.restore_required = False
        self._checkpoint()

    def write_identical_default(self, *args, **kwargs):
        raise RequestBlocked("L'essai PgDn ne permet pas de lot identique séparé.")
