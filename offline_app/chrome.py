"""Habillage de fenêtre Qt, déplacement et bords redimensionnables."""
from PySide6.QtCore import Qt,QEvent
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QFrame,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QAbstractButton
from .widgets import icon,shadow

class TitleBar(QWidget):
    def __init__(self,window):
        super().__init__();self.owner=window;self.setObjectName("titleBar");self.setFixedHeight(30)
        row=QHBoxLayout(self);row.setContentsMargins(12,0,4,0);row.setSpacing(2)
        label=QLabel(window.windowTitle());label.setObjectName("windowName");label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);row.addWidget(label);row.addStretch()
        for name,action in (("minus",window.showMinimized),("maximize",self.toggle_maximize),("close",window.close)):
            button=QPushButton();button.setObjectName("chromeButton");button.setIcon(icon(name,"#999999",14));button.setFixedSize(30,24);button.clicked.connect(action);row.addWidget(button)
            button.setAccessibleName({"minus":"Réduire","maximize":"Agrandir / restaurer","close":"Fermer"}[name])
    def toggle_maximize(self):
        self.owner.showNormal() if self.owner.isMaximized() else self.owner.showMaximized()
    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.toggle_maximize()
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            if self.owner.windowHandle() and self.owner.windowHandle().startSystemMove():return
            self.owner._drag_origin=(event.globalPosition().toPoint(),self.owner.pos())
    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.MouseButton.LeftButton and getattr(self.owner,"_drag_origin",None):
            point,origin=self.owner._drag_origin;self.owner.move(origin+event.globalPosition().toPoint()-point)
    def mouseReleaseEvent(self,event):self.owner._drag_origin=None

class ResizeSurface(QWidget):
    def __init__(self,window):
        super().__init__();self.owner=window;self.setMouseTracking(True)
        QApplication.instance().installEventFilter(self)
    def edges_at(self,point):
        edges=Qt.Edge(0)
        if not self.rect().contains(point.toPoint() if hasattr(point,'toPoint') else point) or self.owner.isMaximized():return edges
        if point.x()<6:edges|=Qt.Edge.LeftEdge
        if point.x()>=self.width()-6:edges|=Qt.Edge.RightEdge
        if point.y()<6:edges|=Qt.Edge.TopEdge
        if point.y()>=self.height()-6:edges|=Qt.Edge.BottomEdge
        return edges
    def mouseMoveEvent(self,event):
        self.update_cursor(self.edges_at(event.position()))
        event.accept()
    def update_cursor(self,edges):
        horizontal=bool(edges & (Qt.Edge.LeftEdge|Qt.Edge.RightEdge));vertical=bool(edges & (Qt.Edge.TopEdge|Qt.Edge.BottomEdge))
        diagonal=Qt.CursorShape.SizeFDiagCursor if bool(edges & Qt.Edge.LeftEdge)==bool(edges & Qt.Edge.TopEdge) else Qt.CursorShape.SizeBDiagCursor
        self.setCursor(diagonal if horizontal and vertical else Qt.CursorShape.SizeHorCursor if horizontal else Qt.CursorShape.SizeVerCursor if vertical else Qt.CursorShape.ArrowCursor)
    def leaveEvent(self,event):self.unsetCursor()
    def eventFilter(self,obj,event):
        from shiboken6 import isValid
        if event.type() not in (QEvent.Type.Enter,QEvent.Type.MouseMove,QEvent.Type.Leave) or not isValid(self.owner) or not isValid(obj):return False
        if not isinstance(obj,QWidget) or (obj.window()!=self.owner and not self.owner.isAncestorOf(obj)):return False
        if event.type() in (QEvent.Type.Enter,QEvent.Type.MouseMove):
            if isinstance(obj,QAbstractButton):obj.setCursor(Qt.CursorShape.PointingHandCursor if obj.isEnabled() else Qt.CursorShape.ArrowCursor)
            if obj is not self:
                point=obj.mapTo(self,event.position().toPoint()) if hasattr(event,'position') else obj.mapTo(self,obj.rect().center())
                self.update_cursor(self.edges_at(point))
        elif event.type()==QEvent.Type.Leave:self.unsetCursor()
        return False
    def mousePressEvent(self,event):
        edges=self.edges_at(event.position())
        if event.button()==Qt.MouseButton.LeftButton and edges and not self.owner.isMaximized() and self.owner.windowHandle():
            self.owner.windowHandle().startSystemResize(edges)

class FramelessWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    def wrap_surface(self,body):
        outer=ResizeSurface(self);self.chrome_layout=QVBoxLayout(outer);self.chrome_layout.setContentsMargins(9,9,9,9)
        self.surface=QFrame();self.surface.setObjectName("windowSurface");inside=QVBoxLayout(self.surface);inside.setContentsMargins(0,0,0,0);inside.setSpacing(0)
        self.title_bar=TitleBar(self);inside.addWidget(self.title_bar);inside.addWidget(body,1);self.chrome_layout.addWidget(self.surface)
        shadow(self.surface,22,2,45);self.setCentralWidget(outer)
    def changeEvent(self,event):
        super().changeEvent(event)
        if hasattr(self,"chrome_layout"):
            self.centralWidget().unsetCursor()
            margin=0 if self.isMaximized() else 9;self.chrome_layout.setContentsMargins(margin,margin,margin,margin)
