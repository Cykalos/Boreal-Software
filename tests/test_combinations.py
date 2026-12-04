"""Type 13, AZERTY, événements physiques synthétiques et pipeline inchangé."""
from dataclasses import replace
import json,tempfile,unittest
from pathlib import Path
import hashlib
from unittest.mock import patch
from PySide6.QtCore import Qt,QEvent,QCoreApplication
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication,QDialog
from PySide6.QtTest import QTest
from protocol.combinations import encode_combination,decode_combination,stage_combination
from protocol.remap import differences,encode_sequence
from offline_app.catalog import EDITABLE,combination_label,describe
from offline_app.window import MainWindow,DiffDialog
from offline_app.key_capture import event_usage
from offline_app.service import KeyboardService
from tests.test_remap_app import ORIGINAL,Bus

APP=QApplication.instance() or QApplication([])

class RecordedCombinationTests(unittest.TestCase):
    def test_three_captured_apply_sequences_match_existing_110_frame_encoder(self):
        path=Path(__file__).resolve().parents[1]/'analysis/captures/logtryhard-20261114-combination.txt'
        raw=path.read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),'358341165e3e835b3b5cc23066f61e3e64c8f4cdc051b87bc7f55d780769e57a')
        capture=json.loads(raw.decode('utf-8-sig'));outs=[(e,bytes.fromhex(e['payloadHex'])) for e in capture['events'] if e.get('direction')=='OUT' and e.get('payloadHex')]
        sequences=[]
        for i,(event,payload) in enumerate(outs):
            if payload[:5]!=bytes.fromhex('190000003a'):continue
            batch=[(e,w) for e,w in outs[i:] if w[0]!=1][:110]
            default=b''.join(w[5:5+w[4]] for e,w in batch if w[:2]==b'\x18\x00')
            fn=b''.join(w[5:5+w[4]] for e,w in batch if w[:2]==b'\x18\x02')
            self.assertEqual(fn,bytes(528));self.assertTrue(all(not any(w[5:5+w[4]]) for e,w in batch if w[0] in (0x19,0x22)))
            state=replace(ORIGINAL,default=default,fn=fn)
            self.assertEqual(encode_sequence(state),tuple(b'\x01'+w for e,w in batch));sequences.append((event['seq'],default[236:240]))
        self.assertEqual(sequences,[(380,bytes.fromhex('13e0e104')),(648,bytes(4)),(871,bytes(4))])

def key_event(scan,key=Qt.Key.Key_unknown,vk=0,*,release=False,repeat=False):
    return QKeyEvent(QEvent.Type.KeyRelease if release else QEvent.Type.KeyPress,key,Qt.KeyboardModifier.NoModifier,scan,vk,0,'',repeat)

class CombinationCodecTests(unittest.TestCase):
    def test_hardware_vectors_and_azerty_names(self):
        for hexcode,values,label in [('13e0e104',(0xE0,0xE1,4),'L-Ctrl+L-Shift+Q'),('13e3e116',(0xE3,0xE1,0x16),'L-Win+L-Shift+S'),('13e72c00',(0xE7,0x2C),'R-Win+Espace')]:
            raw=bytes.fromhex(hexcode);self.assertEqual(decode_combination(raw),values);self.assertEqual(encode_combination(values),raw);self.assertEqual(combination_label(raw),label)
        self.assertEqual(encode_combination((0xE0,0xE1,0x14)),bytes.fromhex('13e0e114'))
    def test_stable_modifier_order_and_ordinary_keys_after_them(self):
        self.assertEqual(encode_combination((0x14,0xE5,0xE0)),bytes.fromhex('13e5e014'))
        self.assertEqual(encode_combination((0xE0,0x14,0xE5)),bytes.fromhex('13e0e514'))
        self.assertEqual(encode_combination((0x14,)),bytes.fromhex('13140000'))
    def test_four_elements_duplicates_zero_and_invalid_padding_refused(self):
        for values in ((),(0xE0,0xE1,0x14,0x15),(0xE0,0xE0),(0,),(256,),(True,)):
            with self.assertRaises(ValueError):encode_combination(values)
        for hexcode in ('13000000','13e00014','13e0e000','00e0e114'):
            with self.assertRaises(ValueError):decode_combination(bytes.fromhex(hexcode))
    def test_staging_changes_only_target_and_preserves_opaque_sections(self):
        target=stage_combination(ORIGINAL,'default',59,(0xE0,0xE1,0x29),EDITABLE)
        self.assertEqual(differences(ORIGINAL,target),[{'layer':'default','index':59,'before':'00000000','after':'13e0e129'}]);self.assertEqual(target.fn,ORIGINAL.fn);self.assertEqual(target.macros,ORIGINAL.macros);self.assertEqual(target.advanced,ORIGINAL.advanced)
        self.assertEqual(len(encode_sequence(target)),110)
    def test_full_pipeline_combination_then_default_on_simulated_keyboard(self):
        with tempfile.TemporaryDirectory() as root:
            bus=Bus();service=KeyboardService(root,hid_module=bus,transport_factory=bus.factory);state=service.connect()
            target=stage_combination(state,'default',59,(0xE0,0xE1,0x29),EDITABLE)
            self.assertEqual(service.apply(target,'OUI'),target)
            log=json.loads(service.last_journal.read_text(encoding='utf-8'))['data'];self.assertEqual(log['acks'],{'19':50,'18':20,'22':40})
            self.assertEqual(len([e for e in log['reports'] if e['phase']=='approved_remap']),110)
            self.assertEqual(service.apply(state,'OUI'),state)
    def test_windows_scans_use_physical_azerty_and_distinguish_sides(self):
        for scan,key,vk,usage in [(0x10,Qt.Key.Key_A,0x41,0x14),(0x1E,Qt.Key.Key_Q,0x51,4),(0x1D,Qt.Key.Key_Control,0x11,0xE0),(0xE01D,Qt.Key.Key_Control,0x11,0xE4),(0x36,Qt.Key.Key_Shift,0x10,0xE5),(0xE038,Qt.Key.Key_AltGr,0x12,0xE6),(0xE05C,Qt.Key.Key_Meta,0x5C,0xE7),(1,Qt.Key.Key_Escape,0x1B,0x29)]:
            self.assertEqual(event_usage(key_event(scan,key,vk)),usage)
        self.assertEqual(event_usage(key_event(0,Qt.Key.Key_A)),0x14)

class CombinationGuiTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.w=MainWindow(root=self.folder.name,demo=True);self.w.show();APP.processEvents();self.w.show_page('combination');self.w.select_key(59)
    def tearDown(self):
        self.w.state=self.w.baseline;self.w.close();self.w.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);APP.processEvents();self.folder.cleanup()
    def click_usage(self,usage):
        button=next(b for b,u in self.w.combo_editor.choice_buttons if u==usage);QTest.mouseClick(button,Qt.MouseButton.LeftButton)
    def test_grid_uses_azerty_preserves_modifier_order_and_updates_all_labels(self):
        self.click_usage(0x14);self.click_usage(0xE5);self.click_usage(0xE0)
        raw=self.w.state.default[236:240];self.assertEqual(raw,bytes.fromhex('13e5e014'));self.assertEqual(self.w.combo_editor.assignment.text(),'R-Shift+L-Ctrl+A')
        self.w.key_bubble.show_key(self.w.keyboard,59);self.assertEqual(self.w.key_bubble.lines[2],'R-Shift+L-Ctrl+A')
        dialog=DiffDialog(self.w.baseline,self.w.state,'fr',self.w);self.assertIn('R-Shift+L-Ctrl+A',dialog.summary.text());dialog.close();self.assertEqual(self.w.apply_button.text(),'Appliquer (1)')
        self.assertIsNone(self.w.service.hid_module)
    def test_duplicate_fourth_refused_without_changing_snapshot(self):
        for usage in (0xE0,0xE1,0x14):self.click_usage(usage)
        before=self.w.state;self.click_usage(0xE0);self.assertEqual(self.w.state,before);self.assertIn('deux fois',self.w.combo_editor.message.text())
        self.click_usage(0x15);self.assertEqual(self.w.state,before);self.assertIn('1 à 3',self.w.combo_editor.message.text())
    def test_existing_pgup_preloaded_editable_and_default_restorable(self):
        self.w.select_key(81);self.assertEqual(self.w.combo_editor.values,(0xE3,0xE1,0x16));self.assertTrue(self.w.combo_editor.editable)
        self.w.combo_editor.remove(2);self.click_usage(0x14);self.assertEqual(self.w.state.default[324:328],bytes.fromhex('13e3e114'))
        self.w.combo_editor.default_button.click();self.assertEqual(self.w.state.default[324:328],bytes(4))
    def test_native_capture_replaces_existing_including_escape_without_deselect(self):
        field=self.w.combo_editor.capture;field.setFocus();APP.processEvents()
        for scan,key in ((0x1D,Qt.Key.Key_Control),(0x2A,Qt.Key.Key_Shift),(1,Qt.Key.Key_Escape)):
            APP.sendEvent(field,key_event(scan,key));APP.sendEvent(field,key_event(scan,key,release=True))
        self.assertEqual(self.w.selected,59);self.assertEqual(self.w.state.default[236:240],bytes.fromhex('13e0e129'))
        APP.sendEvent(field,key_event(1,Qt.Key.Key_Escape,repeat=True));self.assertEqual(self.w.state.default[236:240],bytes.fromhex('13e0e129'))
    def test_capture_tab_keeps_focus_and_native_letter_is_azerty(self):
        field=self.w.combo_editor.capture;field.setFocus();APP.processEvents();APP.sendEvent(field,key_event(0x10,Qt.Key.Key_Q))
        self.assertEqual(self.w.state.default[236:240],bytes.fromhex('13140000'))
        APP.sendEvent(field,key_event(0x0F,Qt.Key.Key_Tab));self.assertEqual(self.w.selected,59);self.assertEqual(self.w.combo_editor.values,(0x14,0x2B))
    def test_unknown_structural_fn_and_reserved_keys_remain_locked(self):
        self.w.select_key(120);self.assertFalse(self.w.combo_editor.editable)
        self.w.select_layer('fn');self.w.select_key(75);self.assertFalse(self.w.combo_editor.editable)
        self.w.select_layer('default');self.w.state=replace(self.w.state,default=self.w.state.default[:236]+bytes.fromhex('fe010203')+self.w.state.default[240:]);self.w.select_key(59);self.assertFalse(self.w.combo_editor.editable)
    def test_apply_uses_existing_service_and_requires_review(self):
        self.w.demo=False;self.w.service.state=self.w.baseline;self.w.service.identity=dict(self.w.demo_identity)
        for usage in (0xE0,0xE1,0x29):self.click_usage(usage)
        target=self.w.state;dialog=DiffDialog(self.w.baseline,target,'fr',self.w);dialog.review_check.setChecked(True)
        with patch('offline_app.window.DiffDialog',return_value=dialog),patch.object(dialog,'exec',return_value=QDialog.DialogCode.Accepted),patch.object(self.w,'run_job') as job:
            self.w.apply_dialog();callback,handler=job.call_args.args
            with patch.object(self.w.service,'apply',return_value=target) as send:callback(lambda text:None);send.assert_called_once_with(target,'OUI',confirmation_method='review_checkbox')
        dialog.close()
