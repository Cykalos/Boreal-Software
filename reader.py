"""Séquence de lecture conservatrice. Ni restauration, ni application de profil."""

from backup import utc_now
from protocol import (LayerPages, ProtocolError, ReadRequest, decode_capabilities,
                      decode_identification, decode_identification_auxiliary,
                      decode_input, decode_table)
from protocol.requests import EXPECTED_PRODUCT


def new_session() -> dict:
    return {"schema_version": 1, "tool_version": "0.2.1", "created_at_utc": utc_now(),
            "artifact_kind": "tryhard_read_only_diagnostic", "status": "in_progress",
            "scope": "active_profile_default_and_fn_layers_only",
            "configuration_writes": 0, "restoration_ready": False,
            "optional_sections_collected": [],
            "not_backed_up": ["macros", "rgb", "actuation", "socd", "advanced",
                              "dead_band", "calibration", "inactive_profiles"],
            "warnings": ["Format déduit des sources ; validation matérielle à examiner après votre retour.",
                         "L'interprétation de p[4] pour l'identification reste à confirmer.",
                         "Aucun identifiant de transaction firmware connu ; fermer le site officiel et les autres outils."],
            "reads": [], "reports": []}


def _identity(transport) -> dict:
    replies = transport.exchange(ReadRequest.IDENTIFICATION)
    result = decode_identification(decode_input(replies[0]))
    if result["product"] != EXPECTED_PRODUCT:
        raise ProtocolError(f"Produit interne inattendu : {result['product']!r}. Lecture arrêtée.")
    transaction = transport.journal[-1]["transaction"]
    result["auxiliary_reports"] = [
        decode_identification_auxiliary(decode_input(bytes.fromhex(entry["wire_hex"])))
        for entry in transport.journal
        if entry["transaction"] == transaction
        and entry.get("disposition") == "identification_auxiliary_page_1"]
    return result


def collect(transport, session: dict, progress=print) -> None:
    """Garde les lectures déjà réussies dans session même si la suite échoue."""
    progress("Lecture de l'identification (0D)…")
    session["identification"] = _identity(transport)
    progress(f"Produit : {session['identification']['product']} ; firmware : "
             f"{session['identification']['firmware_display']} (interprétation provisoire)")
    progress("Lecture des capacités (01)…")
    session["capabilities"] = decode_capabilities(
        decode_input(transport.exchange(ReadRequest.CAPABILITIES)[0]))

    # Alternance pour distinguer au mieux les deux passages sans nonce matériel.
    for repeat in (1, 2):
        for layer, request, selector in (("default", ReadRequest.DEFAULT_LAYER, 0x80),
                                          ("fn", ReadRequest.FN_LAYER, 0x82)):
            progress(f"Lecture couche {layer}, passage {repeat}/2…")
            pages = LayerPages(selector)
            replies = transport.exchange(request)
            for reply in replies:
                pages.add(decode_input(reply))
            decoded = decode_table(pages.assemble())
            session["reads"].append({"layer": layer, "repeat": repeat,
                                     "transaction": transport.journal[-1]["transaction"],
                                     "page_count": 10, "duplicates": pages.duplicates,
                                     "decoded": decoded})
            progress(f"  10/10 pages, 528 octets, SHA-256 {decoded['sha256']}")

    session["consistency"] = {}
    for layer in ("default", "fn"):
        reads = [item for item in session["reads"] if item["layer"] == layer]
        first, second = (bytes.fromhex(item["decoded"]["table_hex"]) for item in reads)
        equal = first == second
        session["consistency"][layer] = {"equal": equal, "sha256": reads[0]["decoded"]["sha256"]}
        if not equal:
            session["consistency"][layer]["different_indices"] = [
                i for i in range(132) if first[4*i:4*i+4] != second[4*i:4*i+4]]
            raise ProtocolError(f"Les deux lectures de la couche {layer} diffèrent.")

    progress("Contrôle final de l'identité et des capacités…")
    final_identity = _identity(transport)
    session["final_identification"] = final_identity
    if any(final_identity[key] != session["identification"][key]
           for key in ("product", "firmware_raw")):
        raise ProtocolError("L'identification a changé pendant la lecture.")
    final_caps = decode_capabilities(decode_input(transport.exchange(ReadRequest.CAPABILITIES)[0]))
    session["final_capabilities"] = final_caps
    if final_caps["capability_bytes_hex"] != session["capabilities"]["capability_bytes_hex"]:
        raise ProtocolError("Les capacités ont changé pendant la lecture.")
    session.update(status="verified_layers", artifact_kind="tryhard_read_only_backup",
                   finished_at_utc=utc_now())
