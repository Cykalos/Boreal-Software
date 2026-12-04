"""Observation de progression sans changer le codec, la cadence ou les ACK."""
from .transport import RemapTransport

class ProgressDevice:
    def __init__(self,device,owner):self.device=device;self.owner=owner;self.sent=0
    def __getattr__(self,name):return getattr(self.device,name)
    def write(self,wire):
        result=self.device.write(wire)
        if result==64 and self.owner.in_batch and self.owner.write_started:
            self.sent+=1;self.owner.progress(f'Envoi {self.sent}/110')
            if self.sent==110:self.owner.progress('Accusés de réception / Acknowledgements')
        return result

class ObservedTransport(RemapTransport):
    def __init__(self,device,journal,**kwargs):
        super().__init__(device,journal,**kwargs);self.in_batch=False;self._device=ProgressDevice(device,self)
    def send_approved(self,state,confirmation):
        self.in_batch=True;self.progress('Envoi 0/110')
        try:return super().send_approved(state,confirmation)
        finally:self.in_batch=False
    def read_snapshot(self,passes=2):
        callback=self.progress
        if self.write_started:
            def progress(message):
                if 'Lecture complète' in message:callback('Relecture '+message.split()[2])
            self.progress=progress
        try:return super().read_snapshot(passes)
        finally:self.progress=callback
