"""Éditeur de composition locale ; aucun transport ni accès HID."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton
from protocol.combinations import decode_combination,stage_combination
from protocol.remap import is_editable
from .catalog import EDITABLE,assignment_groups,usage_label,combination_label,describe
from .previews import key_grid,separator
from .key_capture import CaptureField

SUPPORTED={u for group in assignment_groups() for name,u in group}

class CombinationEditor(QWidget):
    def __init__(self,window):
        super().__init__();self.owner=window;self.choice_buttons=[];self.sections=[];self.values=();self.editable=False
        row=QHBoxLayout(self);row.setContentsMargins(22,20,18,18);row.setSpacing(20)
        left=QVBoxLayout();left.setContentsMargins(15,0,15,0);left.addStretch()
        self.help=QLabel();self.help.setWordWrap(True);self.help.setMaximumWidth(300);left.addWidget(self.help)
        self.selected_label=QLabel();self.selected_label.setWordWrap(True);left.addWidget(self.selected_label)
        self.assignment=QLabel();self.assignment.setObjectName('currentAssignment');self.assignment.setWordWrap(True);left.addWidget(self.assignment)
        self.chips=QHBoxLayout();self.chips.setSpacing(3);left.addLayout(self.chips)
        self.capture=CaptureField();self.capture.setMinimumWidth(250);self.capture.recorded.connect(self.record);self.capture.unsupported.connect(self.capture_unavailable);left.addWidget(self.capture)
        self.message=QLabel();self.message.setWordWrap(True);self.message.setMaximumWidth(300);left.addWidget(self.message)
        controls=QHBoxLayout();controls.addStretch();self.default_button=QPushButton();self.default_button.setObjectName('small');self.default_button.clicked.connect(window.set_default);controls.addWidget(self.default_button)
        self.apply_button=QPushButton();self.apply_button.setObjectName('small');self.apply_button.clicked.connect(window.apply_dialog);controls.addWidget(self.apply_button);left.addLayout(controls);left.addStretch()
        row.addLayout(left,1);row.addWidget(separator());row.addWidget(key_grid(window,active=True,handler=self.add_usage,buttons=self.choice_buttons,sections=self.sections),3)
        self.retranslate()
    def retranslate(self):
        w=self.owner;fr=w.language=='fr'
        self.help.setText('1. Sélectionnez une touche du clavier.\n2. Composez 1 à 3 éléments dans les grilles ou le champ de saisie.\n3. Appliquer présente les changements à confirmer.' if fr else '1. Select a keyboard key.\n2. Compose 1–3 keys using the grids or capture field.\n3. Apply opens the change review.')
        self.capture.setPlaceholderText('Cliquer ici pour saisir au clavier' if fr else 'Click here to capture keys')
        self.capture.setToolTip('La première touche remplace la composition. Les raccourcis réservés à Windows peuvent être interceptés : utilisez les grilles.' if fr else 'The first key replaces the composition. Windows may intercept system shortcuts; use the grids.')
        self.default_button.setText(w.t('default'))
        for section,key in self.sections:section.setTitle(w.t(key))
    def refresh(self):
        w=self.owner;raw=None;values=()
        if w.height()<820:self.help.setText('1. Sélectionnez une touche.\n2. Composez 1 à 3 éléments.\n3. Appliquez et confirmez.' if w.language=='fr' else '1. Select a key.\n2. Compose 1–3 keys.\n3. Apply and confirm.')
        else:self.retranslate()
        editable=w.state is not None and w.selected in EDITABLE and not w.busy and not w._selected_is_locked() and w.active_page=='combination'
        if w.state is not None and w.selected is not None:
            raw=getattr(w.state,w.layer)[4*w.selected:4*w.selected+4]
            if raw[0]==0x13:
                try:values=decode_combination(raw)
                except ValueError:editable=False
            elif raw[0]==0 and raw[2:]==bytes(2):values=(raw[1],) if raw[1] else ()
            else:editable=False
            if any(u not in SUPPORTED for u in values):editable=False
            self.assignment.setText(describe(raw,w.language))
            self.selected_label.setText(w.selected_label.text())
        else:self.assignment.setText(w.t('none'));self.selected_label.setText('')
        self.values=values;self.editable=editable
        self.capture.setEnabled(editable);self.default_button.setEnabled(editable)
        self.capture.setText(combination_label(raw,w.language) if raw and raw[0]==0x13 and self.capture.hasFocus() else '')
        self.apply_button.setText(w.apply_button.text());self.apply_button.setEnabled(w.apply_button.isEnabled())
        for button,usage in self.choice_buttons:button.setEnabled(editable);button.setChecked(usage in values)
        # Masquer les anciens boutons avant leur suppression différée par Qt.
        if getattr(self,'_chip_values',None)!=values or getattr(self,'_chip_language',None)!=w.language:
            while self.chips.count():
                item=self.chips.takeAt(0)
                if item.widget():item.widget().hide();item.widget().deleteLater()
            for i,usage in enumerate(values):
                button=QPushButton(usage_label(usage,w.language)+' ×');button.setObjectName('comboChip');button.setToolTip('Retirer' if w.language=='fr' else 'Remove');button.clicked.connect(lambda checked=False,index=i:self.remove(index));self.chips.addWidget(button)
            self._chip_values=values;self._chip_language=w.language
        for i in range(self.chips.count()):self.chips.itemAt(i).widget().setEnabled(editable)
    def fail(self,fr,en=None):self.message.setText(fr if self.owner.language=='fr' else en or fr)
    def capture_unavailable(self):self.fail('Touche non reconnue ; utilisez la grille.','Unrecognized key; use the grid.')
    def add_usage(self,usage,*,replace=False):
        if not self.editable:return
        if usage not in SUPPORTED:self.capture_unavailable();return
        values=() if replace else self.values
        try:
            self.owner.state=stage_combination(self.owner.state,self.owner.layer,self.owner.selected,values+(usage,),EDITABLE)
        except ValueError as exc:self.owner.refresh();self.fail(str(exc));return
        self.message.clear();self.owner.refresh()
    def record(self,usage,first):self.add_usage(usage,replace=first)
    def remove(self,index):
        if not self.editable or index not in range(len(self.values)):return
        values=self.values[:index]+self.values[index+1:]
        if not values:self.owner.set_default();return
        self.owner.state=stage_combination(self.owner.state,self.owner.layer,self.owner.selected,values,EDITABLE);self.message.clear();self.owner.refresh()
