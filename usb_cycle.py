"""Observation de présence USB pendant la pause, sans ouvrir de canal HID."""

import threading
import time

from transport import discover, TransportError


class UsbCycleMonitor:
    """Échantillonne l'énumération ; mesure logicielle, pas mesure électrique."""

    def __init__(self, hid_module, path_sha256: str, *, clock=time.monotonic, interval=0.25):
        self._hid = hid_module
        self._path_sha256 = path_sha256
        self._clock = clock
        self._interval = interval
        self._stop = threading.Event()
        self._thread = None
        self._events = []
        self._error = None

    def _sample(self):
        choices, _ = discover(self._hid)
        present = any(c.metadata.get("path_sha256") == self._path_sha256 for c in choices)
        if not self._events or self._events[-1]["present"] != present:
            self._events.append({"present": present, "monotonic_seconds": self._clock()})

    def _run(self):
        try:
            while not self._stop.wait(self._interval):
                self._sample()
        except Exception as exc:
            self._error = {"type": type(exc).__name__, "message": str(exc)}

    def start(self):
        self._sample()
        if not self._events[0]["present"]:
            raise TransportError("Clavier déjà absent avant la pause : cycle de déconnexion non observable.")
        self._thread = threading.Thread(target=self._run, name="tryhard-usb-presence", daemon=True)
        self._thread.start()

    def stop(self) -> dict:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            if self._thread.is_alive():
                raise TransportError("Énumération USB encore active : aucun nouvel appareil ouvert.")
        if self._error is None:
            try:
                self._sample()
            except Exception as exc:
                self._error = {"type": type(exc).__name__, "message": str(exc)}
        events = list(self._events)
        cycles = []
        absent_at = None
        for event in events:
            if not event["present"]:
                absent_at = event["monotonic_seconds"]
            elif absent_at is not None:
                cycles.append(event["monotonic_seconds"] - absent_at)
                absent_at = None
        valid = (self._error is None and len(cycles) == 1 and cycles[0] >= 10
                 and bool(events) and events[-1]["present"])
        return {"observation_method": "hid_enumeration_sampling", "poll_interval_seconds": self._interval,
                "events": events, "completed_absence_seconds": cycles,
                "minimum_required_seconds": 10, "cycle_observed_at_least_10s": valid,
                "monitor_error": self._error,
                "timing_limit": "Durée échantillonnée, incertitude de l'ordre de l'intervalle ; alimentation électrique non mesurée."}
