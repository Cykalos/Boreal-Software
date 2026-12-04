"""Un seul config.json, profils locaux, instantanés et journaux scellés."""
import json
import os
from pathlib import Path
import uuid
from backup import seal, verify, utc_now
from protocol.remap import Snapshot

MAX_FILE_BYTES = 16 * 1024 * 1024

def read_document(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Fichier trop volumineux.")
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    if not verify(doc):
        raise ValueError("Empreinte SHA-256 du fichier incorrecte.")
    return doc["data"]

def write_document(path, data, *, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(seal(data), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if exclusive:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(text); handle.flush(); os.fsync(handle.fileno())
    else:
        temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(text); handle.flush(); os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

def dated_path(root, prefix):
    return Path(root) / "backups" / (prefix + "-" + utc_now().replace(":", "").replace("+", "_") + "-" + uuid.uuid4().hex[:8] + ".json")

def load_snapshot(path):
    data = read_document(path)
    if data.get("artifact_kind") not in ("boreal_connection_backup", "boreal_profile"):
        raise ValueError("Un instantané complet de cette application est requis (couches, macros et avancé).")
    return Snapshot.from_dict(data["snapshot"])

class ConfigStore:
    def __init__(self, root):
        self.path = Path(root) / "config.json"
        self.data = {"schema_version": 1, "language": "fr", "theme": "light", "selected_profile": 0,
                     "profiles": [{"name": "Par défaut" if i == 0 else f"Profil {i}", "snapshot": None} for i in range(5)]}
        if self.path.exists():
            data = read_document(self.path)
            if (data.get("schema_version") != 1 or data.get("language") not in ("fr", "en")
                    or data.get("theme") not in ("light", "dark", "sakura")
                    or type(data.get("selected_profile")) is not int or data["selected_profile"] not in range(5)
                    or type(data.get("profiles")) is not list or len(data["profiles"]) != 5):
                raise ValueError("config.json invalide ; fichier conservé sans écrasement.")
            for profile in data["profiles"]:
                if not isinstance(profile.get("name"), str) or not 1 <= len(profile["name"]) <= 60:
                    raise ValueError("Nom de profil invalide.")
                if profile.get("snapshot") is not None:
                    Snapshot.from_dict(profile["snapshot"])
            approvals=data.get("validated_firmwares",{})
            if not isinstance(approvals,dict) or any(not isinstance(v,str) or not v.startswith("V") or not isinstance(info,dict) for v,info in approvals.items()):
                raise ValueError("Liste des versions validées invalide.")
            self.data = data

    def save(self):
        write_document(self.path, self.data)

    def save_profile(self, index, state):
        self.data["profiles"][index]["snapshot"] = state.as_dict()
        self.save()

    def export_profile(self, index, path):
        profile = self.data["profiles"][index]
        if profile["snapshot"] is None:
            raise ValueError("Profil vide.")
        write_document(path, {"artifact_kind": "boreal_profile", "schema_version": 1,
                              "name": profile["name"], "snapshot": profile["snapshot"]})

    def import_profile(self, index, path):
        state = load_snapshot(path)
        self.save_profile(index, state)
        return state
