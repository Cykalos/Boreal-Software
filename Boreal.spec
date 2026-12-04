# Build explicite : aucune archive du site, capture, sauvegarde ou logo personnel.
from pathlib import Path

project = Path(SPECPATH)
assets = ['SXZ66KEYHEARGB.json', 'keysFr.json', 'theme_tokens.json',
          'send_offsets.json', 'demo_snapshot.json', 'boreal.svg', 'boreal-logo.svg', 'boreal.ico',
          'switch.svg', 'demo_fn_bitmap.json', 'fonts/NotoSans.ttf', 'fonts/OFL.txt',
          'sakura-pattern.svg', 'themes.json', 'validated_firmwares.json']
assets += [p.relative_to(project / 'assets').as_posix() for p in (project / 'assets/icons/lucide').iterdir() if p.suffix=='.svg' or p.name=='LICENSE']
analysis = Analysis([str(project / 'app.py')], pathex=[str(project)],
    binaries=[], datas=[(str(project / 'assets' / name), str(Path('assets') / Path(name).parent)) for name in assets],
    hiddenimports=['hid', 'PySide6.QtSvg'],
    hookspath=[], runtime_hooks=[],
    excludes=['PySide6.QtNetwork', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
              'PySide6.QtWebEngineQuick', 'PySide6.QtWebSockets', 'PySide6.QtHttpServer',
              'PySide6.QtPdf', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtMultimedia'],
    noarchive=False)
# Le greffon tactile TUIO collecte un récepteur UDP et sa DLL QtNetwork même
# si QtNetwork est exclu des imports. Il est inutile pour ce configurateur USB.
analysis.binaries = [entry for entry in analysis.binaries
    if not any(term in entry[0].lower() for term in ('qtuiotouchplugin', 'qt6network'))]
# Qt Windows utilise l'ICU non versionnée du système. Ne jamais embarquer
# l'ICU homonyme d'un outil tiers trouvé par PyInstaller dans le PATH du poste.
analysis.binaries = [entry for entry in analysis.binaries
    if not (Path(entry[0]).name.lower() in ('icuuc.dll', 'icuin.dll')
            or Path(entry[0]).name.lower().startswith('icudt'))]
pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, analysis.binaries, analysis.datas, [],
          name='Clavier-Boreal', debug=False, bootloader_ignore_signals=False,
          strip=False, upx=False, console=False, disable_windowed_traceback=False,
          icon=str(project / 'assets/boreal.ico'))
