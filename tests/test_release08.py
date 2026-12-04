"""Régressions 0.8 : événements Qt, reconnexion et compatibilité sans HID natif."""
from dataclasses import replace
import json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import Qt,QPoint,QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication,QLabel,QDialog,QDialogButtonBox,QAbstractButton,QMessageBox
from PySide6.QtTest import QTest
from PySide6.QtGui import QMouseEvent
from offline_app.window import MainWindow,DiffDialog
from offline_app.service import KeyboardService
from offline_app.storage import ConfigStore,read_document
from offline_app.theme import palette
from offline_app.operation import ObservedTransport
from offline_app.presence import DeadlineDevice
from protocol.remap import assign,encode_sequence
from protocol.requests import RequestBlocked
from tests.test_remap_app import Bus,Device,ORIGINAL
from tests.test_ui_bitmap import WIRE
from tests.fakes import identity
from tests.fakes import capabilities

APP=QApplication.instance() or QApplication([])

class ReleaseGuiTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.w=MainWindow(root=self.folder.name,demo=True);self.w.show();APP.processEvents();self.w.grab()
    def tearDown(self):
        self.w.demo=True;self.w.presence.timer.stop();self.w.busy=False
        for _ in range(100):
            if not self.w._jobs:break
            QTest.qWait(10)
        self.w.state=self.w.baseline
        if self.w.modal_overlay:self.w.modal_overlay.dismiss()
        self.w.close();self.w.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);APP.processEvents();self.folder.cleanup()
    def wait_job(self):
        for _ in range(300):
            QTest.qWait(10)
            if not self.w.busy and not self.w._jobs:return
        self.fail('Job did not finish')
    def test_resize_cursor_only_in_six_pixel_band_and_cleared_on_children_leave(self):
        surface=self.w.centralWidget()
        def move(widget,point):
            # Événement Qt direct : indépendant du focus Windows et du curseur physique.
            QApplication.sendEvent(widget,QMouseEvent(QEvent.Type.MouseMove,point,widget.mapToGlobal(point),Qt.MouseButton.NoButton,Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier))
        self.assertTrue(surface.edges_at(QPoint(5,100)));self.assertFalse(surface.edges_at(QPoint(6,100)))
        move(surface,QPoint(2,100));self.assertEqual(surface.cursor().shape(),Qt.CursorShape.SizeHorCursor)
        move(self.w.instructions,QPoint(8,8));APP.processEvents();self.assertEqual(surface.cursor().shape(),Qt.CursorShape.ArrowCursor)
        QApplication.sendEvent(surface,QEvent(QEvent.Type.Leave));self.assertEqual(surface.cursor().shape(),Qt.CursorShape.ArrowCursor)
        move(self.w.about_button,QPoint(10,10));self.assertEqual(self.w.about_button.cursor().shape(),Qt.CursorShape.PointingHandCursor)
    def test_click_every_mapping_and_feature_tab_including_return_trips(self):
        mapping=('assign','combination','macro','advanced')
        for i in (1,2,3,0,3,1,0):
            QTest.mouseClick(self.w.tabs.buttons[i],Qt.MouseButton.LeftButton);APP.processEvents()
            self.assertEqual(self.w.active_page,mapping[i]);self.assertEqual(self.w.page_stack.currentIndex(),self.w.page_indexes[mapping[i]])
        self.w.show_page('actuation')
        for i in (1,0,2,1,2,0,1,0):
            QTest.mouseClick(self.w.feature_header.buttons[i],Qt.MouseButton.LeftButton);APP.processEvents()
            page=('actuation','polling','calibration')[i]
            self.assertEqual(self.w.active_page,page);self.assertEqual(self.w.feature_header.currentIndex(),i);self.assertEqual(self.w.page_stack.currentIndex(),self.w.page_indexes[page])
        for page in ('lighting','socd','other'):
            self.w.show_page(page);QTest.mouseClick(self.w.feature_header.buttons[0],Qt.MouseButton.LeftButton);self.assertEqual(self.w.active_page,page)
    def test_all_deselection_paths(self):
        key=self.w.keyboard.rects[103].center().toPoint()
        for method in ('click','escape','blank','page','layer'):
            self.w.select_layer('default');self.w.show_page('assign');self.w.select_key(103)
            if method=='click':QTest.mouseClick(self.w.keyboard,Qt.MouseButton.LeftButton,pos=key)
            elif method=='escape':QTest.keyClick(self.w,Qt.Key.Key_Escape)
            elif method=='blank':QTest.mouseClick(self.w.instructions,Qt.MouseButton.LeftButton,pos=QPoint(1,1))
            elif method=='page':self.w.show_page('lighting')
            else:self.w.select_layer('fn')
            self.assertIsNone(self.w.selected,method)
    def test_apply_summary_details_checkbox_and_restore_oui(self):
        target=assign(self.w.state,'default',59,bytes.fromhex('00680000'),set(range(132)))
        dialog=DiffDialog(self.w.state,target,'fr',self.w);dialog.show();APP.processEvents()
        self.assertIn('F13',dialog.summary.text());self.assertIn('conservées',dialog.summary.text());self.assertFalse(dialog.preview.isVisible())
        dialog.details_button.click();self.assertTrue(dialog.preview.isVisible());self.assertIn('110 OUT',dialog.preview.toPlainText())
        self.assertFalse(dialog.approved);dialog.review_check.click();self.assertTrue(dialog.approved);dialog.close()
    def test_presence_disconnect_blocks_write_and_reconnect_only_reads(self):
        self.w.demo=False;self.w.service.state=self.w.baseline;self.w.service.identity=dict(self.w.demo_identity);self.w.presence.connected()
        self.w.select_key(103);self.w.set_default();self.assertTrue(self.w.apply_button.isEnabled())
        with patch.object(self.w.presence,'present',return_value=False):self.w.presence.poll()
        self.assertIsNone(self.w.service.state);self.assertTrue(self.w.disconnect_banner.isVisible());self.assertFalse(self.w.apply_button.isEnabled())
        with patch.object(self.w,'_connect_snapshot',return_value=self.w.baseline),patch.object(self.w.service,'apply') as write,patch.object(self.w.presence,'present',return_value=True):
            self.w.presence.poll();self.wait_job();write.assert_not_called()
        self.assertFalse(self.w.presence.missing);self.assertFalse(self.w.disconnect_banner.isVisible())
    def test_reconnect_timeout_or_wrong_identity_returns_to_welcome(self):
        self.w.demo=False;self.w.service.state=self.w.baseline;self.w.service.identity=dict(self.w.demo_identity);self.w.presence.connected();self.w.presence.detached()
        with patch.object(self.w,'_connect_snapshot',side_effect=TimeoutError('10 secondes')):
            self.w.presence.reconnect();self.wait_job()
        self.assertEqual(self.w.screens.currentIndex(),0);self.assertIn('10 secondes',self.w.welcome_status.text());self.assertIsNone(self.w.service.state)
    def test_changed_identity_after_replug_never_writes(self):
        self.w.demo=False;self.w.service.state=self.w.baseline;self.w.service.identity=dict(self.w.demo_identity);self.w.presence.connected();self.w.presence.detached()
        def other(progress):self.w.service.identity={'product':'AUTRE','firmware_raw':'V3.17.03'};return self.w.baseline
        with patch.object(self.w,'_connect_snapshot',side_effect=other),patch.object(self.w.service,'apply') as write:
            self.w.presence.reconnect();self.wait_job();write.assert_not_called()
        self.assertEqual(self.w.screens.currentIndex(),0);self.assertIn('Identité différente',self.w.welcome_status.text())
    def test_reconnect_after_interruption_offers_restore_without_resending(self):
        self.w.demo=False;self.w.service.state=self.w.baseline;self.w.service.identity=dict(self.w.demo_identity);self.w.presence.connected();self.w.presence.detached();self.w.presence.pending_restore=Path('origin.json')
        with patch.object(self.w,'_connect_snapshot',return_value=self.w.baseline),patch.object(self.w.service,'apply') as write,patch('offline_app.presence.QMessageBox.question',return_value=QMessageBox.StandardButton.No) as question:
            self.w.presence.reconnect();self.wait_job();write.assert_not_called();question.assert_called_once()
    def test_all_visible_buttons_have_pointing_cursor_on_hover(self):
        for button in self.w.findChildren(QAbstractButton):
            if button.isVisibleTo(self.w) and button.isEnabled():
                QApplication.sendEvent(button,QEvent(QEvent.Type.Enter))
                self.assertEqual(button.cursor().shape(),Qt.CursorShape.PointingHandCursor,button.objectName())
    def test_interrupted_write_never_replays_and_preserves_restore_path(self):
        self.w.demo=False;self.w.service.state=self.w.baseline;self.w.service.identity=dict(self.w.demo_identity);self.w.presence.connected();self.w.operation_kind='apply';self.w.service.last_backup=Path('before-write.json')
        with patch.object(self.w.service,'apply') as write:
            self.w.presence.detached();write.assert_not_called()
        self.assertEqual(self.w.presence.pending_restore,Path('before-write.json'))
    def test_progress_disables_interface_and_reports_stages_duration(self):
        def callback(progress):
            for message in ('Envoi 0/110','Envoi 55/110','Accusés de réception','Relecture 1/2','Relecture 2/2'):progress(message)
            time.sleep(.02);return self.w.baseline
        self.w.run_job(callback,lambda result:None,kind='apply');self.assertFalse(self.w.surface.isEnabled());self.wait_job()
        self.assertTrue(self.w.surface.isEnabled());self.assertGreater(self.w.last_duration,0);self.assertEqual(self.w.progress.value(),55);self.assertEqual(self.w.progress_caption.text(),'Relecture 2/2')
    def test_sakura_persisted_and_text_contrast_aa(self):
        self.w.theme_box.setCurrentIndex(2);self.assertEqual(ConfigStore(self.folder.name).data['theme'],'sakura')
        p=palette('sakura')
        def lum(h):
            v=[int(h[i:i+2],16)/255 for i in (1,3,5)];v=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in v];return sum(a*b for a,b in zip(v,(.2126,.7152,.0722)))
        for fg,bg in [('text','bg'),('muted','panel'),('legend','key'),('legend','mod_key'),('special_text','special_key'),('selected_text','selected'),('muted','disabled_key')]:
            a,b=sorted((lum(p[fg]),lum(p[bg])));self.assertGreaterEqual((b+.05)/(a+.05),4.5,(fg,bg))

class NewFirmwareBus(Bus):
    def device(self):
        device=NewFirmwareDevice(self);self.handles.append(device);return device
class NewFirmwareDevice(Device):
    def write(self,wire):
        if wire[1]==0x0D:
            reply=bytearray(identity(version='V3.18.00'));reply[5]=50
            auxiliary=(bytes.fromhex('010d00000132')+b'Oct 27 2025,16:53:31').ljust(64,b'\0')
            self.bus.outputs.append(wire);self.queue.extend((bytes(reply),auxiliary));return 64
        if wire[1]==1:
            reply=bytearray(capabilities(flags17=0x0B,socd=1));reply[5]=16
            self.bus.outputs.append(wire);self.queue.append(bytes(reply));return 64
        if wire[1]==0x0E:self.bus.outputs.append(wire);self.queue.append(WIRE);return 64
        return super().write(wire)

class CompatibilityTests(unittest.TestCase):
    def test_backup_from_other_firmware_refused_even_on_validated_device(self):
        bus=Bus();t=bus.factory(bus.device(),[]);t.read_snapshot();target=replace(ORIGINAL,firmware='V3.18.00')
        with self.assertRaises(RequestBlocked):t.send_approved(target,'OUI')
        with tempfile.TemporaryDirectory() as root:
            service=KeyboardService(root,hid_module=bus,transport_factory=bus.factory);service.connect()
            with self.assertRaises(ValueError):service.apply(target,'OUI',restore=True)
    def test_different_product_refused_before_any_config_write(self):
        class Other(NewFirmwareDevice):
            def write(self,wire):
                if wire[1]==0x0D:self.bus.outputs.append(wire);self.queue.append(identity(product='OTHER',version='V3.17.03'));return 64
                return super().write(wire)
        bus=NewFirmwareBus();t=bus.factory(Other(bus),[])
        with self.assertRaises(Exception):t.read_snapshot()
        self.assertEqual(len(bus.outputs),1)
    def test_invalid_fn_structure_refuses_probe_without_config_out(self):
        with tempfile.TemporaryDirectory() as root:
            bus=NewFirmwareBus();s=KeyboardService(root,hid_module=bus,transport_factory=bus.factory);s.connect();count=len(bus.outputs)
            with patch('offline_app.ui_reads.collect_fn_bitmap',return_value={'status':'unavailable'}):
                with self.assertRaises(ValueError):s.compatibility_test('COMPATIBILITE')
            self.assertEqual(len(bus.outputs),count);self.assertFalse(s.firmware_validated);self.assertEqual(read_document(s.last_journal)['status'],'failed')
    def test_unknown_can_backup_but_never_modify_before_identical_success(self):
        with tempfile.TemporaryDirectory() as root:
            bus=NewFirmwareBus();s=KeyboardService(root,hid_module=bus,transport_factory=bus.factory);state=s.connect()
            self.assertEqual(state.firmware,'V3.18.00');self.assertFalse(s.firmware_validated);self.assertTrue(s.last_backup.exists())
            with self.assertRaises(ValueError):s.apply(state,'OUI')
            with self.assertRaises(ValueError):s.compatibility_test('OUI')
            s.fn_structure_verified=True;self.assertEqual(s.compatibility_test('COMPATIBILITE'),state);self.assertTrue(s.firmware_validated)
            self.assertIn('V3.18.00',ConfigStore(root).data['validated_firmwares']);self.assertEqual(read_document(s.last_journal)['status'],'compatibility_verified')
    def test_unknown_transport_probe_only_accepts_exact_read_state(self):
        bus=NewFirmwareBus();t=bus.factory(bus.device(),[],compatibility_probe=True);state=t.read_snapshot()[0];target=replace(state,fn=b'\x00\x04\x00\x00'+state.fn[4:])
        with self.assertRaises(RequestBlocked):t.send_approved(target,'OUI')
    def test_failed_compatibility_keeps_version_unapproved_and_full_report(self):
        with tempfile.TemporaryDirectory() as root:
            bus=NewFirmwareBus(fault='bad_ack');s=KeyboardService(root,hid_module=bus,transport_factory=bus.factory);s.connect();s.fn_structure_verified=True
            with self.assertRaises(Exception):s.compatibility_test('COMPATIBILITE')
            self.assertFalse(s.firmware_validated);self.assertEqual(read_document(s.last_journal)['status'],'failed');self.assertTrue(s.uncertain)
    def test_observer_preserves_110_frames_and_reports_progress(self):
        bus=Bus();messages=[];t=ObservedTransport(bus.device(),[],progress=messages.append,clock=bus.clock,sleeper=lambda x:setattr(bus.clock,'value',bus.clock.value+x));t.read_snapshot();t.send_approved(ORIGINAL,'OUI');t.read_snapshot()
        self.assertEqual([w for w in bus.outputs if w in encode_sequence(ORIGINAL)],list(encode_sequence(ORIGINAL)))
        self.assertIn('Envoi 110/110',messages);self.assertIn('Relecture 2/2',messages)
        self.assertEqual([int(m.split()[1].split('/')[0]) for m in messages if m.startswith('Envoi ')],list(range(111)))
    def test_reconnect_deadline_device_refuses_late_out(self):
        bus=Bus();dev=DeadlineDevice(bus.device(),time.monotonic()-1)
        with self.assertRaises(TimeoutError):dev.write(bytes(64))
        self.assertEqual(bus.outputs,[])
