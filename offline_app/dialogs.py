"""Confirmation lisible ; les octets restent disponibles sur demande."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QPlainTextEdit,QPushButton,QCheckBox,QLineEdit,QDialogButtonBox,QScrollArea
from protocol.remap import differences,encode_sequence,digest
from .catalog import BY_INDEX,describe
from .i18n import tr

class DiffDialog(QDialog):
    def __init__(self,before,after,language,parent=None,*,restoring=False,compatibility=False):
        super().__init__(parent);self.restoring=restoring;self.setWindowTitle(tr('confirm',language));self.resize(760,410)
        self.setWindowFlags(Qt.WindowType.Dialog|Qt.WindowType.FramelessWindowHint)
        french=language=='fr';layout=QVBoxLayout(self);layout.setContentsMargins(24,24,24,24);layout.setSpacing(16)
        intro=('Essai de compatibilité : réécriture IDENTIQUE des quatre tables, 110 ACK et double relecture. Aucune modification de touche.' if compatibility else 'Vérifiez les changements avant de les envoyer au clavier.') if french else ('Compatibility test: IDENTICAL four-table write, 110 ACKs and double readback. No key change.' if compatibility else 'Review the changes before sending them to the keyboard.')
        label=QLabel(intro);label.setWordWrap(True);layout.addWidget(label)
        changes=differences(before,after);lines=[]
        for layer,title in (('default','Couche par défaut' if french else 'Default layer'),('fn','Couche Fn' if french else 'Fn layer')):
            current=[c for c in changes if c['layer']==layer]
            if not current:lines.append(title+(' : aucun changement' if french else ': no change'))
            for change in current:
                name=BY_INDEX.get(change['index'],{}).get('name',str(change['index']))
                lines.append(f"{title} : {name} — {describe(bytes.fromhex(change['before']),language)} → {describe(bytes.fromhex(change['after']),language)}")
        opaque=before.macros==after.macros and before.advanced==after.advanced
        lines.append(('Macros et touches avancées : conservées' if opaque else 'Macros et touches avancées : MODIFIÉES par cette restauration') if french else ('Macros and advanced keys: preserved' if opaque else 'Macros and advanced keys: CHANGED by this restore'))
        self.summary=QLabel('\n'.join(lines));self.summary.setWordWrap(True);self.summary.setTextFormat(Qt.TextFormat.PlainText)
        summary_area=QScrollArea();summary_area.setWidgetResizable(True);summary_area.setWidget(self.summary);summary_area.setMinimumHeight(85);summary_area.setMaximumHeight(220);layout.addWidget(summary_area,1)
        self.details_button=QPushButton('Détails techniques' if french else 'Technical details');self.details_button.setCheckable(True);layout.addWidget(self.details_button)
        technical=[f"{c['layer']} · index {c['index']} : {c['before']} → {c['after']}" for c in changes]
        technical += [f'SHA-256 default: {digest(after.default)}',f'SHA-256 Fn: {digest(after.fn)}','110 OUT :']+[f'{i:03d} : {frame.hex(" ")}' for i,frame in enumerate(encode_sequence(after))]
        self.preview=QPlainTextEdit('\n'.join(technical));self.preview.setReadOnly(True);self.preview.setMinimumHeight(220);self.preview.hide();layout.addWidget(self.preview)
        self.details_button.toggled.connect(self.preview.setVisible)
        self.confirmation=QLineEdit();self.confirmation.setPlaceholderText('OUI');self.confirmation.setMaxLength(3);self.confirmation.setVisible(restoring);layout.addWidget(self.confirmation)
        self.review_check=QCheckBox("J’ai vérifié les changements" if french else 'I have reviewed the changes');self.review_check.setVisible(not restoring);layout.addWidget(self.review_check)
        self.buttons=QDialogButtonBox();caption=tr('send',language) if restoring else ('Tester la compatibilité' if compatibility else 'Appliquer au clavier') if french else ('Test compatibility' if compatibility else 'Apply to keyboard')
        self.send_button=self.buttons.addButton(caption,QDialogButtonBox.ButtonRole.AcceptRole);self.buttons.addButton(tr('cancel',language),QDialogButtonBox.ButtonRole.RejectRole)
        self.send_button.setEnabled(False);self.confirmation.textChanged.connect(self.update_approval);self.review_check.toggled.connect(self.update_approval)
        self.buttons.accepted.connect(self.accept);self.buttons.rejected.connect(self.reject);layout.addWidget(self.buttons)
    @property
    def approved(self):return self.confirmation.text()=='OUI' if self.restoring else self.review_check.isChecked()
    def update_approval(self,*args):self.send_button.setEnabled(self.approved)
