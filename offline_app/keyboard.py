"""Clavier dessiné avec les coordonnées exactes du JSON SXZ66KEYHEARGB."""
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QFontMetricsF
from PySide6.QtWidgets import QWidget
from .catalog import KEYS, describe
from .theme import palette
from .fonts import FAMILY
from PySide6.QtSvg import QSvgRenderer
from .paths import ASSETS

class KeyboardView(QWidget):
    selected=Signal(int)
    def __init__(self):
        super().__init__(); self.state=None; self.baseline=None; self.layer="default"
        self.active=None; self.mode="light"; self.language="fr"; self.rects={}
        self.setMinimumSize(420,190); self.setMouseTracking(True)
        self.legend_metrics={}
        self.locked_indices=frozenset();self.allow_selection=True;self.show_actuation=False;self.show_remappings=True
        self.hovered=None;self.bubble=None
        self.pattern=QSvgRenderer(str(ASSETS/'sakura-pattern.svg'))
        self.setAccessibleName("Clavier AZERTY SXZ66KEYHEARGB")

    @staticmethod
    def fit_legend(text, bounds, scale, device):
        """Une ligne sans justification ; réduire cette touche si nécessaire."""
        font=QFont(FAMILY)
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,0)
        font.setKerning(True)
        size=max(1,round(10.5*scale))
        while True:
            font.setPixelSize(size)
            metrics=QFontMetricsF(font,device)
            width=max(metrics.horizontalAdvance(text),metrics.boundingRect(text).width())
            if size==1 or (width<=bounds.width() and metrics.height()<=bounds.height()):
                return font,metrics,width
            size-=1

    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors=palette(self.mode)
        scale=min((self.width()-12)/635,(self.height()-20)/217)
        ox=(self.width()-635*scale)/2; oy=(self.height()-217*scale)/2
        p.translate(ox,oy); p.scale(scale,scale)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0,0,0,13)); p.drawRoundedRect(QRectF(1,5,635,217),10,10)
        p.setBrush(QColor(colors["board"]));p.setPen(QPen(QColor(colors['board_border']),1));p.drawRoundedRect(QRectF(0,0,635,217),10,10)
        if self.mode=='sakura':self.pattern.render(p,QRectF(0,0,635,217))
        self.rects={}; self.legend_metrics={}
        for key in KEYS:
            index=int(key["index"]); rect=QRectF(float(key["x"]),float(key["y"]),float(key["width"]),float(key["height"]))
            self.rects[index]=QRectF(ox+rect.x()*scale,oy+rect.y()*scale,rect.width()*scale,rect.height()*scale)
            knob=key["code"]=="RotaryKnob"
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0,0,0,20)); p.drawRoundedRect(rect.translated(0,1.6),4,4)
            active=index==self.active
            locked=index in self.locked_indices
            p.setPen(QPen(QColor(colors["selected"] if active else colors["border"]),1.5 if active else 0.7))
            modifier=key['code'] in ('Tab','CapsLock','ShiftLeft','ShiftRight','ControlLeft','ControlRight','AltLeft','AltRight','Backspace','Delete','PageUp','PageDown','Space','MetaLeft','MetaRight')
            special=key['code']=='Enter'
            fill=colors['special_key'] if special else colors['mod_key'] if modifier else colors['key']
            p.setBrush(QColor(colors["disabled_key"] if locked else colors["selected"] if active else colors['hover'] if index==self.hovered and self.allow_selection else fill))
            if knob:
                p.setBrush(QColor(colors['knob']));p.setPen(QPen(QColor(colors['knob_border']),2.4));p.drawEllipse(rect.adjusted(0,0,3,3))
                continue
            p.drawRoundedRect(rect,4,4)
            # Dessiner le texte dans les coordonnées du widget, sans mise à
            # l'échelle du peintre : aucune coupure ni espacement de glyphes étiré.
            p.save(); p.resetTransform()
            label_rect=self.rects[index].adjusted(3*scale,3*scale,-2*scale,-2*scale)
            font,metrics,width=self.fit_legend(key["name"],label_rect,scale,self)
            p.setFont(font)
            p.setPen(QColor((colors['muted'] if self.mode=='sakura' else '#d6d9dd') if locked else colors["selected_text"] if active else colors['special_text'] if special else colors["legend"]))
            p.drawText(QPointF(label_rect.left(),label_rect.top()+metrics.ascent()),key["name"])
            self.legend_metrics[index]={"text":key["name"],"font_px":font.pixelSize(),
                "width":width,"height":metrics.height(),"available_width":label_rect.width(),
                "available_height":label_rect.height(),"single_line":True}
            p.restore()
            if self.show_actuation:
                p.save();p.resetTransform();font=QFont(FAMILY);font.setPixelSize(max(7,round(8*scale)));font.setBold(True);p.setFont(font);p.setPen(QColor(colors['special_text'] if special and self.mode=='sakura' else colors['text'] if self.mode=='sakura' else '#ff8500'))
                p.drawText(self.rects[index].adjusted(1,12*scale,-2*scale,-2*scale),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignBottom,"1.70");p.restore()
            if self.state is not None:
                table=getattr(self.state,self.layer); raw=table[index*4:index*4+4]
                native=bytes([0,int(key["hidCode"],16),0,0])
                mapped=raw!=bytes(4) and raw!=native and raw!=bytes.fromhex("01000000")
                if mapped and self.show_remappings:
                    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#ef3340")); p.drawEllipse(rect.topRight()+QPointF(-4,4),2.4,2.4)
                if self.baseline is not None and raw!=getattr(self.baseline,self.layer)[index*4:index*4+4]:
                    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#d89524")); p.drawRoundedRect(QRectF(rect.left()+4,rect.bottom()-4,rect.width()-8,1.8),1,1)
        p.end()

    def mousePressEvent(self,event):
        if not self.allow_selection:return
        for index,rect in self.rects.items():
            if rect.contains(event.position()) and index!=37 and index not in self.locked_indices:
                self.selected.emit(index); self.update(); return
        self.selected.emit(-1)

    def mouseMoveEvent(self,event):
        for index,rect in self.rects.items():
            if rect.contains(event.position()):
                self.hovered=index;self.update()
                self.setCursor(Qt.CursorShape.PointingHandCursor if self.allow_selection and index not in self.locked_indices and index!=37 else Qt.CursorShape.ArrowCursor)
                if self.bubble and index!=37:self.bubble.show_key(self,index)
                return
        self.hovered=None;self.unsetCursor();self.update()
        if self.bubble:self.bubble.hide()
    def leaveEvent(self,event):
        self.hovered=None;self.unsetCursor();self.update()
        if self.bubble:self.bubble.hide()
