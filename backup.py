"""Documents JSON locaux, intégrité vérifiable, jamais écrasés implicitement."""

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def seal(data: dict) -> dict:
    """SHA-256 du contenu JSON canonique, sans le champ d'intégrité lui-même."""
    return {"data": data, "integrity": {
        "algorithm": "sha256", "scope": "data_canonical_json_utf8",
        "canonicalization": "json_sort_keys_compact_ensure_ascii_false_no_nan",
        "sha256": hashlib.sha256(canonical(data)).hexdigest()}}


def verify(document: dict) -> bool:
    try:
        integrity = document["integrity"]
        return (integrity["algorithm"] == "sha256"
                and integrity["scope"] == "data_canonical_json_utf8"
                and hmac.compare_digest(integrity["sha256"],
                                        hashlib.sha256(canonical(document["data"])).hexdigest()))
    except (KeyError, TypeError, ValueError):
        return False


def write_reserved(handle, data: dict) -> dict:
    """Le CLI réserve avec 'x' AVANT d'ouvrir le clavier ; une seule écriture finale."""
    document = seal(data)
    json.dump(document, handle, ensure_ascii=False, indent=2, allow_nan=False)
    handle.write("\n")
    handle.flush()
    os.fsync(handle.fileno())
    return document
