"""Police OFL embarquée ; jamais de téléchargement dans l'application."""
from PySide6.QtGui import QFontDatabase,QFont
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from .paths import ASSETS
FAMILY="Noto Sans"
_loaded=False
def install_font():
    global _loaded
    if not _loaded:
        if QFontDatabase.addApplicationFont(str(ASSETS/"fonts/NotoSans.ttf"))<0:
            raise RuntimeError("Police locale Noto Sans manquante ou illisible.")
        _loaded=True
    app=QApplication.instance()
    if app:
        app.setFont(QFont(FAMILY,9));app.setStyle("Fusion")
        app.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs,True)
