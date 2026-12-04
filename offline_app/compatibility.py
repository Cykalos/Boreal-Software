"""Versions validées : graine embarquée et validations locales, sans réseau."""
import json
from .paths import ASSETS
from .storage import ConfigStore
from protocol.codec import decode_input,ProtocolError

def verify_structure(reports):
    """Contrôle supplémentaire de forme pour un essai sur une version inconnue.

    Les assembleurs existants ont déjà contrôlé pages/longueurs 18, 19 et 22.
    Les en-têtes 0D/01 sont comparés à ceux de la capture matérielle validée.
    """
    counts={};id_pages=set()
    for report in reports:
        if report.get('direction')!='IN':continue
        p=decode_input(bytes.fromhex(report['wire_hex']));op=p[0];counts[f'{op:02X}']=counts.get(f'{op:02X}',0)+1
        if op==0x0D and p[:5] not in (bytes.fromhex('0d00000032'),bytes.fromhex('0d00000132')):raise ProtocolError('Structure 0D différente de la référence : essai identique interdit.')
        if op==0x0D:id_pages.add(p[3])
        if op==1 and p[:5]!=bytes.fromhex('0100000010'):raise ProtocolError('Structure 01 différente de la référence : essai identique interdit.')
    if not all(op in counts for op in ('0D','01','18','19','22')):raise ProtocolError('Lecture complète requise pour le contrôle structurel.')
    if id_pages!={0,1}:raise ProtocolError('Pages 0D principale et complémentaire requises avant essai identique.')
    return {'status':'same_known_structure','report_size':64,'received_by_opcode':counts,'default_bytes':528,'fn_bytes':528,'macro_slots':10,'macro_bytes_each':256,'advanced_slots':40,'advanced_bytes_each':40}

class FirmwareRegistry:
    def __init__(self,root,config=None):
        self.config=config or ConfigStore(root)
        self.seed=json.loads((ASSETS/'validated_firmwares.json').read_text(encoding='utf-8'))
    @property
    def versions(self):return frozenset(self.seed['validated']) | frozenset(self.config.data.get('validated_firmwares',{}))
    def approve(self,version,report):
        self.config.data.setdefault('validated_firmwares',{})[version]={'report':str(report),'method':'identical_110_ack_double_read'}
        self.config.save()
