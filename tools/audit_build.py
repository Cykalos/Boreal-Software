"""Inspecte le contenu embarqué : pas de réseau Qt, logo tiers ni donnée personnelle."""
import hashlib
import json
from pathlib import Path
from PyInstaller.archive.readers import CArchiveReader

root=Path(__file__).resolve().parents[1]
exe=root/"dist/Clavier-Boreal.exe"
archive=CArchiveReader(str(exe))
names=list(archive.toc)
forbidden=("assets-local", "tryhard_icon", "logo_tryhard", "qtnetwork", "qt6network", "qtuiotouchplugin", "webengine", "backups/", "analysis/site", "logtryhard")
found=[n for n in names if any(term in n.lower().replace("\\","/") for term in forbidden)]
found += [n for n in names if Path(n).name.lower() in ('icuuc.dll','icuin.dll') or Path(n).name.lower().startswith('icudt')]
assert not found, found
required=("boreal.ico","SXZ66KEYHEARGB.json","theme_tokens.json")
assert all(any(n.endswith(r) for n in names) for r in required)
assert any(n.lower().startswith('hid.') and n.lower().endswith('.pyd') for n in names), 'Backend HID absent'
report={"status":"ok","executable":str(exe),"size":exe.stat().st_size,"sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),
        "archive_entries":len(names),"forbidden_entries":found,"data_files":[n for n in names if n.startswith("assets")],
        "scope":"Inspection des fichiers embarqués ; garde réseau testée séparément par --self-test."}
(root/"tests/build-audit.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
print(json.dumps(report,ensure_ascii=False))
