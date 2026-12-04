"""Bulle de touche locale à trois lignes, sans info-bulle native."""
from PySide6.QtCore import Qt,QRectF,QPoint,QPointF
from PySide6.QtGui import QPainter,QColor,QFont,QPolygonF,QFontMetricsF
from PySide6.QtWidgets import QWidget
from .catalog import BY_INDEX,USAGES,combination_label
from .fonts import FAMILY

MODIFIERS={0xE0:"L-Ctrl",0xE1:"L-Shift",0xE2:"L-Alt",0xE3:"L-Win",0xE4:"R-Ctrl",0xE5:"R-Shift",0xE6:"R-Alt",0xE7:"R-Win"}
def mapping_text(raw,index,language="fr"):
    default=BY_INDEX[index]["name"]
    if raw==bytes(4):return ("Par défaut" if language=="fr" else "Default",default)
    if raw[0]==0x13:return ('Combinaison de touches' if language=='fr' else 'Key combination',combination_label(raw,language))
    if raw[0]==0x12:
        return ("Combinaison de touches" if language=="fr" else "Key combination","+".join(MODIFIERS.get(x,USAGES.get(x,f"{x:02X}")) for x in raw[1:] if x))
    if raw[0]==0x10:return ("Macro",f"Macro {raw[2]+1}")
    if raw==bytes.fromhex("01000000"):return ("Fn","Fn")
    if raw[0]==0:return ("Touche simple" if language=="fr" else "Single key",USAGES.get(raw[1],f"HID {raw[1]:02X}"))
    return ("Type inconnu" if language=="fr" else "Unknown type",raw.hex(" ").upper())

class KeyBubble(QWidget):
    def __init__(self,parent):
        super().__init__(parent);self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);self.setFixedSize(220,120);self.lines=("","","");self.arrow_x=110;self.below=False;self.hide()
    def show_key(self,keyboard,index):
        if index not in keyboard.rects or keyboard.state is None:return
        raw=getattr(keyboard.state,keyboard.layer)[4*index:4*index+4]
        kind,value=mapping_text(raw,index,keyboard.language);self.lines=(BY_INDEX[index]["name"],kind,value)
        key=keyboard.rects[index];point=keyboard.mapTo(self.parentWidget(),QPoint(round(key.center().x()),round(key.top())))
        x=max(5,min(point.x()-110,self.parentWidget().width()-225));y=point.y()-self.height()-5;self.below=y<36
        if self.below:y=point.y()+round(key.height())+5
        self.arrow_x=max(15,min(point.x()-x,205));self.move(x,y);self.show();self.raise_();self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor("#3b4252"))
        y=7 if self.below else 0;p.drawRoundedRect(QRectF(0,y,220,113),12,12)
        tip=0 if self.below else 120;edge=8 if self.below else 112
        p.drawPolygon(QPolygonF([QPointF(self.arrow_x-8,edge),QPointF(self.arrow_x,tip),QPointF(self.arrow_x+8,edge)]))
        for i,line in enumerate(self.lines):
            font=QFont(FAMILY);font.setPixelSize(14 if i!=1 else 11);font.setBold(i!=1);p.setFont(font)
            while font.pixelSize()>8 and QFontMetricsF(font).horizontalAdvance(line)>204:
                font.setPixelSize(font.pixelSize()-1);p.setFont(font)
            p.setPen(QColor("#c5cbd5" if i==1 else "#ffffff"));p.drawText(QRectF(8,y+12+i*31,204,27),Qt.AlignmentFlag.AlignCenter,line)
