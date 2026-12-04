"""Galerie reproductible de maquettes --demo ; jamais d'import HID."""
import json
from pathlib import Path
from PySide6.QtWidgets import QApplication
from .visual_check import inspect_window

PAGES=("assign","fn","combination","macro","advanced","lighting","actuation","polling","calibration","socd","other","connection","firmware","about","tooltip-pgup","tooltip-default","apply-confirmation","apply-details","restore-confirmation","progress")

def capture_gallery(window,folder):
    if not window.demo:raise ValueError("La galerie exige --demo.")
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);results=[]
    app=QApplication.instance()
    for name in PAGES:
        if window.modal_overlay is not None:window.modal_overlay.dismiss()
        window.key_bubble.hide();window.keyboard.hovered=None
        window.layer="fn" if name=="fn" else "default";window.selected=None
        window.show_page("assign" if name in ("fn","firmware","about","tooltip-pgup","tooltip-default","apply-confirmation","apply-details","restore-confirmation","progress") else name)
        app.processEvents();window.grab()
        if name=='combination':
            window.select_key(59)
            for usage in (0xE0,0xE1,0x29):window.combo_editor.add_usage(usage)
        if name in ("firmware","about"):
            window.about()
            if name=="about":window.modal_overlay.open_about()
        if name.startswith("tooltip-"):
            index=81 if name=="tooltip-pgup" else 47
            window.keyboard.hovered=index;window.keyboard.update();app.processEvents();window.grab();window.key_bubble.show_key(window.keyboard,index)
        dialog=None
        if name in ('apply-confirmation','apply-details','restore-confirmation'):
            from .dialogs import DiffDialog
            from protocol.remap import assign
            from .catalog import EDITABLE
            target=assign(window.baseline,'default',59,bytes.fromhex('00680000'),EDITABLE)
            dialog=DiffDialog(window.baseline,target,window.language,window,restoring=name=='restore-confirmation')
            dialog.show()
            if name=='apply-details':dialog.details_button.setChecked(True)
        if name=='progress':
            window.busy=True;window.surface.setEnabled(False);window.refresh();window._show_progress('Envoi 55/110')
        app.processEvents();picture=dialog.grab() if dialog else window.grab();path=folder/(name+".png")
        if not picture.save(str(path)):raise RuntimeError(f"Capture impossible : {path}")
        diagnostic=inspect_window(window)
        if diagnostic["failures"]:raise RuntimeError(f"{name}: {diagnostic['failures']}")
        results.append({"page":name,"png":str(path),"theme":window.mode,"image_pixels":[picture.width(),picture.height()],"visual":diagnostic})
        if name=='combination':window.state=window.baseline;window.refresh()
        if dialog:dialog.close();dialog.deleteLater()
        if name=='progress':window.busy=False;window.surface.setEnabled(True);window.refresh()
    if window.modal_overlay is not None:window.modal_overlay.dismiss()
    window.key_bubble.hide();window.keyboard.hovered=None;window.layer="default";window.show_page("assign");window.refresh()
    document={"version":"0.9.0","status":"ok","mode":"--demo; no HID; archived Fn bitmap from browser capture seq 11","captures":results}
    (folder/"gallery.json").write_text(json.dumps(document,ensure_ascii=False,indent=2),encoding="utf-8")
    return len(results)
