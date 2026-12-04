"""Borne des échanges de reconnexion, indépendante de Qt."""
import time

class DeadlineDevice:
    """Borne le temps des échanges d'une reconnexion, sans tuer un thread Qt."""
    def __init__(self,device,deadline):self.device=device;self.deadline=deadline
    def __getattr__(self,name):return getattr(self.device,name)
    def remaining(self):
        remaining=self.deadline-time.monotonic()
        if remaining<=0:raise TimeoutError('Le clavier ne répond pas dans les 10 secondes.')
        return remaining
    def write(self,wire):self.remaining();return self.device.write(wire)
    def read(self,size,timeout):return self.device.read(size,min(timeout,max(1,int(self.remaining()*1000))))

