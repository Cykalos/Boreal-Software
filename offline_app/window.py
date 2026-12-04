"""Fenêtre de configuration : aucune action matérielle implicite pendant l'édition."""
from dataclasses import replace
import json
from pathlib import Path
from PySide6.QtCore import Qt, QObject, QThread, Signal, Slot,QEvent
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QVBoxLayout,QLabel,QPushButton,QDialog,QPlainTextEdit,
    QLineEdit,QDialogButtonBox,QFileDialog,QMessageBox,QInputDialog,QMenu)
from protocol.remap import Snapshot,assign,differences,is_editable,encode_sequence,digest,validate_remapping
from .paths import ASSETS,APP_ROOT,DATA_ROOT
from .storage import ConfigStore,load_snapshot
from .service import KeyboardService
from .catalog import BY_INDEX,EDITABLE,assignment_groups,describe
from .keyboard import KeyboardView
from .theme import stylesheet
from .i18n import tr
from . import VERSION
from .fonts import install_font
from .chrome import FramelessWindow
from .tooltip import mapping_text
from .modals import FirmwareOverlay
from .ui_reads import collect_fn_bitmap
from .dialogs import DiffDialog
from .compatibility import FirmwareRegistry
from .operation import ObservedTransport
from .presence import PresenceController
import time

APP_NAME="Clavier Boréal"
DISCLAIMER="Configurateur hors ligne non officiel, compatible Tryhard 65 % (SXZ66KEYHEARGB)"

class Job(QObject):
    success=Signal(str,object)
    failure=Signal(str,str)
    progress=Signal(str)
    finished=Signal()
    def __init__(self,callback,token): super().__init__(); self.callback=callback; self.token=token
    @Slot()
    def run(self):
        try: self.success.emit(self.token,self.callback(self.progress.emit))
        except Exception as exc: self.failure.emit(self.token,str(exc))
        finally: self.finished.emit()

class MainWindow(FramelessWindow):
    def __init__(self,*,root=DATA_ROOT,demo=False):
        super().__init__(); install_font(); self.root=Path(root); self.config=ConfigStore(self.root)
        self.language=self.config.data["language"]; self.mode=self.config.data["theme"]
        self.demo=demo; self.busy=False; self.state=None; self.baseline=None; self.layer="default"; self.selected=None
        self.connection_error=False
        self.operation_kind='idle';self.operation_started=0;self.last_duration=0;self._job_modes={}
        self.fn_reserved=None;self.fn_warning=""
        if demo:
            from protocol.codec import decode_fn_state
            fixture=json.loads((ASSETS/"demo_fn_bitmap.json").read_text(encoding="utf-8"))
            self.fn_reserved=frozenset(decode_fn_state(bytes.fromhex(fixture["wire_hex"])[1:])["indices"])
        self.demo_identity={"product":"SXZ66KEYHEARGB","firmware_raw":"V3.17.03","auxiliary_reports":[{"text_prefix":"Oct 27 2025,16:53:31"}]}
        self.service=KeyboardService(self.root,registry=FirmwareRegistry(self.root,self.config),transport_factory=ObservedTransport); self.active_profile=self.config.data["selected_profile"]
        self.thread=None; self.worker=None; self._jobs=[]; self._text=[]; self._job_handlers={}; self._next_job=0
        self.setWindowTitle(f"{APP_NAME} — {DISCLAIMER}")
        self.setWindowIcon(QIcon(str(ASSETS/"boreal.ico"))); self.resize(1440,940); self.setMinimumSize(1000,640)
        self._build()
        self.presence=PresenceController(self)
        from PySide6.QtWidgets import QApplication
        QApplication.instance().installEventFilter(self)
        if demo:
            self.state=Snapshot.from_dict(json.loads((ASSETS/"demo_snapshot.json").read_text(encoding="utf-8")))
            self.baseline=self.state
        self.retranslate(); self.refresh()

    def t(self,key): return tr(key,self.language)
    def label(self,key,*,muted=False):
        label=QLabel(); self._text.append((label,key))
        if muted: label.setObjectName("muted")
        return label
    def button(self,key,handler=None):
        button=QPushButton(); self._text.append((button,key))
        if handler: button.clicked.connect(handler)
        return button

    def _build(self):
        from .layout import build_layout
        from .tooltip import KeyBubble
        build_layout(self)
        self.key_bubble=KeyBubble(self.centralWidget())
        self.keyboard.bubble=self.key_bubble

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"instructions"):self.adapt_layout()

    def adapt_layout(self):
        compact=self.height()<820
        self.instructions.setText(self.t("instructions_compact" if compact else "instructions"))
        self.instructions.setMinimumHeight(0)
        self.instructions.setMinimumHeight(self.instructions.heightForWidth(245))
        self.keyboard.setFixedSize(740 if compact else 860,250 if compact else 310)
        self.main_layout.setContentsMargins(14,10 if compact else 16,14,12)
        self.board_layout.setContentsMargins(0,8 if compact else 18,0,6)
        self.editor_body.setContentsMargins(16,10 if compact else 20,14,12)

    def retranslate(self):
        for widget,key in self._text:widget.setText(self.t(key))
        for i,key in enumerate(("assign","combination","macro","advanced")):
            self.tabs.setTabText(i,self.t(key))
        self.layer_buttons[0].setText("Couche par\ndéfaut" if self.language=="fr" else "Default\nlayer")
        self.welcome_title.setText("Bienvenue, connectez votre clavier" if self.language=="fr" else "Welcome, connect your keyboard")
        self.welcome_steps.language=self.language;self.welcome_steps.update()
        self.theme_box.setItemText(0,self.t("light"));self.theme_box.setItemText(1,self.t("dark"))
        self.about_button.setToolTip(self.t("about"));self.about_button.setAccessibleName(self.t("about"))
        for section,key in self.key_sections:section.setTitle(self.t(key))
        self.combo_editor.retranslate()
        self.setStyleSheet(stylesheet(self.mode))
        self._update_page_header()
        self.refresh()

    def show_page(self,page):
        self.selected=None
        self.reset_combo_capture()
        if page=="connection":
            self.screens.setCurrentIndex(0);return
        if page=="fn":self.layer="fn";page="assign"
        if page not in self.page_indexes:raise ValueError("Page inconnue.")
        self.active_page=page;self.screens.setCurrentIndex(1)
        self.page_stack.setCurrentIndex(self.page_indexes[page]);self._update_page_header();self.refresh()

    def tab_changed(self,index):
        self.show_page(("assign","combination","macro","advanced")[index])

    def feature_tab_changed(self,index):
        if self.active_page in ("actuation","polling","calibration"):
            self.show_page(("actuation","polling","calibration")[index])

    def _update_page_header(self):
        from .widgets import Switch,icon,SiteTabs
        mapping=self.active_page in ("assign","combination","macro","advanced")
        self.tabs.setVisible(mapping);self.feature_header_stack.setVisible(not mapping)
        if mapping:
            self.tabs.blockSignals(True);self.tabs.setCurrentIndex(("assign","combination","macro","advanced").index(self.active_page));self.tabs.blockSignals(False)
        else:
            if self.active_page not in self.feature_headers:
                header=SiteTabs();header.blockSignals(True)
                if self.active_page in ("actuation","polling","calibration"):
                    names=("Course","Fréquence d’interrogation","Calibration") if self.language=="fr" else ("Travel","Polling rate","Calibration")
                    for name,picture in zip(names,("grid","chart","calibration")):
                        index=header.addTab(name);header.setTabIcon(index,picture)
                    header.setCurrentIndex(("actuation","polling","calibration").index(self.active_page))
                else:
                    title={"lighting":("Lumière du Clavier","Keyboard lighting"),"socd":("Commutateur","Switch"),"other":("Autre","Other")}[self.active_page]
                    header.addTab(title[self.language=="en"])
                    if self.active_page in ("lighting","socd"):
                        caption="Alimentation" if self.active_page=="lighting" else "Raccourci : Fn + R-Shift"
                        power=QLabel(caption);power.setEnabled(False)
                        toggle=Switch(self.active_page=="lighting");toggle.setEnabled(False)
                        header.row.insertWidget(1,power);header.row.insertWidget(2,toggle)
                header.blockSignals(False);header.currentChanged.connect(self.feature_tab_changed)
                self.feature_headers[self.active_page]=header;self.feature_header_stack.addWidget(header)
            self.feature_header=self.feature_headers[self.active_page]
            if self.active_page in ("actuation","polling","calibration"):
                self.feature_header.blockSignals(True)
                self.feature_header.setCurrentIndex(("actuation","polling","calibration").index(self.active_page))
                self.feature_header.blockSignals(False)
            self.feature_header_stack.setCurrentWidget(self.feature_header)
        self.soon_label.setText("" if self.active_page in ('assign','combination') else ("Bientôt disponible" if self.language=="fr" else "Coming soon"))
        self.soon_label.setVisible(self.active_page not in ('assign','combination'))
        active_menu="mapping" if mapping else "actuation" if self.active_page in ("actuation","polling","calibration") else self.active_page
        for name,button in self.menu_buttons.items():button.setChecked(name==active_menu)

    def profile_menu(self,index):
        menu=QMenu(self)
        menu.addAction(self.t("save_profile"),lambda:self._save_profile_to(index))
        menu.addAction(self.t("import"),lambda:self.import_profile(index))
        menu.addAction(self.t("export"),lambda:self.export_profile(index))
        menu.addSeparator();menu.addAction(self.t("rename"),lambda:self.rename_profile(index))
        menu.addAction(self.t("restore"),self.restore_dialog)
        menu.exec(self.profile_buttons[index].mapToGlobal(self.profile_buttons[index].rect().bottomRight()))

    def _save_profile_to(self,index):
        if self.state is None:self.error(self.t("not_connected"));return
        self.config.save_profile(index,self.state);self.status.setText(self.t("local_saved"))

    def _selected_is_locked(self):
        if self.selected==120 and self.layer=="default":return True
        return self.layer=="fn" and self.fn_reserved is not None and self.selected in self.fn_reserved

    def _show_progress(self,message):
        self.status.setText(message);self.welcome_status.setText(message)
        self.progress_caption.setText(message)
        if message.startswith('Envoi ') and '/' in message:
            try:self.progress.setValue(int(message.split()[1].split('/')[0]))
            except ValueError:pass
        self.welcome_steps.stage=1;self.welcome_steps.update()

    def _connect_snapshot(self,progress):
        self.service.progress=progress
        state=self.service.connect()
        progress("Lecture du bitmap Fn (0E)…" if self.language=="fr" else "Reading Fn bitmap (0E)…")
        try:
            result=collect_fn_bitmap(self.service)
            self.service.fn_structure_verified=result['status']=='verified_fn_bitmap'
            self.fn_reserved=frozenset(result["indices"])
            self.fn_warning="" if not result["warning"] else ("Bitmap Fn indisponible : aucune touche Fn grisée." if self.language=="fr" else "Fn bitmap unavailable: no Fn keys grayed out.")
        except Exception as exc:
            self.service.fn_structure_verified=False
            self.fn_reserved=frozenset()
            self.fn_warning="Bitmap Fn indisponible : "+str(exc)
        return state

    def refresh(self):
        self.adapt_layout()
        self.fn_warning_label.setText(self.fn_warning);self.fn_warning_label.setVisible(bool(self.fn_warning))
        if self.connection_error:
            connection="error"; text=self.t("connection_error")
        elif self.service.state is not None:
            connection="connected"; text=self.t("connection_connected")+" · "+(self.service.identity or {}).get("firmware_raw","—")
        else:
            connection="disconnected"; text=self.t("connection_disconnected")
        self.connection_status.setText(text)
        if self.connection_status.property("state")!=connection:
            self.connection_status.setProperty("state",connection)
            self.connection_status.style().unpolish(self.connection_status)
            self.connection_status.style().polish(self.connection_status)
        for i,b in enumerate(self.profile_buttons):
            name=self.config.data["profiles"][i]["name"]
            if self.language=="en" and name==("Par défaut" if i==0 else f"Profil {i}"):
                name="Default" if i==0 else f"Profile {i}"
            if name in ("Par défaut","Default"):name="Profil Par défaut" if self.language=="fr" else "Default profile"
            b.setText(name); b.setChecked(i==self.active_profile)
        for i,b in enumerate(self.layer_buttons): b.setChecked(("default","fn")[i]==self.layer)
        self.keyboard.state,self.keyboard.baseline=self.state,self.baseline
        self.keyboard.layer,self.keyboard.active,self.keyboard.mode,self.keyboard.language=self.layer,self.selected,self.mode,self.language; self.keyboard.update()
        self.keyboard.locked_indices=(self.fn_reserved or frozenset()) if self.layer=="fn" else frozenset({120})
        self.keyboard.allow_selection=self.active_page in ('assign','combination')
        self.keyboard.show_actuation=self.active_page=="actuation"
        self.keyboard.show_remappings=self.active_page in ("assign","combination","macro","advanced")
        editable=False
        if self.state is not None and self.selected is not None:
            raw=getattr(self.state,self.layer)[4*self.selected:4*self.selected+4]
            editable=is_editable(raw) and self.selected in EDITABLE and not self.busy and not self._selected_is_locked() and self.active_page=="assign"
            self.selected_label.setText(f"{BY_INDEX[self.selected]['name']}  ·  {self.selected}")
            self.mapping_label.setText(describe(raw,self.language)+"\n"+raw.hex(" ").upper())
            self.lock_label.setText("" if is_editable(raw) and self.selected in EDITABLE else self.t("unknown"))
            original=getattr(self.baseline or self.state,self.layer)[4*self.selected:4*self.selected+4]
            self.current_assignment.setText(mapping_text(original,self.selected,self.language)[1])
            self.new_assignment.setText(mapping_text(raw,self.selected,self.language)[1] if raw!=original else "")
            self.new_assignment.setPlaceholderText("Nouvelle affectation" if self.language=="fr" else "New assignment")
            if self._selected_is_locked():self.lock_label.setText("Réservée au firmware Fn" if self.language=="fr" else "Reserved for firmware Fn")
        else:
            raw=None; self.selected_label.setText(self.t("none")); self.mapping_label.setText("—"); self.lock_label.setText("")
            self.current_assignment.setText("Aucune" if self.language=="fr" else "None");self.new_assignment.clear()
        self.mapping_label.setVisible(raw is not None and not is_editable(raw))
        self.lock_label.setVisible(bool(self.lock_label.text()))
        for b,u in self.choice_buttons:
            b.setEnabled(editable); b.setChecked(raw==bytes([0,u,0,0]))
        changes=differences(self.baseline,self.state) if self.baseline is not None and self.state is not None else []
        self.pending.setText(f"{len(changes)} {self.t('dirty')}" if changes else " ")
        self.apply_button.setText(f"{self.t('apply')} ({len(changes)})")
        self.default_button.setEnabled(editable)
        self.apply_button.setEnabled(bool(changes) and not self.busy and not self.demo and self.service.state is not None and not self.service.uncertain and self.service.firmware_validated)
        self.restore_button.setEnabled(not self.demo and not self.busy)
        self.connect_button.setEnabled(not self.busy)
        self.connect_button.setText(self.t("connect"))
        self.refresh_button.setEnabled(not self.busy and not self.demo and self.service.state is not None)
        self.progress.setVisible(self.busy)
        self.progress_caption.setVisible(self.busy)
        self.combo_editor.refresh()

    def change_language(self,index):
        self.language="en" if index else "fr"; self.config.data["language"]=self.language; self.config.save()
        from .previews import make_preview
        names=("macro","advanced","lighting","actuation","polling","calibration","socd","other")
        old_pages={name:self.page_stack.widget(self.page_indexes[name]) for name in names}
        self.preview_controls=[]
        for header in self.feature_headers.values():header.hide();self.feature_header_stack.removeWidget(header);header.deleteLater()
        self.feature_headers={}
        for widget in old_pages.values():widget.hide();self.page_stack.removeWidget(widget);widget.deleteLater()
        for name in names:self.page_indexes[name]=self.page_stack.addWidget(make_preview(self,name))
        self.show_page(self.active_page);self.retranslate()
    def change_theme(self,index):
        self.mode=("light","dark","sakura")[index]; self.config.data["theme"]=self.mode; self.config.save(); self.retranslate()
    def reset_combo_capture(self):
        if hasattr(self,'combo_editor'):
            self.combo_editor.message.clear();self.combo_editor.capture.first=True;self.combo_editor.capture.held.clear()
    def select_layer(self,layer): self.layer=layer; self.selected=None;self.reset_combo_capture(); self.refresh()
    def select_key(self,index): self.selected=None if self.selected==index or index<0 else index;self.reset_combo_capture(); self.refresh()
    def clear_selection(self):
        if self.selected is not None:self.selected=None;self.reset_combo_capture();self.refresh()
    def assign_usage(self,usage):
        if self.active_page=='combination':self.combo_editor.add_usage(usage);return
        if self._selected_is_locked() or self.active_page not in ('assign','combination'):return
        if self.state is not None and self.selected is not None:
            try: self.state=assign(self.state,self.layer,self.selected,bytes([0,usage,0,0]),EDITABLE)
            except Exception as exc: self.error(str(exc)); return
        self.refresh()
    def set_default(self):
        if self._selected_is_locked() or self.active_page not in ('assign','combination'):return
        if self.state is not None and self.selected is not None:
            try: self.state=assign(self.state,self.layer,self.selected,bytes(4),EDITABLE)
            except Exception as exc: self.error(str(exc)); return
        self.refresh()

    def discard_ok(self):
        if self.state is not None and self.baseline is not None and self.state!=self.baseline:
            return QMessageBox.question(self,APP_NAME,self.t("unsaved"))==QMessageBox.StandardButton.Yes
        return True

    def select_profile(self,index):
        if self.busy or not self.discard_ok(): self.refresh(); return
        self.active_profile=index; self.config.data["selected_profile"]=index; self.config.save()
        saved=self.config.data["profiles"][index]["snapshot"]
        if saved is not None:
            loaded=Snapshot.from_dict(saved)
            self.state=replace(self.service.state,default=loaded.default,fn=loaded.fn) if self.service.state is not None else loaded
            self.status.setText(self.t("profile_loaded"))
        else:
            self.state=self.service.state if self.service.state is not None else self.baseline
        self.refresh()
    def rename_profile(self,index):
        name,ok=QInputDialog.getText(self,self.t("rename"),self.t("profiles"),text=self.config.data["profiles"][index]["name"])
        if ok and name.strip(): self.config.data["profiles"][index]["name"]=name.strip()[:60]; self.config.save(); self.refresh()
    def save_profile(self):
        if self.state is None: self.error(self.t("not_connected")); return
        self.config.save_profile(self.active_profile,self.state); self.status.setText(self.t("local_saved"))
    def import_profile(self,index=None):
        index=self.active_profile if index is None else index
        if self.busy or (index==self.active_profile and not self.discard_ok()): return
        path,_=QFileDialog.getOpenFileName(self,self.t("import"),str(self.root),"JSON (*.json)")
        if not path:return
        try:
            loaded=self.config.import_profile(index,path)
            if index==self.active_profile:
                self.state=replace(self.service.state,default=loaded.default,fn=loaded.fn) if self.service.state is not None else loaded
            self.status.setText(self.t("profile_loaded")); self.refresh()
        except Exception as exc:self.error(str(exc))
    def export_profile(self,index=None):
        index=self.active_profile if index is None else index
        if self.state is None and self.config.data["profiles"][index]["snapshot"] is None:self.error(self.t("not_connected"));return
        path,_=QFileDialog.getSaveFileName(self,self.t("export"),str(self.root/"profil-boreal.json"),"JSON (*.json)")
        if not path:return
        try:
            if index==self.active_profile and self.state is not None:self.config.save_profile(index,self.state)
            self.config.export_profile(index,path)
        except Exception as exc:self.error(str(exc))

    def run_job(self,callback,success,*,kind='read'):
        if self.busy:return
        self.busy=True;self.operation_kind=kind;self.operation_started=time.monotonic();self.progress.setValue(0);self.surface.setEnabled(False); self.refresh()
        self._next_job+=1; token=str(self._next_job)
        thread=QThread(self); worker=Job(callback,token); worker.moveToThread(thread)
        self._jobs.append((thread,worker)); self.thread,self.worker=thread,worker
        self._job_handlers[token]=success
        self._job_modes[token]=kind
        worker.progress.connect(self._show_progress)
        # Des slots QObject explicites garantissent le retour sur le thread GUI.
        worker.success.connect(self._job_succeeded); worker.failure.connect(self._job_failed)
        worker.finished.connect(thread.quit); worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._thread_finished)
        thread.finished.connect(thread.deleteLater); thread.started.connect(worker.run); thread.start()

    @Slot(str,object)
    def _job_succeeded(self,token,result):
        handler=self._job_handlers.pop(token)
        self._job_modes.pop(token,None);self.last_duration=time.monotonic()-self.operation_started
        self.busy=False;self.operation_kind='idle';self.surface.setEnabled(True); self.connection_error=False; handler(result); self.refresh()
        if self.presence.missing:self.service.state=None;self.refresh()

    @Slot(str,str)
    def _job_failed(self,token,message):
        self._job_handlers.pop(token,None)
        kind=self._job_modes.pop(token,'read');self.busy=False;self.operation_kind='idle';self.surface.setEnabled(True)
        if kind=='reconnect':self.presence.failed(message);self.refresh();return
        if kind=='autoconnect':self.service.state=None;self.welcome_steps.stage=0;self.welcome_steps.update();self.presence.auto_failed(message);self.refresh();return
        try:missing=self.presence.active and not self.presence.present()
        except Exception:missing=True
        if missing:
            if self.service.uncertain:self.presence.pending_restore=self.service.last_backup
            self.presence.detached();self.status.setText(message);return
        self.refresh(); self.error(message)
        if self.service.uncertain and self.service.last_backup is not None:
            backup=self.service.last_backup
            if QMessageBox.question(self,self.t("restore"),self.t("restore_offer"))==QMessageBox.StandardButton.Yes:
                self.restore_path(backup)

    @Slot()
    def _thread_finished(self):
        thread=self.sender()
        self._jobs[:]=[(t,w) for t,w in self._jobs if t!=thread]

    def connect_device(self,auto=False):
        if self.demo:
            self.welcome_steps.stage=2;self.welcome_steps.update();self.screens.setCurrentIndex(1)
            self.welcome_status.setText("Démonstration locale, aucun HID" if self.language=="fr" else "Local demo, no HID")
            return
        if not self.discard_ok():return
        self.fn_reserved=None;self.welcome_steps.stage=0;self.welcome_steps.update()
        def callback(progress): return self._connect_snapshot(progress)
        def connected(state):
            self.state=self.baseline=state; self.status.setText(self.t("connected")+f" · {self.service.identity['firmware_raw']}")
            self.welcome_steps.stage=2;self.welcome_steps.update();self.screens.setCurrentIndex(1)
            self.presence.connected();self.disconnect_banner.hide()
        self.run_job(callback,connected,kind='autoconnect' if auto else 'read')

    def apply_dialog(self):
        if self.demo or self.busy or self.service.state is None or self.state is None or self.active_page not in ('assign','combination') or not self.service.firmware_validated:return
        target=self.state; before=self.service.state
        try: validate_remapping(before,target,EDITABLE)
        except Exception as exc:self.error(str(exc));return
        for change in differences(before,target):
            if change["layer"]=="fn" and self.fn_reserved is not None and change["index"] in self.fn_reserved:
                self.error("Modification Fn réservée ou bitmap non vérifié.");return
        if before==target:self.status.setText(self.t("no_changes"));return
        dialog=DiffDialog(before,target,self.language,self)
        if dialog.exec()!=QDialog.DialogCode.Accepted or not dialog.approved:return
        def callback(progress):self.service.progress=progress;return self.service.apply(target,"OUI",confirmation_method='review_checkbox')
        def applied(state):
            self.state=self.baseline=state;self.progress.setValue(110);self.progress_caption.setText('Terminé')
            self.status.setText(('Appliqué et vérifié' if self.language=='fr' else 'Applied and verified')+f' · {self.last_duration:.1f} s')
        self.run_job(callback,applied,kind='apply')

    def compatibility_dialog(self):
        if self.busy or self.demo or self.service.state is None:return
        if self.service.firmware_validated:return
        if not self.service.fn_structure_verified:self.error('Structure 0E non vérifiée : contrôle impossible sans bitmap valide.');return
        if self.modal_overlay is not None:self.modal_overlay.dismiss()
        state=self.service.state;dialog=DiffDialog(state,state,self.language,self,compatibility=True)
        if dialog.exec()!=QDialog.DialogCode.Accepted or not dialog.approved:return
        def callback(progress):self.service.progress=progress;return self.service.compatibility_test('COMPATIBILITE')
        def validated(result):
            self.state=self.baseline=result;self.status.setText('Compatibilité validée localement · '+self.service.identity['firmware_raw']);self.refresh()
        self.run_job(callback,validated,kind='compatibility')

    def restore_dialog(self):
        if self.busy or self.demo:return
        path,_=QFileDialog.getOpenFileName(self,self.t("restore"),str(self.root/"backups"),"JSON (*.json)")
        if path:self.restore_path(path)
    def restore_path(self,path):
        try:target=load_snapshot(path)
        except Exception as exc:self.error(str(exc));return
        # Toujours relire avant de présenter le diff de restauration, notamment après échec.
        def callback(progress):return self._connect_snapshot(progress)
        def read_current(state):
            self.state=self.baseline=state; self.refresh()
            self.screens.setCurrentIndex(1)
            dialog=DiffDialog(state,target,self.language,self,restoring=True)
            if dialog.exec()!=QDialog.DialogCode.Accepted or dialog.confirmation.text()!="OUI":return
            def restore_callback(progress):self.service.progress=progress;return self.service.apply(target,"OUI",restore=True)
            def restored(actual):self.state=self.baseline=actual;self.status.setText(self.t("restored"))
            self.run_job(restore_callback,restored,kind='restore')
        self.run_job(callback,read_current)

    def error(self,message):
        self.connection_error=True; self.refresh()
        self.status.setText(message)
        QMessageBox.critical(self,self.t("error"),message+(f"\n\nJSON : {self.service.last_journal}" if self.service.last_journal else ""))

    def about(self):
        if self.modal_overlay is not None:self.modal_overlay.dismiss()
        FirmwareOverlay(self)

    def eventFilter(self,obj,event):
        from PySide6.QtWidgets import QWidget,QFrame
        from shiboken6 import isValid
        if event.type() not in (QEvent.Type.KeyPress,QEvent.Type.MouseButtonPress):return False
        if hasattr(self,'combo_editor') and obj is self.combo_editor.capture:return False
        if isValid(self) and isValid(obj) and isinstance(obj,QWidget) and obj.window()==self and self.modal_overlay is None:
            if event.type()==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Escape:self.clear_selection()
            elif event.type()==QEvent.Type.MouseButtonPress and type(obj) in (QWidget,QFrame,QLabel):self.clear_selection()
        return False

    def closeEvent(self,event):
        if self.busy or any(t.isRunning() for t,w in self._jobs):
            event.ignore();QMessageBox.information(self,APP_NAME,self.t("close_busy"));return
        if not self.discard_ok():event.ignore();return
        from PySide6.QtWidgets import QApplication
        QApplication.instance().removeEventFilter(self);QApplication.instance().removeEventFilter(self.centralWidget());self.presence.timer.stop()
        event.accept()
