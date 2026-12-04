"""Phase 5 : codec, appareil simulé, préservation des sections et reprise sans HID natif."""
from collections import deque,Counter
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from backup import verify
from protocol import ProtocolError
from protocol.requests import RequestBlocked
from protocol.remap import (Snapshot,readonly_request,encode_sequence,validate_frame,
                            validate_remapping,assign,differences)
from protocol.site_capture import trusted_site_plan
from offline_app.catalog import EDITABLE,assignment_groups,describe
from offline_app.service import KeyboardService
from offline_app.storage import ConfigStore,write_document,load_snapshot,read_document
from offline_app.transport import RemapTransport
from tests.fakes import Clock,identity,capabilities

PLAN=trusted_site_plan()
ORIGINAL=Snapshot(PLAN.raw_original,bytes(528),tuple(bytes(256) for _ in range(10)),bytes(1600))

def response_page(op,selector,page,body):
    return (bytes([1,op,selector])+page.to_bytes(2,"big")+bytes([len(body)])+body).ljust(64,b"\0")

class Bus:
    """Émule les pages indépendamment du codec d'écriture, sur mémoire partagée."""
    def __init__(self,state=ORIGINAL,fault=None):
        self.state=state;self.fault=fault;self.clock=Clock();self.outputs=[];self.handles=[];self.pending=[];self.reads=0
    def enumerate(self,vid,pid):
        return [{"path":b"gui-device","vendor_id":0x2E3C,"product_id":0xC365,"usage_page":0xFF1B,"usage":0x91,"bus_type":1,"interface_number":2}]
    def device(self):
        device=Device(self);self.handles.append(device);return device
    def factory(self,device,journal,**kwargs):
        return RemapTransport(device,journal,clock=self.clock,sleeper=lambda s:setattr(self.clock,"value",self.clock.value+s),**kwargs)

class Device:
    def __init__(self,bus):self.bus=bus;self.queue=deque();self.nonblocking=False;self.closed=False;self.batch=[]
    def open_path(self,path):assert path==b"gui-device"
    def close(self):self.closed=True
    def set_nonblocking(self,flag):self.nonblocking=bool(flag);return 0
    def read(self,size,timeout):
        if timeout==0:assert self.nonblocking
        if self.queue:self.bus.clock.value+=0.0001;return list(self.queue.popleft())
        self.bus.clock.value+=timeout/1000;return []
    def write(self,frame):
        self.bus.outputs.append(frame);op,selector=frame[1:3]
        if op==0x0D:
            self.queue.append(identity(version="V3.17.03" if self.bus.fault!="firmware" else "V9_9_9"));return 64
        if op==1:self.queue.append(capabilities(flags17=0x0B,socd=1));return 64
        if op==0x18 and selector in (0x80,0x82):
            self.bus.reads+=1
            table=self.bus.state.default if selector==0x80 else self.bus.state.fn
            for i in range(10):self.queue.append(response_page(op,selector,i,table[56*i:56*(i+1)]))
            return 64
        if op==0x19 and selector in range(0x80,0x8A):
            table=self.bus.state.macros[selector-0x80]
            for i in range(5):self.queue.append(response_page(op,selector,i,table[58*i:58*(i+1)]))
            return 64
        if op==0x22 and selector==0x80:
            for i in range(40):self.queue.append(response_page(op,selector,i,self.bus.state.advanced[40*i:40*(i+1)]))
            return 64
        assert op in (0x19,0x18,0x22)
        self.batch.append(frame)
        ack=bytes([1,op])+bytes(62)
        if self.bus.fault=="bad_ack":ack=ack[:3]+b"\x01"+ack[4:]
        if self.bus.fault=="delayed":self.bus.pending.append(ack)
        elif not(self.bus.fault=="missing_ack" and len(self.batch)==110):self.queue.append(ack)
        if len(self.batch)==110:
            macros=[bytearray(256) for _ in range(10)];tables={0:bytearray(528),2:bytearray(528)};advanced=bytearray(1600)
            for w in self.batch:
                op,slot=w[1:3];page=int.from_bytes(w[3:5],"big");body=w[6:6+w[5]]
                if op==0x19:macros[slot][page*58:page*58+len(body)]=body
                elif op==0x18:tables[slot][page*56:page*56+len(body)]=body
                else:advanced[slot*40:(slot+1)*40]=body[:40]
            self.bus.state=Snapshot(bytes(tables[0]),bytes(tables[2]),tuple(bytes(m) for m in macros),bytes(advanced))
            self.queue.extend(self.bus.pending);self.bus.pending=[]
            if self.bus.fault=="readback":self.bus.state=replace(self.bus.state,fn=b"\x00\x06\x00\x00"+self.bus.state.fn[4:])
        return 64

class RemapCodecTests(unittest.TestCase):
    def test_matches_complete_validated_site_sequence_without_heartbeat(self):
        self.assertEqual(encode_sequence(ORIGINAL),tuple(w for w in PLAN.original if w[1]!=1))
        variant=assign(ORIGINAL,"default",103,bytes(4),EDITABLE)
        self.assertEqual(encode_sequence(variant),tuple(w for w in PLAN.modified if w[1]!=1))
    def test_both_layers_and_macros_opaque_are_preserved(self):
        opaque=replace(ORIGINAL,macros=tuple(bytes((i+j)%256 for j in range(256)) for i in range(10)),advanced=bytes(i%256 for i in range(1600)))
        bus=Bus(opaque);transport=bus.factory(bus.device(),[])
        actual,_,_=transport.read_snapshot();self.assertEqual(actual,opaque)
        target=assign(actual,"fn",103,bytes.fromhex("004e0000"),EDITABLE)
        validate_remapping(actual,target,EDITABLE)
        transport.send_approved(target,"OUI")
        self.assertEqual(bus.state,target)
        self.assertEqual(transport.read_snapshot()[0],target)
    def test_whitelist_blocks_every_other_opcode_and_selector(self):
        accepted={(0x0D,0),(1,0),(0x18,0x80),(0x18,0x82),(0x22,0x80)}|{(0x19,i) for i in range(0x80,0x8A)}
        for op in range(256):
            for selector in (0,1,2,0x11,0x80,0x82,0x89,0x90):
                if (op,selector) in accepted:self.assertEqual(len(readonly_request(op,selector)),64)
                else:
                    with self.assertRaises(RequestBlocked):readonly_request(op,selector)
    def test_any_tampered_frame_is_blocked_at_point_of_send(self):
        for index,frame in enumerate(encode_sequence(ORIGINAL)):
            for position in range(64):
                altered=bytearray(frame);altered[position]^=1
                with self.assertRaises(RequestBlocked):validate_frame(bytes(altered),index,ORIGINAL)
    def test_unknown_entries_preserved_and_not_editable(self):
        opaque=replace(ORIGINAL,default=ORIGINAL.default[:412]+bytes.fromhex("fe123456")+ORIGINAL.default[416:])
        target=assign(opaque,"fn",103,bytes.fromhex("004e0000"),EDITABLE)
        validate_remapping(opaque,target,EDITABLE)
        self.assertEqual(target.default,opaque.default)
        with self.assertRaises(RequestBlocked):assign(opaque,"default",103,bytes(4),EDITABLE)
        with self.assertRaises(RequestBlocked):assign(ORIGINAL,"default",120,bytes(4),EDITABLE)
    def test_side_sections_cannot_change_via_apply(self):
        with self.assertRaises(RequestBlocked):validate_remapping(ORIGINAL,replace(ORIGINAL,advanced=b"\x01"+bytes(1599)),EDITABLE)
    def test_azerty_and_type13(self):
        self.assertEqual(dict(assignment_groups()[0])["A"],0x14)
        self.assertEqual(dict(assignment_groups()[0])["M"],0x33)
        self.assertEqual(describe(bytes.fromhex("13e3e116")),"L-Win+L-Shift+S")
        self.assertEqual(describe(bytes.fromhex("13e72c00")),"R-Win+Espace")
        self.assertEqual(describe(bytes.fromhex("fe123456")),"FE 12 34 56")
    def test_delayed_ack_not_waited_between_pages(self):
        bus=Bus(fault="delayed");transport=bus.factory(bus.device(),[])
        transport.read_snapshot()
        self.assertEqual(transport.send_approved(ORIGINAL,"OUI"),{"19":50,"18":20,"22":40})
    def test_bad_or_missing_ack_stops(self):
        for fault in ("bad_ack","missing_ack"):
            with self.subTest(fault=fault):
                bus=Bus(fault=fault);transport=bus.factory(bus.device(),[])
                transport.read_snapshot()
                with self.assertRaises((ProtocolError,RuntimeError)):transport.send_approved(ORIGINAL,"OUI")
    def test_no_confirmation_no_out(self):
        bus=Bus();transport=bus.factory(bus.device(),[])
        with self.assertRaises(RequestBlocked):transport.send_approved(ORIGINAL,"oui")
        self.assertEqual(bus.outputs,[])
    def test_optional_reads_blocked_before_capabilities(self):
        bus=Bus();transport=bus.factory(bus.device(),[])
        with self.assertRaises(RequestBlocked):transport.side_read(0x19,0x80)
        with self.assertRaises(RequestBlocked):transport.send_approved(ORIGINAL,"OUI")
        self.assertEqual(bus.outputs,[])

class RemapServiceTests(unittest.TestCase):
    def make_service(self,root,bus):
        return KeyboardService(root,hid_module=bus,transport_factory=bus.factory)
    def test_connection_is_read_only_and_backup_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            bus=Bus();service=self.make_service(folder,bus)
            self.assertEqual(service.connect(),ORIGINAL)
            self.assertEqual(load_snapshot(service.last_backup),ORIGINAL)
            self.assertTrue(all(w in {r.frame for r in PLAN.reads} for w in bus.outputs))
            self.assertEqual(len(service.identity["auxiliary_reports"]),0)
            self.assertTrue(all(d.closed for d in bus.handles))
    def test_apply_only_expected_changes_and_sealed_journal(self):
        with tempfile.TemporaryDirectory() as folder:
            bus=Bus();service=self.make_service(folder,bus);service.connect()
            target=assign(service.state,"fn",103,bytes.fromhex("004e0000"),EDITABLE)
            self.assertEqual(service.apply(target,"OUI"),target)
            log=json.loads(service.last_journal.read_text(encoding="utf-8"))
            self.assertTrue(verify(log));self.assertEqual(log["data"]["status"],"applied_verified")
            self.assertFalse(log["data"]["restoration_required"])
            self.assertEqual(len([r for r in log["data"]["reports"] if r["phase"]=="approved_remap"]),110)
            self.assertEqual(load_snapshot(service.last_backup),ORIGINAL)
    def test_stale_state_refused_before_any_configuration_write(self):
        with tempfile.TemporaryDirectory() as folder:
            bus=Bus();service=self.make_service(folder,bus);service.connect()
            target=assign(ORIGINAL,"default",103,bytes(4),EDITABLE)
            bus.state=assign(ORIGINAL,"fn",103,bytes.fromhex("004e0000"),EDITABLE)
            with self.assertRaises(ValueError):service.apply(target,"OUI")
            self.assertTrue(all(w in {r.frame for r in PLAN.reads} for w in bus.outputs))
    def test_failed_readback_requires_explicit_restore_fresh_read(self):
        with tempfile.TemporaryDirectory() as folder:
            bus=Bus();service=self.make_service(folder,bus);service.connect();backup=service.last_backup
            target=assign(ORIGINAL,"default",103,bytes(4),EDITABLE);bus.fault="readback"
            with self.assertRaises(ValueError):service.apply(target,"OUI")
            self.assertTrue(service.uncertain)
            with self.assertRaises(ValueError):service.apply(target,"OUI")
            bus.fault=None;service.connect()
            self.assertEqual(service.restore(backup,"OUI"),ORIGINAL)
            self.assertFalse(service.uncertain)
    def test_wrong_firmware_never_writes_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            bus=Bus(fault="firmware");service=self.make_service(folder,bus)
            state=service.connect();self.assertFalse(service.firmware_validated)
            self.assertEqual(state.firmware,'V9_9_9')
            with self.assertRaises(ValueError):service.apply(state,'OUI')
            self.assertTrue(all(w in {r.frame for r in PLAN.reads} for w in bus.outputs))
    def test_profiles_and_import_export_are_local_and_integrity_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            config=ConfigStore(folder);self.assertEqual(len(config.data["profiles"]),5)
            config.save_profile(2,ORIGINAL);path=Path(folder)/"export.json";config.export_profile(2,path)
            self.assertEqual(config.import_profile(3,path),ORIGINAL)
            self.assertEqual(ConfigStore(folder).data["profiles"][3]["snapshot"],ORIGINAL.as_dict())
            doc=json.loads(path.read_text(encoding="utf-8"));doc["data"]["name"]="tampered";path.write_text(json.dumps(doc),encoding="utf-8")
            with self.assertRaises(ValueError):load_snapshot(path)
    def test_invalid_config_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"config.json";path.write_text("invalid",encoding="utf-8")
            with self.assertRaises(ValueError):ConfigStore(folder)
            self.assertEqual(path.read_text(encoding="utf-8"),"invalid")

if __name__=="__main__":unittest.main()
