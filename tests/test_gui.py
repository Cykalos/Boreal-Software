"""Interactions Qt synthétiques : aucun appareil natif chargé ni ouvert."""
from dataclasses import replace
import tempfile
import unittest
from unittest.mock import patch
from PySide6.QtCore import QThread,Qt,QCoreApplication,QEvent
from PySide6.QtTest import QTest
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication,QDialogButtonBox,QLabel
from offline_app.window import MainWindow,DiffDialog
from offline_app.visual_check import inspect_window
from offline_app.theme import palette

APP=QApplication.instance() or QApplication([])

class GuiTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.window=MainWindow(root=self.folder.name,demo=True)
        self.window.show();APP.processEvents()
    def tearDown(self):
        self.window.state=self.window.baseline;self.window.close();self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        APP.processEvents();self.folder.cleanup()
    def test_default_and_fn_are_staged_separately_no_hardware(self):
        original=self.window.state
        self.window.select_key(103);self.window.set_default()
        self.assertEqual(self.window.state.default[412:416],bytes(4))
        self.window.select_layer("fn");self.window.select_key(70);self.window.assign_usage(0x4E)
        self.assertEqual(self.window.state.fn[280:284],bytes.fromhex("004e0000"))
        self.assertEqual(self.window.state.default[412:416],bytes(4))
        self.assertEqual(self.window.baseline,original)
        self.assertFalse(self.window.apply_button.isEnabled())
        self.assertIsNone(self.window.service.hid_module)
    def test_unknown_type_controls_disabled_and_preserved(self):
        old=self.window.state
        self.window.state=replace(old,default=old.default[:412]+bytes.fromhex("fe123456")+old.default[416:])
        self.window.select_key(103)
        self.assertFalse(self.window.default_button.isEnabled())
        self.assertTrue(all(not b.isEnabled() for b,_ in self.window.choice_buttons))
        self.assertIn("FE 12 34 56",self.window.mapping_label.text())
    def test_apply_requires_review_checkbox_and_restore_exact_oui(self):
        original=self.window.state;self.window.select_key(103);self.window.set_default()
        dialog=DiffDialog(original,self.window.state,"fr",self.window)
        accept=next(b for b in dialog.buttons.buttons() if dialog.buttons.buttonRole(b)==QDialogButtonBox.ButtonRole.AcceptRole)
        self.assertFalse(accept.isEnabled())
        dialog.confirmation.setText("oui");self.assertFalse(accept.isEnabled())
        dialog.confirmation.setText("OUI");self.assertFalse(accept.isEnabled())
        dialog.review_check.setChecked(True);self.assertTrue(accept.isEnabled())
        self.assertIn("index 103",dialog.preview.toPlainText());dialog.close()
        restore=DiffDialog(original,self.window.state,'fr',self.window,restoring=True)
        restore.confirmation.setText('oui');self.assertFalse(restore.approved)
        restore.confirmation.setText('OUI');self.assertTrue(restore.approved);restore.close()
    def test_english_dark_profile_persistence(self):
        self.window.language_box.setCurrentIndex(1);self.window.theme_box.setCurrentIndex(1)
        self.assertEqual(self.window.language,"en");self.assertEqual(self.window.mode,"dark")
        self.assertEqual(self.window.default_button.text(),"Default")
        self.assertTrue(self.window.tabs.isTabEnabled(1));self.assertTrue(self.window.tabs.isTabEnabled(3))
        self.assertTrue(all(not control.isEnabled() for control in self.window.preview_controls))
        self.window.save_profile();self.assertIsNotNone(self.window.config.data["profiles"][0]["snapshot"])
    def test_keyboard_mouse_selects_correct_matrix_index(self):
        APP.processEvents()
        rect=self.window.keyboard.rects[103]
        QTest.mouseClick(self.window.keyboard,Qt.MouseButton.LeftButton,pos=rect.center().toPoint())
        self.assertEqual(self.window.selected,103)
    def test_worker_result_is_delivered_on_gui_thread(self):
        observed=[]
        self.window.run_job(lambda progress:"done",lambda result:observed.append((result,QThread.currentThread()==APP.thread())))
        for _ in range(100):
            QTest.qWait(10)
            if observed and not self.window._jobs:break
        self.assertEqual(observed,[("done",True)])
        self.assertFalse(self.window.busy)
        self.assertFalse(self.window._jobs)

    def test_ampersand_is_literal_not_a_mnemonic(self):
        one=next(b for b,usage in self.window.choice_buttons if usage==0x1E)
        self.assertEqual(one.text(),"1&&")
        self.assertIn("1&",one.toolTip())

    def test_connection_badge_is_separate_from_activity_text(self):
        self.assertEqual(self.window.connection_status.text(),"Non connecté")
        self.assertEqual(self.window.connection_status.property("state"),"disconnected")
        self.window.service.state=self.window.baseline
        self.window.service.identity={"firmware_raw":"V3.17.03"}
        self.window.status.setText("Lecture en cours…");self.window.refresh()
        self.assertEqual(self.window.connection_status.text(),"Connecté · V3.17.03")
        self.assertEqual(self.window.connection_status.property("state"),"connected")
        self.assertEqual(self.window.connection_status.palette().color(QPalette.ColorRole.WindowText).name(),palette(self.window.mode)["status_ok"])
        with patch("offline_app.window.QMessageBox.critical"):
            self.window.error("Diagnostic synthétique")
        self.assertEqual(self.window.connection_status.text(),"Erreur")
        self.assertEqual(self.window.connection_status.property("state"),"error")
        self.assertEqual(self.window.connection_status.palette().color(QPalette.ColorRole.WindowText).name(),palette(self.window.mode)["status_error"])

    def test_apply_count_covers_both_layers_and_zero_disables(self):
        self.window.demo=False;self.window.service.state=self.window.baseline
        self.window.service.identity={'firmware_raw':'V3.17.03'}
        self.window.refresh();self.assertEqual(self.window.apply_button.text(),"Appliquer (0)")
        self.assertFalse(self.window.apply_button.isEnabled())
        self.window.select_key(103);self.window.set_default()
        self.window.select_layer("fn");self.window.select_key(70);self.window.assign_usage(0x4E)
        self.assertEqual(self.window.apply_button.text(),"Appliquer (2)")
        self.assertTrue(self.window.apply_button.isEnabled())
        self.window.state=self.window.baseline;self.window.refresh()
        self.assertFalse(self.window.apply_button.isEnabled())

    def test_gear_opens_about_and_is_accessible(self):
        self.assertFalse(self.window.about_button.icon().isNull())
        self.assertEqual(self.window.about_button.accessibleName(),"À propos")
        self.window.about_button.click()
        self.assertIsNotNone(self.window.modal_overlay)
        self.assertTrue(any("Firmware" in label.text() for label in self.window.modal_overlay.findChildren(QLabel)))
        self.window.modal_overlay.dismiss()

    def test_720p_legends_and_controls_fit_in_both_themes(self):
        self.window.resize(1280,720)
        for mode in (0,1):
            self.window.theme_box.setCurrentIndex(mode);APP.processEvents();APP.processEvents()
            report=inspect_window(self.window)
            self.assertEqual(report["logical_size"],[1280,720])
            self.assertEqual(report["failures"],[])
            self.assertGreaterEqual(report["selected_key_contrast_ratio"],7)
            for index in (36,119,124):
                self.assertTrue(report["legends"][index]["single_line"])
            self.assertEqual(palette(self.window.mode)["legend"],"#b1b3b3")

    def test_hidden_capture_renders_legends_before_inspection(self):
        self.window.hide();self.window.keyboard.legend_metrics={}
        picture=self.window.grab()
        self.assertFalse(picture.isNull())
        self.assertEqual(inspect_window(self.window)["failures"],[])

if __name__=="__main__":unittest.main()
