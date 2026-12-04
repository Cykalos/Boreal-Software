"""Codec de remappage : listes blanches strictes, données opaques conservées.

Les 40 octets lus par emplacement avancé sont repris sans décodage métier ;
les dix octets supplémentaires du format d'écriture du site sont nuls.
"""
from dataclasses import dataclass, replace
import hashlib
from .codec import ProtocolError
from .requests import RequestBlocked

PRODUCT = "SXZ66KEYHEARGB"
FIRMWARE = "V3.17.03"

def digest(value):
    return hashlib.sha256(value).hexdigest()

@dataclass(frozen=True)
class Snapshot:
    default: bytes
    fn: bytes
    macros: tuple[bytes, ...]
    advanced: bytes
    product: str = PRODUCT
    firmware: str = FIRMWARE

    def __post_init__(self):
        # La version identifie aussi les sauvegardes de firmwares non vérifiés.
        # L'autorisation d'écrire reste contrôlée au transport, jamais ici.
        if self.product != PRODUCT or not isinstance(self.firmware,str) or not self.firmware.startswith("V") or not 2 <= len(self.firmware) <= 32:
            raise ProtocolError("Produit ou identifiant firmware invalide.")
        if any(type(x) is not bytes or len(x) != 528 for x in (self.default, self.fn)):
            raise ProtocolError("Chaque couche doit contenir exactement 528 octets.")
        if type(self.macros) is not tuple or len(self.macros) != 10 or any(type(x) is not bytes or len(x) != 256 for x in self.macros):
            raise ProtocolError("Dix macros de 256 octets attendues.")
        if type(self.advanced) is not bytes or len(self.advanced) != 1600:
            raise ProtocolError("Quarante emplacements avancés de 40 octets attendus.")

    def as_dict(self):
        result = {"product": self.product, "firmware": self.firmware,
                  "default": self.default.hex(), "fn": self.fn.hex(),
                  "macros": [m.hex() for m in self.macros], "advanced": self.advanced.hex()}
        result["sha256"] = {"default": digest(self.default), "fn": digest(self.fn),
                            "macros": [digest(m) for m in self.macros], "advanced": digest(self.advanced)}
        return result

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or set(data) != {"product", "firmware", "default", "fn", "macros", "advanced", "sha256"}:
            raise ProtocolError("Schéma de sauvegarde inconnu.")
        try:
            state = cls(bytes.fromhex(data["default"]), bytes.fromhex(data["fn"]),
                        tuple(bytes.fromhex(x) for x in data["macros"]), bytes.fromhex(data["advanced"]),
                        data["product"], data["firmware"])
            if state.as_dict() != data:
                raise ProtocolError("Empreintes ou encodage de sauvegarde incohérents.")
            return state
        except (ValueError, TypeError, KeyError) as exc:
            raise ProtocolError(f"Sauvegarde invalide : {exc}") from exc

def readonly_request(opcode, selector=0):
    if type(opcode) is not int or type(selector) is not int or not ((opcode in (0x0D, 0x01) and selector == 0)
            or (opcode == 0x18 and selector in (0x80, 0x82))
            or (opcode == 0x19 and selector in range(0x80, 0x8A))
            or (opcode == 0x22 and selector == 0x80)):
        raise RequestBlocked("Requête absente de la liste blanche de lecture.")
    return bytes([1, opcode, selector]) + bytes(61)

def _page(opcode, selector, number, data):
    if len(data) > 58:
        raise ProtocolError("Page trop longue.")
    return (bytes([1, opcode, selector]) + number.to_bytes(2, "big")
            + bytes([len(data)]) + data).ljust(64, b"\0")

def encode_sequence(state):
    """110 OUT, sans heartbeat ajouté ni commande de sauvegarde inventée."""
    if type(state) is not Snapshot:
        raise RequestBlocked("Un instantané complet validé est obligatoire.")
    frames = []
    for slot, macro in enumerate(state.macros):
        frames.extend(_page(0x19, slot, page, macro[page*58:(page+1)*58]) for page in range(5))
    for selector, table in ((0, state.default), (2, state.fn)):
        frames.extend(_page(0x18, selector, page, table[page*56:(page+1)*56]) for page in range(10))
    for slot in range(40):
        frames.append(_page(0x22, slot, 0, state.advanced[slot*40:(slot+1)*40] + bytes(10)))
    assert len(frames) == 110
    return tuple(frames)

def validate_frame(frame, index, approved_state):
    """Contrôle au point d'envoi : opcode, ordre, données et remplissage exacts."""
    if type(index) is not int or not 0 <= index < 110 or type(frame) is not bytes:
        raise RequestBlocked("Index ou trame invalide.")
    if frame != encode_sequence(approved_state)[index]:
        raise RequestBlocked("Rapport différent du plan explicitement approuvé.")

def differences(before, after):
    changes = []
    for layer in ("default", "fn"):
        a, b = getattr(before, layer), getattr(after, layer)
        for index in range(132):
            old, new = a[4*index:4*index+4], b[4*index:4*index+4]
            if old != new:
                changes.append({"layer": layer, "index": index, "before": old.hex(), "after": new.hex()})
    return changes

def is_editable(raw):
    # Le type 01 (Fn) est structurel ; les autres types opaques sont verrouillés.
    return (len(raw) == 4 and ((raw[0] == 0 and raw[2:] == bytes(2)) or raw[0] == 0x13))

def validate_remapping(before, after, editable_indices):
    if before.macros != after.macros or before.advanced != after.advanced:
        raise RequestBlocked("Les macros et l'avancé doivent rester identiques à la lecture courante.")
    for change in differences(before, after):
        old, new = bytes.fromhex(change["before"]), bytes.fromhex(change["after"])
        if change["index"] not in editable_indices or not is_editable(old):
            raise RequestBlocked("Entrée inconnue ou structurelle : modification interdite.")
        if not is_editable(new):
            raise RequestBlocked("Une affectation inconnue ne peut pas être créée.")

def assign(state, layer, index, raw, editable_indices):
    if layer not in ("default", "fn") or type(index) is not int or index not in editable_indices:
        raise RequestBlocked("Touche absente du clavier éditable.")
    table = getattr(state, layer)
    if type(raw) is not bytes or len(raw) != 4 or not is_editable(table[4*index:4*index+4]) or not (raw[0] == 0 and raw[2:] == bytes(2)):
        raise RequestBlocked("Seules les affectations simples et Par défaut peuvent être choisies.")
    return replace(state, **{layer: table[:4*index] + raw + table[4*index+4:]})
