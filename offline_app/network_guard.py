"""Barrière locale : aucun socket Python, résolution DNS ou accès réseau implicite."""
import sys

_installed=False

def install():
    global _installed
    if _installed:return
    def deny(event,args):
        if event.startswith("socket."):
            raise PermissionError("Clavier Boréal : réseau interdit / network disabled.")
    sys.addaudithook(deny)
    _installed=True
