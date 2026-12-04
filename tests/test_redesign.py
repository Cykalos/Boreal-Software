"""Refonte 0.7 : navigation sans HID, cadres, maquettes et absence de chevauchement."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt,QCoreApplication,QEvent,QPoint
from PySide6.QtWidgets import QApplication,QComboBox,QWidget,QPushButton,QLabel
from PySide6.QtTest import QTest
from offline_app.window import MainWindow
from offline_app.widgets import Dropdown
from offline_app.visual_check import visible_overlap_failures
from offline_app.tooltip import mapping_text
from tests.test_ui_bitmap import EXPECTED

APP=QApplication.instance() or QApplication([])

class RedesignTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.window=MainWindow(root=self.folder.name,demo=True);self.window.show();APP.processEvents()
    def tearDown(self):
        self.window.state=self.window.baseline
        if self.window.modal_overlay is not None:self.window.modal_overlay.dismiss()
        self.window.close();self.window.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);APP.processEvents();self.folder.cleanup()
    def test_frameless_custom_selectors_and_local_font(self):
        self.assertTrue(self.window.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertEqual(self.window.findChildren(QComboBox),[])
        self.assertIsInstance(self.window.language_box,Dropdown)
        self.assertEqual(self.window.font().family(),"Noto Sans")
    def test_title_bar_double_click_maximizes_and_restores(self):
        QTest.mouseDClick(self.window.title_bar,Qt.MouseButton.LeftButton,pos=QPoint(250,12));APP.processEvents();self.assertTrue(self.window.isMaximized())
        QTest.mouseDClick(self.window.title_bar,Qt.MouseButton.LeftButton,pos=QPoint(250,12));APP.processEvents();self.assertFalse(self.window.isMaximized())
    def test_every_page_has_no_visible_sibling_overlaps_in_both_themes(self):
        for theme in (0,1,2):
            self.window.theme_box.setCurrentIndex(theme)
            for page in ("lighting","actuation","polling","calibration","socd","other","assign","combination","macro","advanced"):
                self.window.show_page(page);APP.processEvents();self.window.grab()
                self.assertEqual(visible_overlap_failures(self.window),[],(theme,page))
                if page not in ("assign","combination","macro","advanced"):
                    current=self.window.feature_headers[page]
                    self.assertTrue(current.isVisibleTo(self.window))
                    self.assertTrue(all(not header.isVisibleTo(self.window) for name,header in self.window.feature_headers.items() if name!=page))
        self.assertIsNone(self.window.service.hid_module)
    def test_overlap_detector_catches_an_intentional_collision(self):
        parent=QWidget(self.window.surface);parent.setGeometry(20,20,100,80);parent.show()
        one=QLabel("one",parent);two=QLabel("two",parent)
        for widget in (one,two):widget.setGeometry(1,1,50,30);widget.show()
        self.assertTrue(visible_overlap_failures(self.window));parent.hide();parent.deleteLater()
    def test_lighting_rgb_and_background_fit_without_scroll(self):
        self.window.resize(1440,940);self.window.show_page("lighting");APP.processEvents();self.window.grab()
        scroll=self.window.page_stack.currentWidget();viewport=scroll.viewport()
        self.assertEqual(scroll.verticalScrollBar().maximum(),0)
        self.assertEqual(scroll.horizontalScrollBar().maximum(),0)
        for field in self.window.rgb_controls+self.window.lighting_swatches:
            rect=field.rect().translated(field.mapTo(viewport,QPoint(0,0)))
            self.assertTrue(viewport.rect().contains(rect),field.objectName() or field.accessibleName())
            self.assertTrue(field.isVisibleTo(self.window))
        self.assertEqual(len(self.window.direction_buttons),6)
        self.assertTrue(all(not b.icon().isNull() and not b.isEnabled() for b in self.window.direction_buttons))
        self.assertEqual(self.window.lighting_swatches[1].objectName(),"backgroundSwatch")
    def test_full_captured_fn_mask_controls_the_render_and_editing(self):
        self.window.select_layer("fn");self.window.grab()
        self.assertEqual(sorted(self.window.keyboard.locked_indices),EXPECTED)
        self.window.select_key(75);self.assertFalse(self.window.default_button.isEnabled())
        before=self.window.state;self.window.assign_usage(0x04);self.assertEqual(self.window.state,before)
        self.window.select_key(70);self.assertTrue(self.window.default_button.isEnabled())
    def test_unavailable_bitmap_does_not_gray_fn_or_block_connection(self):
        self.window.demo=False;self.window.service.state=self.window.baseline
        with patch.object(self.window.service,"connect",return_value=self.window.baseline),patch("offline_app.window.collect_fn_bitmap",return_value={"indices":[],"warning":"format inattendu"}):
            result=self.window._connect_snapshot(lambda value:None)
        self.assertEqual(result,self.window.baseline);self.window.select_layer("fn");self.window.refresh()
        self.assertEqual(self.window.keyboard.locked_indices,frozenset())
        self.assertTrue(self.window.fn_warning_label.isVisibleTo(self.window))
        self.window.select_key(75);self.assertTrue(self.window.default_button.isEnabled())
    def test_no_preview_control_can_trigger_hid(self):
        for page in ("lighting","actuation","polling","calibration","socd","other","macro","advanced"):
            self.window.show_page(page)
            self.assertTrue(all(not control.isEnabled() for control in self.window.preview_controls))
        self.assertIsNone(self.window.service.hid_module)
    def test_welcome_demo_and_refresh_never_open_hid(self):
        self.window.show_page("connection");self.assertEqual(self.window.screens.currentIndex(),0)
        self.window.connect_button.click();self.assertEqual(self.window.screens.currentIndex(),1)
        self.assertFalse(self.window.refresh_button.isEnabled());self.assertIsNone(self.window.service.hid_module)
    def test_bubble_uses_site_combination_notation(self):
        self.assertEqual(mapping_text(bytes.fromhex("13e3e116"),81),("Combinaison de touches","L-Win+L-Shift+S"))
        self.assertEqual(mapping_text(bytes(4),47),("Par défaut","e€"))
    def test_context_import_export_targets_requested_local_profile(self):
        before=self.window.state;active=self.window.active_profile
        self.window.config.save_profile(3,before);path=Path(self.folder.name)/"profile.json"
        with patch("offline_app.window.QFileDialog.getSaveFileName",return_value=(str(path),"")):
            self.window.export_profile(3)
        self.assertTrue(path.is_file())
        with patch("offline_app.window.QFileDialog.getOpenFileName",return_value=(str(path),"")):
            self.window.import_profile(4)
        self.assertEqual(self.window.config.data["profiles"][4]["snapshot"],before.as_dict())
        self.assertEqual(self.window.active_profile,active);self.assertEqual(self.window.state,before)
    def test_firmware_modal_has_about_but_no_update_button(self):
        self.window.about();overlay=self.window.modal_overlay
        texts=[b.text() for b in overlay.findChildren(QPushButton)]
        self.assertIn("À propos",texts);self.assertFalse(any("jour" in text or "update" in text.lower() for text in texts))
        self.assertFalse(self.window.surface.isEnabled());overlay.open_about()
        self.assertTrue(any("Licence" in label.text() for label in self.window.modal_overlay.findChildren(QLabel)))

if __name__=="__main__":unittest.main()
