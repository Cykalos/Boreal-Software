"""Preuve 0.8 : comparer les fichiers et isoler les seuls changements firmware."""
import ast,hashlib,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/'tests/visual-0.8.0'
before=json.loads((FOLDER/'baseline.json').read_text(encoding='utf-8'))
protected=[p for p in before if (p.startswith('protocol/') and p!='protocol/remap.py') or ('/' not in p and p.endswith('.py') and p!='app.py') or p in ('offline_app/catalog.py','offline_app/network_guard.py','offline_app/paths.py','assets/send_offsets.json','build.ps1')]
def sha(raw):return hashlib.sha256(raw).hexdigest()
files=[{'path':p,'before_sha256':before[p],'after_sha256':sha((ROOT/p).read_bytes()),'unchanged':sha((ROOT/p).read_bytes())==before[p]} for p in protected]

remap=(ROOT/'protocol/remap.py').read_text(encoding='utf-8')
start=remap.index('    def __post_init__(self):');end=remap.index('        if any(',start)
original_remap=remap[:start]+'''    def __post_init__(self):
        if (self.product, self.firmware) != (PRODUCT, FIRMWARE):
            raise ProtocolError("Produit ou firmware non validé pour les écritures.")
'''+remap[end:]
transport=(ROOT/'offline_app/transport.py').read_text(encoding='utf-8')
original_transport=transport.replace('offsets=None, validated_firmwares=(FIRMWARE,), compatibility_probe=False, **kwargs','offsets=None, **kwargs')
original_transport=original_transport.replace('        self.validated_firmwares=frozenset(validated_firmwares)\n        self.compatibility_probe=compatibility_probe\n        self.verified_state=None\n        self.observed_firmware=None\n','')
original_transport=original_transport.replace('''        if identity["product"] != PRODUCT:
            raise ProtocolError("Produit différent : connexion arrêtée, aucune écriture.")
        self.observed_firmware=identity["firmware_raw"]
''','''        if (identity["product"],identity["firmware_raw"]) != (PRODUCT,FIRMWARE):
            raise ProtocolError("Produit/firmware non validé : connexion arrêtée, aucune écriture.")
''')
original_transport=original_transport.replace('Snapshot(*tables,macros,advanced,firmware=self.observed_firmware)','Snapshot(*tables,macros,advanced)').replace('        self.verified_state=snapshots[0]\n','')
original_transport=original_transport.replace('''        if self.observed_firmware not in self.validated_firmwares and not (self.compatibility_probe and state==self.verified_state):
            raise RequestBlocked("Firmware non vérifié : seul un essai identique explicitement approuvé est autorisé.")
''','')
original_transport=original_transport.replace('''        if state.firmware!=self.observed_firmware:
            raise RequestBlocked("Instantané d’un autre firmware refusé.")
''','')
exceptions=[]
for path,restored in [('protocol/remap.py',original_remap),('offline_app/transport.py',original_transport)]:
    candidates=[restored.encode('utf-8'),restored.replace('\n','\r\n').encode('utf-8')]
    matching=next((raw for raw in candidates if sha(raw)==before[path]),None)
    exceptions.append({'path':path,'before_sha256':before[path],'after_sha256':sha((ROOT/path).read_bytes()),'only_documented_firmware_changes':matching is not None,'reconstructed_original_sha256':sha(matching) if matching else None})
functions={}
for node in ast.parse(remap).body:
    if isinstance(node,ast.FunctionDef):functions[node.name]=sha(ast.get_source_segment(remap,node).encode('utf-8'))
report={'version':'0.8.0','status':'ok' if all(x['unchanged'] for x in files) and all(x['only_documented_firmware_changes'] for x in exceptions) else 'failed','protected_files':files,'authorized_firmware_exceptions':exceptions,'codec_function_source_sha256':functions,'wire_validation':'Les vecteurs matériels de test_remap_app sont identiques : encode_sequence et les offsets de cadence ne changent pas. ObservedTransport délègue à send_approved et ne fait qu’observer les envois.'}
(FOLDER/'unchanged-core.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(report['status'],len(files),'protected files;',exceptions)
assert report['status']=='ok'
