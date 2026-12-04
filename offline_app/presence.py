"""Présence USB : énumération seule, reconnexion en lecture, jamais de renvoi."""
import time
from PySide6.QtCore import QObject,QTimer
from PySide6.QtWidgets import QMessageBox
from transport import discover

from .deadline import DeadlineDevice

class PresenceController(QObject):
    def __init__(self,window):
        super().__init__(window);self.window=window;self.active=False;self.missing=False;self.expected=None;self.pending_restore=None
        # Connexion automatique : lecture seule ; bloquée après un échec
        # jusqu'au débranchement du clavier (pas de boucle d'essais).
        self.auto_enabled=True;self.auto_blocked=False
        self.timer=QTimer(self);self.timer.setInterval(1500);self.timer.timeout.connect(self.poll)
        if not window.demo:
            self.timer.start();QTimer.singleShot(300,self.poll)
    def connected(self):
        self.active=True;self.missing=False;self.expected=dict(self.window.service.identity or {})
    def present(self,load=False):
        service=self.window.service
        if service.hid_module is None and load:
            import hid
            service.hid_module=hid
        if service.hid_module is None:return False
        choices,_=discover(service.hid_module)
        if len(choices)!=1:return False
        return True
    def poll(self):
        if self.window.demo:return
        if not self.active:
            self.auto_poll();return
        try:present=self.present()
        except Exception:present=False
        if not present:self.detached()
        elif self.missing and not self.window.busy:self.reconnect()
    def auto_poll(self):
        w=self.window
        if not self.auto_enabled or w.busy or w.state is not None:return
        try:present=self.present(load=True)
        except Exception:present=False
        if not present:self.auto_blocked=False;return
        if self.auto_blocked:return
        self.auto_blocked=True  # un seul essai par branchement
        w.connect_device(auto=True)
    def auto_failed(self,message):
        w=self.window
        w.welcome_status.setText(('Connexion automatique impossible : '+message+' — fermez le site Tryhard puis cliquez sur « Connecter le clavier », ou débranchez/rebranchez.') if w.language=='fr' else ('Automatic connection failed: '+message+' — close the Tryhard site, then click “Connect keyboard”, or unplug/replug.'))
    def detached(self):
        w=self.window
        if not self.missing:
            self.missing=True
            if w.operation_kind in ('apply','restore','compatibility'):self.pending_restore=w.service.last_backup
        w.service.state=None;w.connection_error=False
        w.disconnect_banner.setText('Clavier déconnecté' if w.language=='fr' else 'Keyboard disconnected');w.disconnect_banner.show();w.clear_selection();w.refresh()
    def reconnect(self):
        w=self.window;self.missing=False
        w.disconnect_banner.setText('Reconnexion et sauvegarde en lecture seule…' if w.language=='fr' else 'Reconnecting and backing up, read only…')
        expected=self.expected
        def callback(progress):
            w.service.choice=None;w.service.read_deadline=time.monotonic()+10
            try:
                state=w._connect_snapshot(progress)
                if expected and any(w.service.identity.get(k)!=expected.get(k) for k in ('product','firmware_raw')):
                    raise ValueError('Identité différente après rebranchement : connexion refusée.')
                return state
            finally:w.service.read_deadline=None
        def complete(state):
            w.state=w.baseline=state;self.connected();w.disconnect_banner.hide();w.screens.setCurrentIndex(1)
            w.status.setText('Clavier reconnecté et sauvegardé' if w.language=='fr' else 'Keyboard reconnected and backed up')
            if self.pending_restore:
                backup=self.pending_restore;self.pending_restore=None
                if QMessageBox.question(w,w.t('restore'),'Écriture interrompue : aucun renvoi automatique. Restaurer la sauvegarde précédente ?' if w.language=='fr' else 'Interrupted write: nothing was resent. Restore the previous backup?')==QMessageBox.StandardButton.Yes:w.restore_path(backup)
        w.run_job(callback,complete,kind='reconnect')
    def failed(self,message):
        self.active=False;self.auto_blocked=True;self.window.service.state=None;self.window.screens.setCurrentIndex(0)
        self.window.disconnect_banner.hide();self.window.welcome_status.setText('Reconnexion impossible : '+message if self.window.language=='fr' else 'Reconnection failed: '+message)
