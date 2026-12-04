"""Composants Qt dessinés localement : aucun style de contrôle Windows."""
from PySide6.QtCore import Qt,Signal,QRectF,QPointF,QByteArray,QSize
from PySide6.QtGui import QColor,QPainter,QPen,QIcon,QPixmap,QConicalGradient,QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget,QPushButton,QFrame,QVBoxLayout,QHBoxLayout,QLabel,QGraphicsDropShadowEffect,QStackedWidget,QScrollArea

from .paths import ASSETS
from functools import lru_cache
ICON_FILES={"folder":"folder","cube":"box","bulb":"lightbulb","grid":"grid-2x2","hand":"hand","puzzle":"puzzle","keyboard":"keyboard","combination":"blocks","macro":"square-play","advanced":"workflow","refresh":"refresh-cw","settings":"settings","pencil":"pencil","minus":"minus","maximize":"maximize","close":"x","chevron":"chevron-down","plus":"plus","chart":"chart-line","calibration":"scan-line","trash":"trash-2","link":"link","check":"check","arrow-left":"arrow-left","arrow-right":"arrow-right","arrow-up":"arrow-up","arrow-down":"arrow-down","arrows-in":"shrink","arrows-out":"expand"}

@lru_cache(maxsize=256)
def icon(name,color="#888888",size=20):
    source=(ASSETS/'icons/lucide'/(ICON_FILES.get(name,'grid-2x2')+'.svg')).read_text(encoding='utf-8').replace('currentColor',color)
    pixmap=QPixmap(size*2,size*2);pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap);QSvgRenderer(QByteArray(source.encode())).render(painter);painter.end();pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)

def shadow(widget,blur=22,offset=5,alpha=35):
    effect=QGraphicsDropShadowEffect(widget);effect.setBlurRadius(blur);effect.setOffset(0,offset);effect.setColor(QColor(0,0,0,alpha));widget.setGraphicsEffect(effect)

class Dropdown(QPushButton):
    """Sélecteur léger ; aucune QComboBox ni fenêtre déroulante native."""
    currentIndexChanged=Signal(int)
    def __init__(self,parent=None):
        super().__init__(parent);self.items=[];self.index=-1;self.popup=None
        self.setObjectName("dropdown");self.clicked.connect(self.open_popup)
    def addItems(self,items):
        self.items.extend(items)
        if self.index<0 and self.items:self.setCurrentIndex(0)
    def currentIndex(self):return self.index
    def currentText(self):return self.items[self.index] if 0<=self.index<len(self.items) else ""
    def setCurrentIndex(self,index):
        index=int(index)
        if not 0<=index<len(self.items):return
        changed=index!=self.index;self.index=index;self.setText(self.items[index]+"  ⌄")
        if changed:self.currentIndexChanged.emit(index)
    def setItemText(self,index,text):
        self.items[index]=text
        if self.index==index:self.setText(text+"  ⌄")
    def open_popup(self):
        self.popup=QFrame(self,Qt.WindowType.Popup|Qt.WindowType.FramelessWindowHint)
        self.popup.setObjectName("dropdownPopup");layout=QVBoxLayout(self.popup);layout.setContentsMargins(4,4,4,4);layout.setSpacing(2)
        for i,text in enumerate(self.items):
            button=QPushButton(text);button.setObjectName("dropdownItem")
            button.clicked.connect(lambda checked=False,index=i:self.choose(index));layout.addWidget(button)
        self.popup.setMinimumWidth(max(110,self.width()));self.popup.adjustSize()
        self.popup.move(self.mapToGlobal(self.rect().bottomLeft()));self.popup.show()
    def choose(self,index):
        self.setCurrentIndex(index)
        if self.popup:self.popup.close();self.popup.deleteLater();self.popup=None

class SiteTabs(QWidget):
    currentChanged=Signal(int)
    def __init__(self):
        super().__init__();self.buttons=[];self.index=0
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setObjectName("tabs");self.row=QHBoxLayout(self);self.row.setContentsMargins(0,0,0,0);self.row.setSpacing(0);self.row.addStretch()
    def addTab(self,text):
        button=QPushButton(text);button.setCheckable(True);button.setObjectName("tab")
        index=len(self.buttons);button.clicked.connect(lambda checked=False,i=index:self.setCurrentIndex(i))
        self.buttons.append(button);self.row.insertWidget(index,button);self._checks();return index
    def setTabText(self,index,text):self.buttons[index].setText(text)
    def setTabIcon(self,index,name):self.buttons[index].setIcon(icon(name))
    def setTabEnabled(self,index,enabled):self.buttons[index].setEnabled(enabled)
    def isTabEnabled(self,index):return self.buttons[index].isEnabled()
    def currentIndex(self):return self.index
    def setCurrentIndex(self,index):
        if not 0<=index<len(self.buttons):return
        changed=index!=self.index;self.index=index;self._checks()
        if changed:self.currentChanged.emit(index)
    def _checks(self):
        for i,button in enumerate(self.buttons):button.setChecked(i==self.index)
    def clear(self):
        while self.row.count():
            item=self.row.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        self.buttons=[];self.index=0;self.row.addStretch()

class Collapsible(QWidget):
    def __init__(self,title,content):
        super().__init__();layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(8)
        self.title=title;self.toggle=QPushButton("⌄  "+title);self.toggle.setObjectName("sectionToggle");self.toggle.setCheckable(True);self.toggle.setChecked(True)
        self.content=content;layout.addWidget(self.toggle);layout.addWidget(content)
        self.toggle.toggled.connect(lambda on:(content.setVisible(on),self.toggle.setText(("⌄  " if on else "›  ")+self.title)))
    def setTitle(self,title):
        self.title=title;self.toggle.setText(("⌄  " if self.toggle.isChecked() else "›  ")+title)

class Switch(QWidget):
    def __init__(self,on=False):super().__init__();self.on=on;self.setFixedSize(42,24)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#171717" if self.on else "#8d969e"));p.drawRoundedRect(QRectF(1,2,40,21),11,11)
        p.setBrush(QColor("#fafafa"));p.drawEllipse(QRectF(22 if self.on else 3,4,17,17))

class Check(QWidget):
    def __init__(self,text,checked=False):super().__init__();self.text=text;self.checked=checked;self.setMinimumHeight(28);self.setMinimumWidth(180)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        dark=getattr(self.window(),"mode","light")=="dark"
        p.setPen(QPen(QColor("#c7cbd0"),1));p.setBrush(QColor("#111111" if self.checked else "#fafafa"));p.drawRoundedRect(QRectF(2,7,12,12),2,2)
        if self.checked:p.setPen(QPen(Qt.GlobalColor.white,1.5));p.drawLine(5,13,8,16);p.drawLine(8,16,13,10)
        p.setPen(QColor("#b6bdc6" if dark else "#666666"));p.drawText(22,18,self.text)

class Slider(QWidget):
    def __init__(self,value=.5,vertical=False):super().__init__();self.value=value;self.vertical=vertical;self.setMinimumSize(20,170) if vertical else self.setMinimumSize(130,24)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#c6c7ca"))
        if self.vertical:
            x=self.width()/2;p.drawRoundedRect(QRectF(x-5,3,10,self.height()-6),5,5);return
        y=self.height()/2;p.drawRoundedRect(QRectF(1,y-3,self.width()-2,6),3,3)
        p.setBrush(QColor("#111111"));p.drawRoundedRect(QRectF(1,y-3,(self.width()-2)*self.value,6),3,3)
        p.setPen(QPen(QColor("#cacdd1"),1));p.setBrush(QColor("#f5f5f5"));p.drawRoundedRect(QRectF((self.width()-14)*self.value,y-7,12,14),3,3)

class ColorWheel(QWidget):
    def __init__(self):super().__init__();self.setFixedSize(142,142)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);c=QPointF(71,71)
        gradient=QConicalGradient(c,0)
        for i,color in enumerate(("#ff0000","#ffff00","#00ff00","#00ffff","#0000ff","#ff00ff","#ff0000")):gradient.setColorAt(i/6,QColor(color))
        p.setPen(QPen(QColor("#777777"),6));p.setBrush(gradient);p.drawEllipse(QRectF(7,7,128,128))
        fade=QRadialGradient(c,62);fade.setColorAt(0,QColor(255,255,255,255));fade.setColorAt(1,QColor(255,255,255,0));p.setPen(Qt.PenStyle.NoPen);p.setBrush(fade);p.drawEllipse(QRectF(10,10,122,122))
        p.setBrush(QColor("red"));p.drawEllipse(QRectF(65,0,13,13))

class PageStack(QStackedWidget):
    """Chaque maquette reste défilante sur les fenêtres de faible hauteur."""
    def addWidget(self,page):
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(page)
        return super().addWidget(scroll)
    def minimumSizeHint(self):return QSize(300,150)
    def sizeHint(self):return QSize(900,350)
