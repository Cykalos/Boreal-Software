"""Orchestration indépendante de Qt : sauvegarde avant toute écriture et double contrôle."""
import json
from pathlib import Path
from backup import utc_now
from protocol.remap import Snapshot, differences, encode_sequence, validate_remapping
from transport import discover, choose_device
from .transport import RemapTransport
from .storage import dated_path, write_document, load_snapshot
from .paths import ASSETS
from .compatibility import FirmwareRegistry,verify_structure

class KeyboardService:
    def __init__(self, root, *, hid_module=None, progress=lambda x: None, transport_factory=RemapTransport,registry=None):
        self.root=Path(root); self.hid_module=hid_module; self.progress=progress
        self.transport_factory=transport_factory
        self.choice=None; self.state=None; self.identity=None; self.capabilities=None
        self.last_backup=None; self.last_journal=None; self.uncertain=False
        self.registry=registry or FirmwareRegistry(root)
        self.fn_structure_verified=False
        self.read_deadline=None
        self.offsets=json.loads((ASSETS/"send_offsets.json").read_text(encoding="utf-8"))
        self.editable_indices={int(k["index"]) for k in json.loads((ASSETS/"SXZ66KEYHEARGB.json").read_text(encoding="utf-8"))["keys"] if k["code"]!="RotaryKnob"}

    def _open(self):
        if self.hid_module is None:
            import hid
            self.hid_module=hid
        choices,_=discover(self.hid_module)
        if self.choice is None:
            choice=choose_device(choices)
        else:
            matched=[c for c in choices if c.metadata["path_sha256"]==self.choice.metadata["path_sha256"]]
            choice=choose_device(matched)
        device=self.hid_module.device()
        try: device.open_path(choice.path)
        except Exception:
            device.close(); raise
        self.choice=choice
        if self.read_deadline is not None:
            from .deadline import DeadlineDevice
            return DeadlineDevice(device,self.read_deadline)
        return device

    def _record(self, prefix):
        path=dated_path(self.root,prefix)
        data={"schema_version":1,"artifact_kind":"boreal_operation_journal","created_at_utc":utc_now(),
              "status":"in_progress","restoration_required":False,"reports":[]}
        write_document(path,data,exclusive=True)
        self.last_journal=path
        return path,data,lambda:write_document(path,data)

    def _backup(self,state,identity,caps,reports,prefix="boreal-connect"):
        path=dated_path(self.root,prefix)
        data={"schema_version":1,"artifact_kind":"boreal_connection_backup","created_at_utc":utc_now(),
              "snapshot":state.as_dict(),"identity":identity,"capabilities":caps,
              "device":self.choice.metadata,"reports":list(reports),"status":"verified_full_snapshot"}
        write_document(path,data,exclusive=True)
        self.last_backup=path
        return path

    def connect(self):
        self.fn_structure_verified=False
        path,log,checkpoint=self._record("boreal-read")
        device=None
        try:
            device=self._open()
            transport=self.transport_factory(device,log["reports"],checkpoint=checkpoint,progress=self.progress,offsets=self.offsets,validated_firmwares=self.registry.versions)
            state,identity,caps=transport.read_snapshot()
            backup=self._backup(state,identity,caps,log["reports"])
            self.state,self.identity,self.capabilities=state,identity,caps
            self.uncertain=False
            log.update(status="verified_full_snapshot",snapshot=state.as_dict(),backup=str(backup),identity=identity)
            return state
        except Exception as exc:
            self.state=None
            log.update(status="failed",error=str(exc)); raise
        finally:
            if device is not None: device.close()
            log["finished_at_utc"]=utc_now(); checkpoint()

    @property
    def firmware_validated(self):
        return bool(self.identity and self.identity.get('firmware_raw') in self.registry.versions)

    def compatibility_test(self,confirmation):
        if confirmation!='COMPATIBILITE':raise ValueError('Confirmation explicite du test requise.')
        path,log,checkpoint=self._record('boreal-compatibility')
        operation=None
        try:
            from .ui_reads import collect_fn_bitmap
            bitmap=collect_fn_bitmap(self)
            log['fn_bitmap']=bitmap;checkpoint()
            self.fn_structure_verified=bitmap['status']=='verified_fn_bitmap'
            if not self.fn_structure_verified:raise ValueError('Structure 0E non vérifiée : aucun essai autorisé.')
            result=self.apply(self.state,'OUI',compatibility_probe=True,confirmation_method='compatibility_review_checkbox')
            operation=self.last_journal
            log.update(status='compatibility_verified',operation_journal=str(operation),identity=self.identity)
            checkpoint();self.registry.approve(self.identity['firmware_raw'],path)
            return result
        except Exception as exc:
            if self.last_journal!=path:operation=self.last_journal
            log.update(status='failed',error=str(exc),operation_journal=str(operation) if operation else None,restoration_required=self.uncertain);raise
        finally:
            log['finished_at_utc']=utc_now();checkpoint();self.last_journal=path

    def apply(self,target,confirmation,*,restore=False,compatibility_probe=False,confirmation_method='literal_oui'):
        if confirmation!="OUI": raise ValueError("Confirmation OUI requise.")
        if self.state is None: raise ValueError("Connexion requise.")
        baseline=self.state
        if target.firmware!=baseline.firmware:raise ValueError('Instantané d’un autre firmware : restauration refusée avant écriture.')
        if not self.firmware_validated and not (compatibility_probe and self.fn_structure_verified and target==baseline):
            raise ValueError('Firmware non vérifié : écriture bloquée ; contrôle de compatibilité requis.')
        if self.uncertain and not restore: raise ValueError("État incertain : reconnecter et relire, ou restaurer une sauvegarde.")
        if not restore: validate_remapping(baseline,target,self.editable_indices)
        path,log,checkpoint=self._record("boreal-restore" if restore else "boreal-apply")
        log.update(confirmation_oui=True,confirmation_method=confirmation_method,mode="restore" if restore else "apply",expected=target.as_dict(),
                   differences=differences(baseline,target),approved_frames_hex=[f.hex() for f in encode_sequence(target)])
        checkpoint(); device=None; transport=None
        try:
            device=self._open()
            transport=self.transport_factory(device,log["reports"],checkpoint=checkpoint,progress=self.progress,offsets=self.offsets,validated_firmwares=self.registry.versions,compatibility_probe=compatibility_probe)
            # Une passe : comparée octet pour octet à l'état déjà vérifié deux fois.
            current,identity,caps=transport.read_snapshot(passes=2 if compatibility_probe else 1)
            if identity['firmware_raw']!=self.identity['firmware_raw']:raise ValueError('Firmware changé depuis la connexion : arrêt avant écriture.')
            if compatibility_probe:log['structure_before']=verify_structure(log['reports'])
            if current!=baseline:
                # Aucun envoi de configuration si le diff approuvé n'est plus courant.
                raise ValueError("Configuration modifiée depuis l’affichage du diff ; reconnecter pour un nouveau contrôle.")
            backup=self._backup(current,identity,caps,log["reports"],"boreal-before-write")
            log.update(before=current.as_dict(),backup=str(backup),restoration_required=True,status="sending")
            log['compatibility_probe']=compatibility_probe
            checkpoint()
            self.progress("Envoi des 110 rapports / Sending 110 reports…")
            log["acks"]=transport.send_approved(target,confirmation)
            self.progress("Vérification complète après écriture / Full post-write check…")
            # Une passe : comparée octet pour octet au plan approuvé.
            actual,identity,caps=transport.read_snapshot(passes=2 if compatibility_probe else 1)
            if compatibility_probe:log['structure_after']=verify_structure(log['reports'])
            log["after"]=actual.as_dict()
            if actual!=target:
                log["unexpected_differences"]=differences(target,actual)
                raise ValueError("Relecture différente du plan approuvé ; restauration proposée.")
            self.state,self.identity,self.capabilities=actual,identity,caps
            self.uncertain=False
            log.update(status="restored_verified" if restore else "applied_verified",restoration_required=False)
            return actual
        except Exception as exc:
            self.uncertain=bool(transport and transport.write_started)
            log.update(status="failed",error=str(exc),restoration_required=self.uncertain)
            raise
        finally:
            if device is not None: device.close()
            log["finished_at_utc"]=utc_now(); checkpoint()

    def restore(self,path,confirmation):
        target=load_snapshot(path)
        return self.apply(target,confirmation,restore=True)
