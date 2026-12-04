"""Entrée GUI ; --demo et --self-test ne chargent jamais le backend HID."""
from offline_app.network_guard import install
install()

def main():
    import argparse
    import json
    from pathlib import Path
    import tempfile
    parser=argparse.ArgumentParser(description="Clavier Boréal — configurateur USB hors ligne non officiel")
    parser.add_argument("--demo",action="store_true",help="Démonstration sans HID")
    parser.add_argument("--self-test",action="store_true",help="Vérification GUI hors réseau, aucun HID")
    parser.add_argument("--output-json",type=Path)
    parser.add_argument("--screenshot",type=Path)
    parser.add_argument("--language",choices=("fr","en"))
    parser.add_argument("--theme",choices=("light","dark","sakura"))
    parser.add_argument("--window-size",metavar="WIDTHxHEIGHT",help="Taille logique de fenêtre pour les captures visuelles")
    parser.add_argument("--gallery",type=Path,help="Galerie de toutes les pages en --demo --self-test")
    args=parser.parse_args()
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from offline_app.window import MainWindow,DiffDialog
    from offline_app.catalog import assignment_groups,EDITABLE,describe
    from protocol.remap import assign
    from offline_app.storage import ConfigStore,load_snapshot
    app=QApplication([]); app.setApplicationName("Clavier Boréal"); app.setOrganizationName("BorealOffline")
    temporary=tempfile.TemporaryDirectory(prefix="boreal-self-test-") if args.self_test else None
    options={"demo":args.demo or args.self_test}
    if temporary:options["root"]=Path(temporary.name)
    window=MainWindow(**options)
    if args.language:window.language_box.setCurrentIndex(args.language=="en")
    if args.theme:window.theme_box.setCurrentIndex(("light","dark","sakura").index(args.theme))
    if args.window_size:
        try:
            width,height=(int(value) for value in args.window_size.lower().split("x"))
            if not (1000<=width<=3840 and 640<=height<=2160):raise ValueError()
        except ValueError:parser.error("--window-size attend par exemple 1280x720 (minimum 1000x640).")
        window.resize(width,height)
    window.show()
    if args.self_test:
        def check():
            result={"status":"failed","hid_loaded":False,"network_guard":False}
            try:
                # Windows peut ajuster la taille au premier affichage sur un
                # écran à 150 %. Réappliquer la taille de capture demandée.
                if args.window_size:
                    window.resize(width,height); app.processEvents()
                import sys
                assert "hid" not in sys.modules
                result["hid_loaded"]="hid" in sys.modules
                import socket
                for call in (socket.socket,lambda:socket.getaddrinfo("example.invalid",443)):
                    try:call()
                    except PermissionError:pass
                    else:raise AssertionError("Réseau non bloqué")
                result["network_guard"]=True
                assert len(EDITABLE)==66 and dict(assignment_groups()[0])["A"]==0x14
                assert describe(bytes.fromhex("13e3e116"))=="L-Win+L-Shift+S"
                window.select_key(103); window.set_default()
                assert window.state.default[412:416]==bytes(4)
                assert not window.apply_button.isEnabled()
                window.save_profile()
                exported=Path(temporary.name)/"profile.json"
                window.config.export_profile(0,exported)
                assert load_snapshot(exported)==window.state
                assert len(ConfigStore(temporary.name).data["profiles"])==5
                dialog=DiffDialog(window.baseline,window.state,window.language,window)
                assert "110 OUT" in dialog.preview.toPlainText()
                dialog.review_check.setChecked(True);assert dialog.approved;dialog.close()
                result.update(status="ok",keys=len(EDITABLE),profiles=5,language=window.language,theme=window.mode,
                              profile_roundtrip=True,confirmation_required=True)
                window.state=window.baseline; window.select_key(81)
                window.status.clear(); window.refresh()
                app.processEvents()
                # grab() force aussi paintEvent quand la fenêtre de test est
                # masquée/occluse ; mesurer seulement après ce rendu effectif.
                picture=window.grab()
                from offline_app.visual_check import inspect_window
                result["visual"]=inspect_window(window)
                assert not result["visual"]["failures"],result["visual"]["failures"]
                if args.screenshot:
                    args.screenshot.parent.mkdir(parents=True,exist_ok=True)
                    app.processEvents()
                    result["visual"]["image_pixels"]=[picture.width(),picture.height()]
                    assert picture.save(str(args.screenshot))
                if args.gallery:
                    from offline_app.demo_gallery import capture_gallery
                    result["gallery_captures"]=capture_gallery(window,args.gallery)
            except Exception as exc:result.update(status="failed",error=repr(exc))
            if args.output_json:
                args.output_json.parent.mkdir(parents=True,exist_ok=True)
                args.output_json.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")
            window.state=window.baseline  # Fermer sans dialogue de modification locale.
            window.close(); app.exit(0 if result["status"]=="ok" else 1)
        QTimer.singleShot(400,check)
    code=app.exec()
    if temporary:temporary.cleanup()
    return code

if __name__=="__main__":
    raise SystemExit(main())
