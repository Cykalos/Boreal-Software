"""Réponses SYNTHÉTIQUES dérivées des vecteurs M ; jamais des captures H."""

from collections import deque
import json
from pathlib import Path

from protocol import ReadRequest, validate_output
from protocol.requests import PRODUCT_ID, USAGE, USAGE_PAGE, VENDOR_ID

ROOT = Path(__file__).resolve().parents[1]
VECTORS = json.loads((ROOT / "analysis/synthetic_vectors.json").read_text(encoding="utf-8"))["vectors"]


def wire(payload) -> bytes:
    return bytes([1]) + bytes(payload)


def identity(product="SXZ66KEYHEARGB", version="V1_2_3") -> bytes:
    text = f"a,b,c,d,{product},{version}".encode("utf-8")
    payload = bytearray(63)
    payload[0], payload[4] = 0x0D, 5 + len(text)
    payload[5:5+len(text)] = text
    return wire(payload)


def capabilities(flags17=0, flags18=0, socd=0, state=0) -> bytes:
    payload = bytearray(63)
    payload[0], payload[14], payload[17], payload[18], payload[22] = 1, socd, flags17, flags18, state
    return wire(payload)


def layer_frames(selector=0x80) -> list[bytes]:
    # On transforme des vecteurs d'écriture déjà existants en RÉPONSES fictives.
    # Aucun encodeur d'écriture n'est utilisé par ces tests de lecture.
    name = "write_default_synthetic" if selector == 0x80 else "write_fn_synthetic"
    result = []
    for item in VECTORS[name]:
        payload = bytearray(item["payload"])
        payload[1] = selector
        result.append(wire(payload))
    return result


class Clock:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value


class FakeDevice:
    def __init__(self, *, fault=None, clock=None):
        self.queue = deque()
        self.outputs = []
        self.opened = False
        self.closed = False
        self.fault = fault
        self.clock = clock
        self.layer_reads = 0

    def open_path(self, path):
        self.opened = True

    def close(self):
        self.closed = True

    def read(self, size, timeout_ms):
        if self.queue:
            if self.clock:
                self.clock.value += 0.001
            return list(self.queue.popleft())
        if self.clock:
            self.clock.value += timeout_ms / 1000
        return []

    def write(self, data):
        request = validate_output(data)
        self.outputs.append(bytes(data))
        if self.fault == "disconnect":
            raise OSError("Déconnexion fictive")
        if self.fault == "short_output":
            return 12
        if self.fault == "silence":
            return 64
        if request is ReadRequest.IDENTIFICATION:
            self.queue.append(identity(product="AUTRE" if self.fault == "wrong_product" else "SXZ66KEYHEARGB"))
        elif request is ReadRequest.CAPABILITIES:
            changed = self.fault == "capabilities_changed" and len(self.outputs) > 4
            self.queue.append(capabilities(flags17=8 if changed else 0))
        elif request is ReadRequest.FN_STATE:
            p = bytearray(63)
            p[0], p[4] = 0x0E, 22
            self.queue.append(wire(p))
        else:
            self.layer_reads += 1
            frames = layer_frames(0x80 if request is ReadRequest.DEFAULT_LAYER else 0x82)
            if self.fault == "missing_page":
                frames.pop(2)
            if self.fault == "truncated":
                frames[0] = frames[0][:-1]
            if self.fault == "inconsistent" and self.layer_reads == 3:
                changed = bytearray(frames[0])
                changed[6] ^= 1
                frames[0] = bytes(changed)
            self.queue.append(capabilities())  # État spontané, qui reste journalisé.
            self.queue.extend(reversed(frames))
            self.queue.append(frames[-1])  # Doublon identique volontaire.
        return 64


class FakeHid:
    __version__ = "SYNTHETIC-TEST-ONLY"

    def __init__(self, fault=None):
        self.backend = FakeDevice(fault=fault)
        self.enumerations = 0
        self.device_calls = 0

    def enumerate(self, vid, pid):
        self.enumerations += 1
        return [{"path": b"fake-test-path", "vendor_id": VENDOR_ID, "product_id": PRODUCT_ID,
                 "usage_page": USAGE_PAGE, "usage": USAGE, "interface_number": 2,
                 "serial_number": "DO-NOT-EXPORT", "bus_type": 1}]

    def device(self):
        self.device_calls += 1
        return self.backend
