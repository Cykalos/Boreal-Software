"""Diagnostics de rendu pour --self-test ; aucune ouverture HID ni mutation métier."""
from PySide6.QtCore import QPoint,QRectF
from .theme import palette

def visible_overlap_failures(window):
    """Détecter les intersections entre feuilles visibles partageant un parent.

    Les cartes parentes, ombres et bulles intentionnellement superposées ne
    sont pas des contrôles frères et sont exclues de cette comparaison.
    """
    from PySide6.QtWidgets import QWidget,QLabel,QAbstractButton,QLineEdit
    from .widgets import Slider,Switch,Check,ColorWheel
    groups={};failures=[]
    for widget in window.surface.findChildren(QWidget):
        if isinstance(widget,(QLabel,QAbstractButton,QLineEdit,Slider,Switch,Check,ColorWheel)) and widget.isVisibleTo(window):
            groups.setdefault(widget.parentWidget(),[]).append(widget)
    for children in groups.values():
        for i,first in enumerate(children):
            for second in children[i+1:]:
                overlap=QRectF(first.geometry()).intersected(QRectF(second.geometry()))
                if overlap.width()>1 and overlap.height()>1:
                    a=first.objectName() or type(first).__name__;b=second.objectName() or type(second).__name__
                    failures.append(f"visible_overlap:{a}:{b}")
    return failures

def inspect_window(window):
    """Mesurer les légendes et les commandes fixes à l'échelle Qt effective."""
    failures=[]
    metrics=window.keyboard.legend_metrics
    for index,entry in metrics.items():
        if entry["width"]>entry["available_width"]+0.01 or entry["height"]>entry["available_height"]+0.01:
            failures.append(f"legend_overflow:{index}")
    bounds=QRectF(window.keyboard.rect())
    for index,rect in window.keyboard.rects.items():
        if not bounds.contains(rect):failures.append(f"key_outside_canvas:{index}")
    controls={};visible=set()
    for name in ("instructions","selected_label","mapping_label","default_button","apply_button",
                 "about_button","language_box","theme_box","connect_button","restore_button","connection_status"):
        widget=getattr(window,name)
        rect=widget.rect().translated(widget.mapTo(window,QPoint(0,0)))
        controls[name]=[rect.x(),rect.y(),rect.width(),rect.height()]
        if widget.isVisibleTo(window):
            visible.add(name)
            if not window.rect().contains(rect):failures.append(f"control_outside_window:{name}")
    for first,second in (("instructions","selected_label"),("selected_label","mapping_label"),
                         ("mapping_label","apply_button"),("default_button","apply_button"),
                         ("theme_box","about_button"),("language_box","theme_box"),
                         ("connection_status","restore_button")):
        if first in visible and second in visible and QRectF(*controls[first]).intersects(QRectF(*controls[second])):
            failures.append(f"control_overlap:{first}:{second}")
    if "instructions" in visible and window.instructions.height()<window.instructions.heightForWidth(window.instructions.width()):
        failures.append("instructions_clipped")
    if window.minimumSizeHint().height()>window.height():failures.append("minimum_height_exceeds_window")
    if window.screens.currentIndex()==1 and len(metrics)!=66:failures.append("missing_legend_metrics")
    failures.extend(visible_overlap_failures(window))
    colors=palette(window.mode)
    def luminance(color):
        values=[int(color[i:i+2],16)/255 for i in (1,3,5)]
        linear=[x/12.92 if x<=0.04045 else ((x+0.055)/1.055)**2.4 for x in values]
        return sum(a*b for a,b in zip(linear,(0.2126,0.7152,0.0722)))
    values=sorted((luminance(colors["selected"]),luminance(colors["selected_text"])))
    contrast=(values[1]+0.05)/(values[0]+0.05)
    if contrast<7:failures.append("selected_key_contrast")
    return {"logical_size":[window.width(),window.height()],"device_pixel_ratio":window.devicePixelRatioF(),"page":window.active_page,
            "fn_locked_indices":sorted(window.keyboard.locked_indices) if window.layer=="fn" else [],
            "legend_count":len(metrics),"legends":metrics,"controls":controls,
            "minimum_hint":[window.minimumSizeHint().width(),window.minimumSizeHint().height()],
            "selected_key_contrast_ratio":round(contrast,2),
            "connection_text":window.connection_status.text(),"apply_text":window.apply_button.text(),
            "failures":failures}
