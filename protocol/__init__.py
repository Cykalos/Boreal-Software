"""Codec pur du protocole Tryhard : aucune dépendance HID ni réseau."""

from .codec import (ProtocolError, decode_capabilities, decode_fn_state, decode_identification_auxiliary,
                    decode_identification, decode_input, decode_table)
from .pages import LayerPages
from .requests import ReadRequest, encode_request, validate_output

__all__ = ["ProtocolError", "ReadRequest", "encode_request", "validate_output",
           "decode_input", "decode_identification", "decode_capabilities",
           "decode_fn_state", "decode_table", "decode_identification_auxiliary", "LayerPages"]
