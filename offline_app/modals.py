"""Fenêtres modales intégrées à la surface, fond assombri et aucune mise à jour."""
from PySide6.QtCore import Qt,QEvent
from PySide6.QtWidgets import QWidget,QFrame,QVBoxLayout,QHBoxLayout,QLabel,QPushButton
from .widgets import icon,shadow
from . import VERSION

class FirmwareOverlay(QWidget):
    def __init__(self,window,*,about=False):
        super().__init__(window.centralWidget());self.owner=window;self.setObjectName("modalShade")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground);self.setStyleSheet("QWidget#modalShade {background:rgba(0,0,0,50);}")
        self.setGeometry(self.parentWidget().rect());layout=QVBoxLayout(self);layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card=QFrame();card.setObjectName("firmwareCard");card.setFixedWidth(580)
        dark=window.mode=="dark";card.setStyleSheet(f"QFrame#firmwareCard {{background:{'#20232b' if dark else '#ffffff'};border:1px solid #9aa4af;border-radius:12px;}}")
        shadow(card);content=QVBoxLayout(card);content.setContentsMargins(28,14,28,26);content.setSpacing(16)
        top=QHBoxLayout();top.addStretch();close=QPushButton();close.setObjectName("round");close.setFixedSize(24,24);close.setStyleSheet("border-radius:12px;background:#a0a0a0;border:none;");close.setIcon(icon("close","#ffffff",14));close.clicked.connect(self.dismiss);close.setAccessibleName("Fermer");top.addWidget(close);content.addLayout(top)
        identity=window.service.identity or (window.demo_identity if window.demo else {})
        if about:
            title=QLabel(f"Clavier Boréal {VERSION}");title.setStyleSheet("font-size:18px;font-weight:700;");content.addWidget(title)
            mention=QLabel("Configurateur hors ligne non officiel, compatible Tryhard 65 % (SXZ66KEYHEARGB)");mention.setWordWrap(True);content.addWidget(mention)
            licence=QLabel("Licence du projet : non définie.\nPolice Noto Sans : SIL Open Font License 1.1.\nIcônes Lucide 0.468.0 : ISC / Feather MIT (licence embarquée).\nPython / PySide6 / hidapi : licences de leurs auteurs.");licence.setWordWrap(True);licence.setObjectName("muted");content.addWidget(licence)
        else:
            heading=QLabel(f"Firmware :     Version :{identity.get('firmware_raw','—')}");heading.setAlignment(Qt.AlignmentFlag.AlignCenter);heading.setStyleSheet("font-size:16px;");content.addWidget(heading)
            aux=identity.get("auxiliary_reports",[]);build=aux[0].get("text_prefix","—") if aux else "—"
            details=QLabel(f"{build}    ·    VID/PID 2E3C:C365");details.setAlignment(Qt.AlignmentFlag.AlignCenter);details.setObjectName("muted");content.addWidget(details)
            validated=identity.get('firmware_raw') in window.service.registry.versions
            status=QLabel(('Version validée' if validated else 'Version non vérifiée · écriture bloquée') if window.language=='fr' else ('Validated firmware' if validated else 'Unverified firmware · writes blocked'));status.setAlignment(Qt.AlignmentFlag.AlignCenter);content.addWidget(status)
            if not validated and window.service.state is not None:
                test=QPushButton('Contrôle de compatibilité' if window.language=='fr' else 'Compatibility check');test.clicked.connect(window.compatibility_dialog);content.addWidget(test)
            about_button=QPushButton("À propos" if window.language=="fr" else "About");about_button.setObjectName("black");about_button.setFixedWidth(210);about_button.clicked.connect(self.open_about);content.addWidget(about_button,0,Qt.AlignmentFlag.AlignHCenter)
            theme=QHBoxLayout();theme.addStretch();theme.addWidget(QLabel("Thème" if window.language=="fr" else "Theme"));theme.addWidget(window.theme_box);theme.addStretch();content.addLayout(theme);window.theme_box.show()
        layout.addWidget(card);self.show();self.raise_();self.setFocusPolicy(Qt.FocusPolicy.StrongFocus);self.setFocus()
        window.modal_overlay=self;window.installEventFilter(self);window.surface.setEnabled(False)
    def open_about(self):
        self.dismiss();FirmwareOverlay(self.owner,about=True)
    def dismiss(self):
        self.owner.theme_box.hide();self.owner.theme_box.setParent(self.owner)
        self.owner.surface.setEnabled(True);self.owner.removeEventFilter(self);self.owner.modal_overlay=None;self.hide();self.deleteLater()
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.Resize:self.setGeometry(self.parentWidget().rect())
        return False
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:self.dismiss()
