"""Réassemblage strict d'une couche : pages 0..9, sans dépendance matérielle."""

from .codec import ProtocolError, _check


class LayerPages:
    """Format confirmé H : neuf pages de 56 octets puis une de 24.

    Une variation réelle provoque un diagnostic ; on ne la corrige pas en vol.
    Les doublons identiques sont comptés. Les doublons différents sont fatals.
    """

    def __init__(self, selector: int):
        if type(selector) is not int or selector not in (0x80, 0x82):
            raise ProtocolError("Sélecteur de lecture attendu : 80 ou 82.")
        self.selector = selector
        self._pages: dict[int, bytes] = {}
        self.duplicates = 0

    def add(self, payload: bytes) -> None:
        _check(payload, 0x18)
        if payload[1] != self.selector:
            raise ProtocolError("Réponse d'une autre couche : session incohérente.")
        page = int.from_bytes(payload[2:4], "big")
        if page not in range(10):
            raise ProtocolError(f"Numéro de page hors limites : {page}.")
        expected = 56 if page < 9 else 24
        if payload[4] != expected:
            raise ProtocolError(f"Page {page} : longueur {payload[4]}, attendue {expected}.")
        # Le remplissage de réponse est préservé dans le journal, pas interprété.
        data = payload[5:5 + expected]
        if page in self._pages:
            if self._pages[page] != data:
                raise ProtocolError(f"Deux contenus différents pour la page {page}.")
            self.duplicates += 1
        self._pages[page] = data

    @property
    def missing(self) -> list[int]:
        return [page for page in range(10) if page not in self._pages]

    @property
    def complete(self) -> bool:
        return not self.missing

    def assemble(self) -> bytes:
        if not self.complete:
            raise ProtocolError(f"Couche incomplète ; pages manquantes : {self.missing}.")
        return b"".join(self._pages[page] for page in range(10))
