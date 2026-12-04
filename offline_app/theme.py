"""Palette du site adaptée à Qt ; aucun contrôle au style Windows."""
import json,re
from .paths import ASSETS
TOKENS=json.loads((ASSETS/"theme_tokens.json").read_text(encoding="utf-8"))
THEMES=json.loads((ASSETS/"themes.json").read_text(encoding="utf-8"))
def rgb(value):
    if value.startswith("#"):return value
    return "#"+"".join(f"{int(float(x)):02x}" for x in re.findall(r"[\d.]+",value)[:3])
def palette(mode):
    base=dict(TOKENS["baseDark" if mode=="dark" else "baseLight"])
    if mode=="light":base.update(TOKENS["tryhard"])
    colors={"bg":rgb(base["bgColor4"]),"panel":rgb(base["bgColor2"]),"sidebar":rgb(base["bgColor3"]),
      "board":rgb(base["bgColor5"]),"border":rgb(base["keyBorderColor"]),"text":rgb(base["fontColor"]),
      "muted":"#a2a8b1" if mode=="dark" else "#a4a8ad","legend":"#b1b3b3",
      "key":"#2c3038" if mode=="dark" else "#ffffff","disabled_key":"#25282e" if mode=="dark" else "#f5f6f7",
      "accent":"#eeeeee" if mode=="dark" else "#000000","selected":"#ffffff" if mode=="dark" else "#000000",
      "selected_text":"#121317" if mode=="dark" else "#ffffff",
      "status_ok":"#4ade80" if mode=="dark" else "#16803d","status_error":"#fb7185" if mode=="dark" else "#c92535"}
    colors.update(THEMES[mode]['ui']);colors.update(THEMES[mode]['keyboard']);return colors
def stylesheet(mode):
    p=palette(mode);gradient="#45494f" if mode=="dark" else "#c9c9c9"
    decoration=f"background-image:url('{(ASSETS/'sakura-pattern.svg').as_posix()}');background-position:bottom;background-repeat:no-repeat;" if mode=='sakura' else ''
    return f"""
    QWidget {{font-family:'Noto Sans';font-size:12px;color:{p['text']};}}
    QMainWindow {{background:transparent;}}
    QDialog {{background:{p['panel']};border:1px solid {p['border']};border-radius:8px;}}
    QFrame#windowSurface {{background:{p['bg']};border-radius:8px;}}
    QWidget#titleBar {{background:{p['bg']};border-top-left-radius:8px;border-top-right-radius:8px;}}
    QLabel#windowName {{font-size:10px;color:{p['muted']};}}
    QWidget#workspace,QWidget#welcome,QWidget#content {{background:{p['bg']};}}
    QFrame#sidebar {{background:{p['sidebar']};border-right:1px solid {p['border']};{decoration}}}
    QFrame#keyboardStage {{border:none;{decoration}}}
    QLabel#title {{background:{p['sidebar']};border-radius:10px;padding:6px 30px;font-size:16px;font-weight:700;}}
    QLabel#muted {{color:{p['muted']};}}
    QLabel#connectionStatus {{color:{p['muted']};font-size:10px;}}
    QLabel#connectionStatus[state="connected"] {{color:{p['status_ok']};}}
    QLabel#connectionStatus[state="error"] {{color:{p['status_error']};}}
    QLabel#soon {{color:{p['muted']};font-size:10px;padding:2px 8px;}}
    QLabel#selection {{font-weight:600;font-size:13px;}}
    QPushButton {{background:{p['sidebar']};border:1px solid {p['border']};border-radius:5px;padding:5px 9px;outline:none;}}
    QPushButton:hover {{background:{p['border']};}}
    QPushButton#tab:hover,QPushButton#profile:hover,QPushButton#pencil:hover,QPushButton#round:hover,QPushButton#keychoice:hover,QPushButton#sectionToggle:hover,QPushButton#menu:hover {{background:{p['hover']};color:{p['text']};}}
    QPushButton#primary:hover,QPushButton#black:hover,QPushButton#layer:checked:hover {{background:{p['accent']};color:{p['selected_text']};border:1px solid {p['muted']};}}
    QCheckBox {{spacing:9px;}} QCheckBox::indicator {{width:16px;height:16px;border:1px solid {p['muted']};border-radius:3px;background:{p['key']};}}
    QCheckBox::indicator:checked {{background:{p['selected']};border:3px solid {p['border']};}}
    QLabel#disconnectBanner {{background:{p['status_error']};color:#ffffff;padding:7px;border-radius:4px;}}
    QPushButton:disabled {{color:{p['muted']};border-color:{p['border']};}}
    QPushButton#primary,QPushButton#black {{background:{p['selected']};color:{p['selected_text']};border:none;border-radius:8px;}}
    QPushButton#primary:disabled {{background:{p['border']};color:{p['muted']};}}
    QPushButton#small {{padding:3px 6px;background:{p['selected'] if mode=='sakura' else '#a4a4a4'};color:{p['selected_text'] if mode=='sakura' else 'white'};border:none;font-size:11px;}}
    QPushButton#small:disabled {{background:{p['border']};color:{p['muted']};}}
    QPushButton#profile {{text-align:left;color:{p['muted']};padding:8px 8px 8px 24px;border:none;border-radius:0;}}
    QPushButton#profile:checked {{font-weight:700;color:{p['text']};border-right:2px solid {p['accent']};background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {p['sidebar']},stop:1 {gradient});}}
    QPushButton#menu {{text-align:left;color:{p['muted']};font-weight:700;padding:10px 10px;border:none;border-radius:0;}}
    QPushButton#menu:checked {{color:{p['text']};border-right:2px solid {p['accent']};background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {p['sidebar']},stop:1 {gradient});}}
    QPushButton#pencil,QPushButton#chromeButton {{background:transparent;border:none;padding:0;}}
    QPushButton#chromeButton:hover {{background:{p['sidebar']};border-radius:4px;}}
    QPushButton#round {{background:{p['sidebar']};border:none;border-radius:16px;padding:5px;}}
    QPushButton#layer {{border:none;border-radius:6px;font-size:11px;padding:3px 8px;}}
    QPushButton#layer:checked {{background:{p['selected']};color:{p['selected_text']};}}
    QPushButton#keychoice {{padding:0;background:{p['sidebar']};border:1px solid {p['border']};border-radius:3px;font-size:10px;}}
    QPushButton#keychoice:checked {{background:{p['selected']};color:{p['selected_text']};}}
    QPushButton#sectionToggle {{background:transparent;border:none;text-align:left;padding:2px 0;font-size:13px;}}
    QWidget#tabs {{background:{p['border']};border-top-left-radius:8px;border-top-right-radius:8px;}}
    QPushButton#tab {{background:transparent;border:none;border-radius:0;padding:9px 18px;color:{p['muted']};}}
    QPushButton#tab:checked {{background:{p['panel']};color:{p['text']};border-top-left-radius:7px;border-top-right-radius:7px;}}
    QFrame#editor {{background:{p['panel']};border:none;border-radius:9px;}}
    QFrame#separator {{background:{p['border']};border:none;}}
    QLabel#currentAssignment {{background:{p['selected']};color:{p['selected_text']};border-radius:3px;padding:7px 5px;font-weight:700;font-size:11px;}}
    QLineEdit#newAssignment {{background:{p['border']};border:1px solid {p['muted']};border-radius:4px;padding:6px;}}
    QPushButton#dropdown {{background:{p['key']};border:none;border-radius:3px;padding:3px 5px;font-size:10px;}}
    QFrame#dropdownPopup {{background:{p['key']};border:1px solid {p['border']};border-radius:6px;}}
    QPushButton#dropdownItem {{background:transparent;border:none;text-align:left;padding:6px 10px;}}
    QPushButton#dropdownItem:hover {{background:{p['sidebar']};}}
    QScrollArea,QScrollArea>QWidget>QWidget {{background:transparent;border:none;}}
    QScrollBar:vertical {{background:transparent;width:4px;}}
    QScrollBar::handle:vertical {{background:{p['text']};border-radius:2px;min-height:24px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
    QPlainTextEdit,QLineEdit {{background:{p['key']};border:1px solid {p['border']};border-radius:4px;padding:6px;}}
    QProgressBar {{border:none;background:{p['sidebar']};min-height:5px;max-height:5px;}}
    QProgressBar::chunk {{background:{p['text']};}}
    QLabel#help {{font-size:11px;color:{p['text']};}}
    QMenu {{background:{p['key']};border:1px solid {p['border']};padding:5px;border-radius:6px;}}
    QMenu::item {{padding:7px 16px;}} QMenu::item:selected {{background:{p['sidebar']};}}
    """
