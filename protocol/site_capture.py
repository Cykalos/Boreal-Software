"""Deux séquences immuables issues d'une capture précise ; aucun encodeur libre."""

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from . import LayerPages, ProtocolError, decode_identification, decode_table
from .requests import RequestBlocked
from .identical import DEFAULT_TABLE_SHA256

CAPTURE_PATH = Path(__file__).resolve().parents[1]/"analysis/captures/logtryhard.txt"
CAPTURE_SHA256 = "fac807acff599b9c77dac4c2ce67f3bc6615f99cccd321e05b56d98101235a65"
ORIGINAL_SEQUENCE_SHA256 = "8ba5f7dfca849bedc7fe15b27512eabc35e9b205c4f2bac2b790a03298e3d5f2"
MODIFIED_SEQUENCE_SHA256 = "aae96899a5cb2ceef0b1947b796fcaa15bb85cae18e14e8bb8ae763bf4948e72"
OFFSETS_SHA256 = "aa648a1078d17657d6f4bbe11e07c69020a75e5ca8f0d9b7dcbc72ec6f677508"
SPARSE_SHA256 = "966267c598d0b809a09a31499e1e27800d550a640d92a20642d0f65ca786be30"
MODIFIED_SPARSE_SHA256 = "1f48fbc3392472fa1f3013165fbc19f02c3a26684f5d37e2fb8634b6e1e0987d"


@dataclass(frozen=True)
class CapturedRead:
    label: str
    frame: bytes
    responses: tuple[bytes, ...]


@dataclass(frozen=True)
class SitePlan:
    source_sha256: str
    original: tuple[bytes, ...]
    modified: tuple[bytes, ...]
    source_seqs: tuple[int, ...]
    offsets_ms: tuple[float, ...]
    reads: tuple[CapturedRead, ...]
    captured_before_apply_readback: bytes
    raw_original: bytes
    raw_expected: bytes
    overrides_original: bytes
    overrides_modified: bytes


def sha(data):
    return hashlib.sha256(data).hexdigest()


def assemble_macros(replies, slot):
    """Cinq pages 58/58/58/58/24, sans interpréter une macro non vide."""
    pages = {}
    for wire in replies:
        if type(wire) is not bytes or len(wire) != 64 or wire[:3] != bytes([1, 0x19, 0x80+slot]):
            raise ProtocolError("Réponse de macro inattendue.")
        page = int.from_bytes(wire[3:5], "big")
        count = 24 if page == 4 else 58
        if page not in range(5) or wire[5] != count:
            raise ProtocolError("Page/longueur de macro incorrecte.")
        if page in pages and pages[page] != wire:
            raise ProtocolError("Pages de macro contradictoires.")
        pages[page] = wire
    if set(pages) != set(range(5)):
        raise ProtocolError("Macro incomplète.")
    return b"".join(pages[p][6:6+pages[p][5]] for p in range(5))


def assemble_advanced(replies):
    """Quarante enregistrements lus de 40 octets ; écritures capturées de 50."""
    pages = {}
    for wire in replies:
        if type(wire) is not bytes or len(wire) != 64 or wire[:3] != b"\x01\x22\x80":
            raise ProtocolError("Réponse avancée inattendue.")
        slot = int.from_bytes(wire[3:5], "big")
        if slot not in range(40) or wire[5] != 40:
            raise ProtocolError("Emplacement/longueur avancée incorrecte.")
        if slot in pages and pages[slot] != wire:
            raise ProtocolError("Emplacements avancés contradictoires.")
        pages[slot] = wire
    if set(pages) != set(range(40)):
        raise ProtocolError("Lecture avancée incomplète.")
    return b"".join(pages[i][6:46] for i in range(40))


def load_site_plan(path=CAPTURE_PATH):
    raw = Path(path).read_bytes()
    if sha(raw) != CAPTURE_SHA256:
        raise RequestBlocked("Capture différente du fichier précisément analysé et autorisé.")
    doc = json.loads(raw.decode("utf-8-sig"))
    if doc["status"] != {"active": False, "events": 747, "reports": 740, "devices": 1,
                          "pendingCalls": 0, "loggerErrors": 0, "hooksIntact": True}:
        raise RequestBlocked("Observation navigateur incomplète.")
    events = doc["events"]
    if [e["seq"] for e in events] != list(range(1, 748)):
        raise RequestBlocked("Séquences du journal incohérentes.")
    def wire(e):
        payload = bytes.fromhex(e["payloadHex"])
        value = bytes.fromhex(e["reportIdPrefixedHex"])
        if len(payload) != 63 or e["reportId"] != 1 or value != b"\x01"+payload:
            raise RequestBlocked("Cadrage de capture incompatible.")
        return value
    outs = [e for e in events if e["kind"] == "report" and e["direction"] == "OUT" and 377 <= e["seq"] <= 596]
    if len(outs) != 111 or any(e["method"] != "sendReport" or e["outcome"] != "fulfilled" for e in outs):
        raise RequestBlocked("Séquence Appliquer incompatible.")
    original = tuple(wire(e) for e in outs)
    if sha(b"".join(original)) != ORIGINAL_SEQUENCE_SHA256:
        raise RequestBlocked("Octets de la séquence d'origine incorrects.")
    changed = list(original)
    if outs[58]["seq"] != 492 or original[58][26:30] != bytes.fromhex("13e72c00"):
        raise RequestBlocked("PgDn absent de l'emplacement autorisé.")
    changed[58] = original[58][:26]+bytes(4)+original[58][30:]
    modified = tuple(changed)
    if sha(b"".join(modified)) != MODIFIED_SEQUENCE_SHA256:
        raise RequestBlocked("Modification autre que la suppression de la surcharge PgDn.")
    offsets = tuple(round(e["t_ms"]-outs[0]["t_ms"], 3) for e in outs)
    if sha(json.dumps(offsets, separators=(",", ":")).encode()) != OFFSETS_SHA256:
        raise RequestBlocked("Horodatages du plan modifiés.")
    reads = []
    labels = {5: "identity", 8: "capabilities", 118: "default", 129: "fn", 72: "advanced"}
    labels.update({12+6*i: f"macro_{i}" for i in range(10)})
    for seq, label in labels.items():
        e = events[seq-1]
        replies = []
        for reply in events[seq:]:
            if reply["kind"] == "report" and reply["direction"] == "OUT":
                break
            if reply["kind"] == "report" and reply["direction"] == "IN":
                replies.append(wire(reply))
        reads.append(CapturedRead(label, wire(e), tuple(replies)))
    lookup = {r.label: r for r in reads}
    effective = {}
    for label, selector in (("default", 0x80), ("fn", 0x82)):
        pages = LayerPages(selector)
        for frame in lookup[label].responses:
            pages.add(frame[1:])
        effective[label] = pages.assemble()
    if sha(effective["default"]) != DEFAULT_TABLE_SHA256 or any(effective["fn"]):
        raise RequestBlocked("Tables lues dans la capture incompatibles.")
    for i in range(10):
        if any(assemble_macros(lookup[f"macro_{i}"].responses, i)):
            raise RequestBlocked("La capture contient une macro non vide : aucun rejeu autorisé.")
    if any(assemble_advanced(lookup["advanced"].responses)):
        raise RequestBlocked("La capture contient une entrée avancée non vide.")
    overrides = b"".join(f[6:6+f[5]] for f in original if f[1:3] == b"\x18\x00")
    patched = b"".join(f[6:6+f[5]] for f in modified if f[1:3] == b"\x18\x00")
    if sha(overrides) != SPARSE_SHA256 or patched[412:416] != bytes(4):
        raise RequestBlocked("Table de surcharges incompatible.")
    if sha(patched) != MODIFIED_SPARSE_SHA256:
        raise RequestBlocked("Relecture creuse attendue incompatible.")
    return SitePlan(CAPTURE_SHA256, original, modified, tuple(e["seq"] for e in outs), offsets,
                    tuple(reads), effective["default"], overrides, patched, overrides, patched)


@lru_cache(maxsize=1)
def trusted_site_plan():
    return load_site_plan()


def validate_site_plan(plan):
    if type(plan) is not SitePlan or plan != trusted_site_plan():
        raise RequestBlocked("Seuls les deux plans immuables de la capture validée sont autorisés.")


def validate_site_frame(frame, index, variant, plan):
    validate_site_plan(plan)
    if type(frame) is not bytes or type(index) is not int or index not in range(111) or variant not in ("apply", "restore"):
        raise RequestBlocked("Position/variante de rejeu interdite.")
    expected = plan.modified if variant == "apply" else plan.original
    if frame != expected[index]:
        raise RequestBlocked("Trame différente de la capture ou de l'unique modification autorisée.")
