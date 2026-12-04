"""Contrôle après réouverture et restauration des deux seuls états connus."""

from protocol import LayerPages, ProtocolError, ReadRequest, decode_input, decode_identification, decode_table
from protocol.requests import RequestBlocked
from protocol.single_key import different_entries, validate_single_key_plan
from single_key_transport import SingleKeyTransport


class PersistenceTransport(SingleKeyTransport):
    def __init__(self, *args, connection_epoch=0, run_started=None, allow_apply=False, **kwargs):
        self.connection_epoch = connection_epoch
        self._allow_apply = allow_apply
        super().__init__(*args, **kwargs)
        # Le journal couvre plusieurs handles : transactions et temps restent continus.
        self._transaction = max((r["transaction"] for r in self.journal), default=0)
        if run_started is not None:
            self._started = run_started
        self.known_table = None

    def apply_single_key(self, plan, confirmation):
        if not self._allow_apply:
            raise RequestBlocked("Ce canal autorise uniquement l'inspection et la restauration.")
        return super().apply_single_key(plan, confirmation)

    def _record(self, *args, **kwargs):
        kwargs["connection_epoch"] = self.connection_epoch
        return super()._record(*args, **kwargs)

    def _verify_identity(self) -> dict:
        identity = decode_identification(decode_input(self.exchange(ReadRequest.IDENTIFICATION)[0]))
        if (identity["product"] != self.reference.product
                or identity["firmware_raw"] != self.reference.firmware_raw):
            raise ProtocolError("Produit ou firmware différent après réouverture : arrêt.")
        return identity

    def _read_known_pair(self, plan, label: str) -> str:
        previous = None
        classification = None
        for repeat in (1, 2):
            pages = LayerPages(0x80)
            for report in self.exchange(ReadRequest.DEFAULT_LAYER):
                pages.add(decode_input(report))
            table = pages.assemble()
            current = "modified" if table == plan.modified else "original" if table == plan.original else "unknown"
            self.verification_reads.append({"batch": label, "repeat": repeat, "decoded": decode_table(table),
                                            "classification": current,
                                            "different_from_original": different_entries(plan.original, table)})
            self._checkpoint()
            if current == "unknown" or (previous is not None and table != previous):
                raise ProtocolError("Table inconnue ou deux lectures différentes : restauration aveugle interdite.")
            previous, classification = table, current
        return classification

    def inspect_known_state(self, plan, label="after_reconnect") -> dict:
        if self.state != "ready":
            raise RequestBlocked("Inspection autorisée uniquement sur un nouveau handle prêt.")
        validate_single_key_plan(plan)
        if plan.original != self.reference.table:
            raise RequestBlocked("Référence incohérente.")
        self.restore_required = True
        try:
            identity = self._verify_identity()
            self.known_table = self._read_known_pair(plan, label)
        except (Exception, KeyboardInterrupt):
            self.state = "failed"
            self._checkpoint()
            raise
        self.state = "known_state_verified"
        self.restore_required = self.known_table != "original"
        self._checkpoint()
        return {"identification": identity, "table_state": self.known_table}

    def restore_known_state(self, plan, confirmation: str) -> str:
        if self.state != "known_state_verified" or type(confirmation) is not str or confirmation != "OUI":
            raise RequestBlocked("État connu et confirmation OUI requis pour restaurer.")
        validate_single_key_plan(plan)
        if self.known_table == "modified":
            # Le parent vérifie à nouveau identité et table modifiée avant le lot.
            self.state = "awaiting_physical_check"
            super().restore_original(plan)
            return "restored_with_10_pages"
        try:
            self._verify_identity()
            if self._read_known_pair(plan, "verify_already_original") != "original":
                raise ProtocolError("État changé depuis l'aperçu : aucune nouvelle écriture autorisée.")
        except (Exception, KeyboardInterrupt):
            self.state = "failed"
            self.restore_required = True
            self._checkpoint()
            raise
        self.state = "restored"
        self.restore_required = False
        self._checkpoint()
        return "already_original_no_write"

    def restore_original(self, *args, **kwargs):
        raise RequestBlocked("Utilisez la restauration d'un état connu après réouverture.")
