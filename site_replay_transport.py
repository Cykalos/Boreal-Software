"""Exception isolée : capture épinglée, variante PgDn fixe, ACK comptés par famille."""

from collections import Counter
import time

from protocol import LayerPages, ProtocolError, ReadRequest, decode_identification, decode_input, decode_table, encode_request
from protocol.requests import RequestBlocked
from protocol.site_capture import assemble_advanced, assemble_macros, sha, validate_site_frame, validate_site_plan
from transport import ReadOnlyTransport, TransportError


class SiteReplayTransport(ReadOnlyTransport):
    def __init__(self, device, journal, reference, plan, *, checkpoint=lambda: None,
                 sleeper=time.sleep, connection_epoch=0, run_started=None, allow_apply=False, **kwargs):
        validate_site_plan(plan)
        if reference.table != plan.raw_original:
            raise RequestBlocked("Référence incompatible avec les surcharges brutes précisément requises.")
        super().__init__(device, journal, **kwargs)
        self._plan, self.reference = plan, reference
        self._reads = {r.label: r for r in plan.reads}
        self._checkpoint, self._sleep = checkpoint, sleeper
        self.connection_epoch, self.allow_apply = connection_epoch, allow_apply
        self._transaction = max((r["transaction"] for r in journal), default=0)
        if run_started is not None:
            self._started = run_started
        self.state, self.restore_required, self._burst = "ready", False, False
        self.verification_reads = []
        self.batch_results = []

    def _record(self, *args, **kwargs):
        event = super()._record(*args, connection_epoch=self.connection_epoch, **kwargs)
        # Hors rafale, persister avant une requête. Le plan COMPLET est persisté avant la rafale.
        if not self._burst and event["direction"] == "OUT":
            self._checkpoint()
        return event

    def exchange(self, request):
        labels = {ReadRequest.IDENTIFICATION: "identity", ReadRequest.CAPABILITIES: "capabilities",
                  ReadRequest.DEFAULT_LAYER: "default", ReadRequest.FN_LAYER: "fn"}
        if type(request) is not ReadRequest or request not in labels or self._burst:
            raise RequestBlocked("Requête absente de la capture autorisée ou envoi concurrent.")
        if encode_request(request) != self._reads[labels[request]].frame:
            raise RequestBlocked("Requête différente de la capture.")
        result = super().exchange(request)
        self._checkpoint()
        return result

    def read_empty(self, label):
        if self._burst or label not in {"advanced", *(f"macro_{i}" for i in range(10))}:
            raise RequestBlocked("Seules les lectures vides précises de la capture sont autorisées.")
        entry = self._reads[label]
        deadline = self._clock()+self.timeout
        self._count = 0
        while True:
            stale = self._read(deadline, "before_captured_read")
            if stale is None:
                break
            if stale[1] != 1:
                raise ProtocolError("Réponse résiduelle avant lecture : arrêt.")
        self._transaction += 1
        event = self._record("OUT", entry.frame, "captured_read", label=label, delivery="attempted")
        sent = self._device.write(entry.frame)
        event.update(bytes_sent=sent, delivery="sent" if sent == 64 else "short_or_failed")
        if sent != 64:
            raise TransportError("Lecture capturée : envoi incomplet, aucun réessai.")
        wanted, found = set(entry.responses), set()
        while True:
            wire = self._read(deadline, "captured_read_response")
            if wire is None:
                if found == wanted:
                    break
                continue
            if wire[1] == 1:
                self.journal[-1]["disposition"] = "unsolicited_state"
                continue
            if wire not in wanted:
                raise ProtocolError(f"{label} : données non vides ou format différent de la sauvegarde capturée.")
            found.add(wire)
        result = sorted(found, key=lambda w: int.from_bytes(w[3:5], "big"))
        self._checkpoint()
        return result

    def verify_state(self, label, required=None):
        """Sauvegarde courante : identité, capacités, défaut/Fn doubles, macros et avancé vides."""
        identity = decode_identification(decode_input(self.exchange(ReadRequest.IDENTIFICATION)[0]))
        if (identity["product"], identity["firmware_raw"]) != (self.reference.product, self.reference.firmware_raw):
            raise ProtocolError("Produit/firmware différent : arrêt.")
        caps = self.exchange(ReadRequest.CAPABILITIES)
        if not caps or any(w != self._reads["capabilities"].responses[0] for w in caps):
            raise ProtocolError("Capacités différentes de la capture : lectures optionnelles interdites.")
        tables = {}
        for section, request, selector in (("default", ReadRequest.DEFAULT_LAYER, 0x80), ("fn", ReadRequest.FN_LAYER, 0x82)):
            previous = None
            for repeat in (1, 2):
                pages = LayerPages(selector)
                for wire in self.exchange(request):
                    pages.add(wire[1:])
                table = pages.assemble()
                decoded = decode_table(table)
                self.verification_reads.append({"phase": label, "section": section, "repeat": repeat, "decoded": decoded})
                self._checkpoint()
                if previous is not None and table != previous:
                    raise ProtocolError("Deux lectures de couche différentes : arrêt.")
                if section == "fn" and any(table):
                    raise ProtocolError("Fn courante non vide : son rejeu nul est refusé.")
                previous = table
            tables[section] = table
        classification = ("original" if tables["default"] == self._plan.raw_original else
                          "modified" if tables["default"] == self._plan.raw_expected else "unknown")
        if classification == "unknown" or (required and classification != required):
            raise ProtocolError("Table brute inconnue ou différente de la référence précisément requise ; aucune écriture.")
        macros = []
        for i in range(10):
            raw = assemble_macros(self.read_empty(f"macro_{i}"), i)
            if any(raw):
                raise ProtocolError("Macro non vide : refus de l'effacer.")
            macros.append({"slot": i, "size": len(raw), "hex": raw.hex(), "sha256": sha(raw)})
        advanced = assemble_advanced(self.read_empty("advanced"))
        if any(advanced):
            raise ProtocolError("Avancé non vide : refus de l'effacer.")
        snapshot = {"label": label, "identity": identity, "capabilities_wire_hex": caps[0].hex(),
                    "table_state": classification, "default_readback_sha256": sha(tables["default"]),
                    "fn_sha256": sha(tables["fn"]), "macros": macros,
                    "advanced": {"size": len(advanced), "hex": advanced.hex(), "sha256": sha(advanced)}}
        self._checkpoint()
        return snapshot

    def _send_batch(self, variant):
        validate_site_plan(self._plan)
        expected_state = "applying" if variant == "apply" else "restoring"
        if variant not in ("apply", "restore") or self.state != expected_state:
            raise RequestBlocked("Lot de rejeu interdit dans cet état.")
        frames = self._plan.modified if variant == "apply" else self._plan.original
        # Ne jamais attribuer à ce lot un ACK qui était déjà en attente.
        self._count = 0
        deadline = self._clock()+self.timeout
        while True:
            wire = self._read(deadline, "before_site_batch")
            if wire is None:
                break
            if wire[1] != 1:
                raise ProtocolError("ACK/réponse résiduelle avant rafale : arrêt.")
        self.restore_required = True
        result = {"variant": variant, "planned": 111, "attempted": 0, "sent": 0,
                  "acks": {}, "timing": [], "status": "in_progress",
                  "durability_note": "Le plan complet et l'intention sont persistés avant le lot ; événements de rafale persistés en fin/erreur."}
        self.batch_results.append(result)
        self._checkpoint()  # Plan/intention durable AVANT la première tentative.
        self._burst = True
        counts, sent_counts = Counter(), Counter()
        started = self._clock()
        read_count = 0

        def consume(wire):
            nonlocal read_count
            read_count += 1
            if read_count > 512:
                raise TransportError("Flux entrant trop important pendant le lot.")
            op = wire[1]
            if op == 1:
                self.journal[-1]["disposition"] = "heartbeat_or_unsolicited_state"
                return
            if op not in (0x19, 0x18, 0x22) or wire != bytes([1, op])+bytes(62):
                self.journal[-1]["disposition"] = "potential_write_failure"
                raise ProtocolError("ACK non nul/inattendu pendant le rejeu : arrêt sans reprise.")
            counts[op] += 1
            self.journal[-1].update(disposition="probable_site_ack", batch=variant,
                                    family=f"{op:02X}", ordinal=counts[op], correlation="aggregate_only_no_page_id")
            result["acks"] = {f"{k:02X}": v for k,v in counts.items()}
            if counts[op] > sent_counts[op]:
                raise ProtocolError("Plus d'ACK que de trames envoyées : corrélation du lot impossible.")

        def poll():
            # hidapi Python 0.15.0 utilise hid_read pour timeout=0 : activer
            # explicitement le mode non bloquant AVANT tout appel à poll().
            for _ in range(32):
                raw = self._device.read(4096, 0)
                if not raw:
                    return
                wire = bytes(raw)
                self._record("IN", wire, "site_batch_input", batch=variant)
                decode_input(wire)
                consume(wire)

        try:
            mode_result = self._device.set_nonblocking(1)
            result["local_hidapi_nonblocking_result"] = mode_result
            if mode_result != 0:
                raise TransportError("Lecture locale non bloquante indisponible ; aucun envoi du lot.")
            # Réglage local au handle, sans rapport USB. Les relectures bornées
            # ultérieures utilisent hid_read_timeout via timeout > 0.
            started = self._clock()
            for index, frame in enumerate(frames):
                due = started+self._plan.offsets_ms[index]/1000
                while self._clock() < due:
                    poll()
                    remaining = due-self._clock()
                    if remaining > 0:
                        self._sleep(min(remaining, 0.001))
                validate_site_frame(frame, index, variant, self._plan)
                self._transaction += 1
                result["attempted"] += 1
                event = self._record("OUT", frame, "site_replay_write", batch=variant, index=index,
                                     source_seq=self._plan.source_seqs[index], delivery="attempted")
                actual_ms = (self._clock()-started)*1000
                result["timing"].append({"index": index, "target_ms": self._plan.offsets_ms[index],
                                          "actual_ms": round(actual_ms, 3),
                                          "late_ms": round(actual_ms-self._plan.offsets_ms[index], 3)})
                sent_counts[frame[1]] += 1
                sent = self._device.write(frame)
                event.update(bytes_sent=sent, delivery="sent" if sent == 64 else "short_or_failed")
                if sent != 64:
                    raise TransportError("Envoi incomplet pendant la rafale ; aucun réessai.")
                result["sent"] += 1
                poll()
            result["out_duration_ms"] = round((self._clock()-started)*1000, 3)
            result["last_out_offset_ms"] = result["timing"][-1]["actual_ms"]
            result["max_lateness_ms"] = max(row["late_ms"] for row in result["timing"])
            deadline = self._clock()+self.timeout
            wanted = Counter({0x19: 50, 0x18: 20, 0x22: 40})
            self._count = 0
            while True:
                wire = self._read(deadline, "site_batch_tail")
                if wire is None:
                    if counts == wanted:
                        break
                    continue
                self.journal[-1]["batch"] = variant
                consume(wire)
            result["status"] = "111_sent_110_acks"
        except (Exception, KeyboardInterrupt):
            result["status"] = "failed_no_retry"
            self.state = "failed"
            raise
        finally:
            self._burst = False
            self._checkpoint()

    def apply(self, confirmation):
        if not self.allow_apply or self.state != "ready" or confirmation != "OUI":
            raise RequestBlocked("Application unique et confirmation exacte OUI requises.")
        checked = self.verify_state("after_confirmation", "original")
        self.state = "applying"
        self._send_batch("apply")
        self.state = "awaiting_usb_cycle"
        self._checkpoint()
        return checked

    def restore(self, confirmation):
        if self.state != "ready" or confirmation != "OUI":
            raise RequestBlocked("Restauration uniquement sur nouveau canal vérifié, après OUI.")
        self.verify_state("before_restore")
        self.state = "restoring"
        try:
            self._send_batch("restore")
            result = self.verify_state("after_restore", "original")
        except (Exception, KeyboardInterrupt):
            self.state = "failed"
            self._checkpoint()
            raise
        self.state, self.restore_required = "restored", False
        self._checkpoint()
        return result
