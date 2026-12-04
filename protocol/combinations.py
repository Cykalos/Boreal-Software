"""Type 13 : trois usages HID au maximum, sans ajout de commande USB."""
from dataclasses import replace
from .codec import ProtocolError
from .remap import is_editable,validate_remapping

def decode_combination(raw):
    """Lire les usages tels qu'ils sont stockés, sans réordonner la sauvegarde."""
    if type(raw) is not bytes or len(raw)!=4 or raw[0]!=0x13:raise ProtocolError('Combinaison type 13 de quatre octets requise.')
    values=tuple(x for x in raw[1:] if x)
    if not values or raw[1:]!=bytes(values).ljust(3,b'\0') or len(set(values))!=len(values):
        raise ProtocolError('Combinaison vide, doublonnée ou remplissage non reconnu ; données à préserver.')
    return values

def encode_combination(values):
    """Partition stable : modificateurs dans l'ordre choisi, puis usages normaux."""
    values=tuple(values)
    if any(type(x) is not int or not 1<=x<=255 for x in values):raise ProtocolError('Usage HID non nul sur un octet requis.')
    if len(set(values))!=len(values):raise ProtocolError('Une touche ne peut pas apparaître deux fois.')
    if not 1<=len(values)<=3:raise ProtocolError('Choisissez de 1 à 3 touches.')
    ordered=tuple(x for x in values if 0xE0<=x<=0xE7)+tuple(x for x in values if not 0xE0<=x<=0xE7)
    return bytes([0x13])+bytes(ordered).ljust(3,b'\0')

def stage_combination(state,layer,index,values,editable_indices):
    """Changer une entrée locale ; le pipeline existant valide ensuite l'instantané."""
    if layer not in ('default','fn') or type(index) is not int or index not in editable_indices:raise ProtocolError('Touche non éditable.')
    table=getattr(state,layer)
    if not is_editable(table[4*index:4*index+4]):raise ProtocolError('Type inconnu ou structurel : entrée préservée.')
    raw=encode_combination(values)
    target=replace(state,**{layer:table[:4*index]+raw+table[4*index+4:]})
    validate_remapping(state,target,editable_indices)
    return target
