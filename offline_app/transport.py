"""Transport graphique : lectures validées, puis un seul plan approuvé de 110 OUT."""
from collections import Counter
import time
from protocol import LayerPages, ReadRequest, decode_input, decode_identification, decode_capabilities
from protocol.codec import decode_identification_auxiliary, ProtocolError
from protocol.requests import RequestBlocked
from protocol.remap import Snapshot, PRODUCT, FIRMWARE, readonly_request, encode_sequence, validate_frame
from protocol.site_capture import assemble_macros, assemble_advanced
from transport import ReadOnlyTransport, TransportError

class RemapTransport(ReadOnlyTransport):
    def __init__(self, device, journal, *, checkpoint=lambda: None, progress=lambda x: None,
                 clock=time.monotonic, sleeper=time.sleep, offsets=None, validated_firmwares=(FIRMWARE,), compatibility_probe=False, **kwargs):
        # Fenêtres mesurées sur V3.17.03 (journaux du 14/11 au 04/12) :
        # écart max entre pages 33,5 ms, complément 0D à 2 ms.
        kwargs.setdefault("quiet_ms", 50); kwargs.setdefault("drain_ms", 5)
        super().__init__(device, journal, clock=clock, **kwargs)
        self.checkpoint, self.progress, self.sleep = checkpoint, progress, sleeper
        self.offsets = tuple(offsets or (i*0.002 for i in range(110)))
        if len(self.offsets) != 110 or self.offsets[0] != 0 or any(a>b for a,b in zip(self.offsets,self.offsets[1:])):
            raise ValueError("Calendrier d'envoi invalide.")
        self.write_started = False
        self.capabilities_confirmed = False
        self.snapshot_verified = False
        self.validated_firmwares=frozenset(validated_firmwares)
        self.compatibility_probe=compatibility_probe
        self.verified_state=None
        self.observed_firmware=None

    def side_read(self, opcode, selector):
        if not self.capabilities_confirmed:
            raise RequestBlocked("Lecture optionnelle avant confirmation des capacités interdite.")
        frame = readonly_request(opcode, selector)
        if opcode not in (0x19, 0x22):
            raise RequestBlocked("Lecture latérale non autorisée.")
        self._count = 0
        deadline = self._clock() + self.timeout
        while True:
            stale = self._read(deadline, "before_side_read")
            if stale is None: break
            if stale[1] != 1: raise ProtocolError("Réponse résiduelle avant lecture.")
        self._transaction += 1
        event = self._record("OUT", frame, "side_read", delivery="attempted")
        self.checkpoint()
        sent = self._device.write(frame)
        event.update(bytes_sent=sent, delivery="sent" if sent == 64 else "short")
        if sent != 64: raise TransportError("Lecture incomplète.")
        pages = {}
        count = 5 if opcode == 0x19 else 40
        while True:
            wire = self._read(deadline, "side_response")
            if wire is None:
                if len(pages) == count: break
                continue
            if wire[1] == 1: continue
            if wire[1:3] != bytes([opcode, selector]): raise ProtocolError("Réponse latérale inattendue.")
            page = int.from_bytes(wire[3:5], "big")
            length = (24 if page == 4 else 58) if opcode == 0x19 else 40
            if page not in range(count) or wire[5] != length: raise ProtocolError("Page latérale invalide.")
            if page in pages and pages[page] != wire: raise ProtocolError("Pages latérales contradictoires.")
            pages[page] = wire
        self.checkpoint()
        return list(pages.values())

    def read_snapshot(self, passes=2):
        """passes=2 sans référence (connexion) ; passes=1 quand le résultat est
        comparé octet pour octet à un état attendu (avant/après écriture)."""
        if passes not in (1, 2): raise ValueError("passes doit valoir 1 ou 2.")
        self.capabilities_confirmed = self.snapshot_verified = False
        self.progress("Lecture et contrôle de l’identité / Identity check…")
        replies = self.exchange(ReadRequest.IDENTIFICATION)
        identity = decode_identification(decode_input(replies[0]))
        if identity["product"] != PRODUCT:
            raise ProtocolError("Produit différent : connexion arrêtée, aucune écriture.")
        self.observed_firmware=identity["firmware_raw"]
        identity["auxiliary_reports"] = [decode_identification_auxiliary(bytes.fromhex(e["wire_hex"])[1:])
            for e in self.journal if e["transaction"] == self._transaction and e.get("disposition") == "identification_auxiliary_page_1"]
        caps_wire = self.exchange(ReadRequest.CAPABILITIES)[0]
        capabilities = decode_capabilities(caps_wire[1:])
        if capabilities["capability_bytes_hex"] != "010b00":
            raise ProtocolError("Capacités différentes de celles validées sur V3.17.03.")
        self.capabilities_confirmed = True
        snapshots = []
        for repeat in range(1, passes+1):
            self.progress(f"Lecture complète {repeat}/{passes} / Full read {repeat}/{passes}…")
            tables=[]
            for request,selector in ((ReadRequest.DEFAULT_LAYER,0x80),(ReadRequest.FN_LAYER,0x82)):
                pages=LayerPages(selector)
                for wire in self.exchange(request): pages.add(wire[1:])
                tables.append(pages.assemble())
            macros=tuple(assemble_macros(self.side_read(0x19,0x80+i),i) for i in range(10))
            advanced=assemble_advanced(self.side_read(0x22,0x80))
            snapshots.append(Snapshot(*tables,macros,advanced,firmware=self.observed_firmware))
        if passes == 2 and snapshots[0] != snapshots[1]: raise ProtocolError("Deux lectures complètes différentes ; arrêt.")
        final_id=decode_identification(self.exchange(ReadRequest.IDENTIFICATION)[0][1:])
        final_caps=decode_capabilities(self.exchange(ReadRequest.CAPABILITIES)[0][1:])
        if any(final_id[k]!=identity[k] for k in ("product","firmware_raw")) or final_caps["capability_bytes_hex"] != capabilities["capability_bytes_hex"]:
            raise ProtocolError("Identité ou capacités modifiées pendant la lecture.")
        self.checkpoint()
        self.snapshot_verified = True
        self.verified_state=snapshots[0]
        return snapshots[0],identity,capabilities

    def send_approved(self, state, confirmation):
        if confirmation != "OUI" or self.write_started or not self.snapshot_verified:
            raise RequestBlocked("Confirmation OUI requise, un seul lot par transport.")
        if state.firmware!=self.observed_firmware:
            raise RequestBlocked("Instantané d’un autre firmware refusé.")
        if self.observed_firmware not in self.validated_firmwares and not (self.compatibility_probe and state==self.verified_state):
            raise RequestBlocked("Firmware non vérifié : seul un essai identique explicitement approuvé est autorisé.")
        frames=encode_sequence(state)
        self.checkpoint()  # Le service a déjà scellé le plan et l'intention de restauration.
        if self._device.set_nonblocking(1) != 0: raise TransportError("Mode non bloquant impossible.")
        self._count=0
        deadline=self._clock()+self.timeout
        while True:
            wire=self._read(deadline,"before_batch")
            if wire is None: break
            if wire[1]!=1: raise ProtocolError("Rapport résiduel avant le lot.")
        self.write_started=True
        acks=Counter()
        start=self._clock()
        def poll():
            for _ in range(128):
                raw=self._device.read(4096,0)
                if not raw: return False
                wire=bytes(raw); self._record("IN",wire,"batch_ack")
                p=decode_input(wire)
                if p[0]==1: continue
                if p[0] not in (0x19,0x18,0x22) or any(p[1:]):
                    raise ProtocolError("ACK inconnu ou non nul : arrêt, restauration à proposer.")
                acks[p[0]]+=1
                if acks[p[0]]>{0x19:50,0x18:20,0x22:40}[p[0]]:
                    raise ProtocolError("Trop d’ACK ; corrélation impossible.")
            raise ProtocolError("Flux HID excessif.")
        try:
            for index,frame in enumerate(frames):
                target_time=start+self.offsets[index]
                while self._clock() < target_time:
                    poll(); self.sleep(max(0,min(0.001,target_time-self._clock())))
                validate_frame(frame,index,state)
                self._transaction+=1
                event=self._record("OUT",frame,"approved_remap",index=index,delivery="attempted")
                sent=self._device.write(frame)
                event.update(bytes_sent=sent,delivery="sent" if sent==64 else "short")
                if sent!=64: raise TransportError("Envoi incomplet ; aucun réessai.")
                poll()
            deadline=self._clock()+self.timeout; last=self._clock()
            while self._clock()<deadline:
                previous=sum(acks.values()); poll()
                if sum(acks.values())!=previous: last=self._clock()
                if sum(acks.values())==110 and self._clock()-last>=0.1: break
                self.sleep(0.001)
            if dict(acks)!={0x19:50,0x18:20,0x22:40}: raise TransportError(f"110 ACK attendus, reçus : {dict(acks)}.")
            return {f"{k:02X}":v for k,v in acks.items()}
        finally:
            self.checkpoint()
