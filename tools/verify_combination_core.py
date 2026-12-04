"""Comparer la livraison Combinaison à son état initial 0.8.0, sans HID."""
import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parents[1];folder=root/'tests/visual-0.8.1'
baseline=json.loads((folder/'baseline.json').read_text(encoding='utf-8'))
protected=[p for p in baseline if p.startswith('protocol/') or ('/' not in p and p.endswith('.py') and p!='app.py') or p in ('offline_app/service.py','offline_app/transport.py','offline_app/operation.py','offline_app/compatibility.py','offline_app/presence.py','offline_app/deadline.py','offline_app/ui_reads.py','offline_app/storage.py','offline_app/network_guard.py','offline_app/paths.py','assets/send_offsets.json','build.ps1')]
sha=lambda path:hashlib.sha256((root/path).read_bytes()).hexdigest()
files=[{'path':p,'before_sha256':baseline[p],'after_sha256':sha(p),'unchanged':baseline[p]==sha(p)} for p in protected]
result={'version':'0.8.1','status':'ok' if all(item['unchanged'] for item in files) else 'failed','protected_files':files,'added_protocol_module':{'path':'protocol/combinations.py','sha256':sha('protocol/combinations.py'),'scope':'Codec type 13 et modification d’une seule entrée en mémoire ; aucune commande USB.'},'wire_check':'test_combinations.RecordedCombinationTests compare les 110 OUT de chacun des trois lots H à encode_sequence inchangé.'}
(folder/'unchanged-core.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(result['status'],len(files),'protected files unchanged');assert result['status']=='ok'
