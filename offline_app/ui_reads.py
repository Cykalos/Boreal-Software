"""Lecture 0E facultative, via le transport existant inchangé."""
from backup import utc_now
from protocol import ReadRequest
from protocol.codec import decode_fn_state,ProtocolError
from transport import ReadOnlyTransport
from .storage import dated_path,write_document,read_document

def collect_fn_bitmap(service):
    """Échec 0E non bloquant ; enrichir uniquement la sauvegarde de cette connexion."""
    if service.state is None:raise ValueError("Connexion vérifiée requise avant lecture 0E.")
    reports=[];device=None;path=dated_path(service.root,"boreal-fn-bitmap")
    log={"artifact_kind":"boreal_fn_bitmap_read","created_at_utc":utc_now(),"reports":reports,
         "status":"in_progress","decoded":None,"indices":[],"warning":None}
    try:
        device=service._open()
        replies=ReadOnlyTransport(device,reports).exchange(ReadRequest.FN_STATE)
        if replies[0][2:5]!=bytes(3):raise ProtocolError("En-tête 0E inattendu.")
        decoded=decode_fn_state(replies[0][1:])
        log.update(status="verified_fn_bitmap",decoded=decoded,indices=decoded["indices"])
    except Exception as exc:
        log.update(status="unavailable",warning=str(exc),indices=[])
    finally:
        if device is not None:
            try:device.close()
            except Exception as exc:
                log["close_warning"]=str(exc)
        log["finished_at_utc"]=utc_now()
        write_document(path,log,exclusive=True)
    if service.last_backup is not None:
        try:
            backup=read_document(service.last_backup)
            if backup.get("artifact_kind")!="boreal_connection_backup":raise ValueError("Sauvegarde de connexion complète requise.")
            backup["fn_bitmap"]=log
            write_document(service.last_backup,backup)
        except Exception as exc:
            log["backup_warning"]=str(exc)
            log["warning"]=log["warning"] or "Le bitmap lu n’a pas pu être ajouté à la sauvegarde."
            write_document(path,log)
    return log
