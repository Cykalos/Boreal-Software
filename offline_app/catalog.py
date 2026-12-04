"""Disposition originale du modèle, légendes AZERTY et libellés lisibles."""
import json
from .paths import ASSETS

KEYS=json.loads((ASSETS/"SXZ66KEYHEARGB.json").read_text(encoding="utf-8"))["keys"]
BY_INDEX={int(k["index"]):k for k in KEYS}
EDITABLE={i for i,k in BY_INDEX.items() if k["code"]!="RotaryKnob"}
USAGES={int(k["hidCode"],16):k["name"].upper() if len(k["name"])==1 else k["name"] for k in KEYS if k["code"] not in ("RotaryKnob","KeyFn")}
USAGES.update({0xE0:"Ctrl",0xE1:"Shift",0xE2:"Alt",0xE3:"Win",0xE4:"RCtrl",0xE5:"RShift",0xE6:"AltGr",0xE7:"RWin",0x2C:"Espace",0x4E:"PgDn"})
USAGES.update({0x3A+i:f"F{i+1}" for i in range(12)})
USAGES.update({0x68+i:f"F{i+13}" for i in range(12)})
MODIFIERS={0xE0:'L-Ctrl',0xE1:'L-Shift',0xE2:'L-Alt',0xE3:'L-Win',0xE4:'R-Ctrl',0xE5:'R-Shift',0xE6:'R-Alt',0xE7:'R-Win'}

def usage_label(usage,language='fr'):
    if usage in MODIFIERS:return MODIFIERS[usage]
    if usage==0x29:return 'Échap' if language=='fr' else 'Esc'
    if usage==0x2C:return 'Espace' if language=='fr' else 'Space'
    return USAGES.get(usage,f'HID {usage:02X}')

def combination_label(raw,language='fr'):
    from protocol.combinations import decode_combination
    try:return '+'.join(usage_label(x,language) for x in decode_combination(raw))
    except ValueError:return raw.hex(' ').upper()

def describe(raw, language="fr"):
    if raw==bytes(4): return "Par défaut" if language=="fr" else "Firmware default"
    if raw[0]==0 and raw[2:]==bytes(2):
        text=USAGES.get(raw[1],f"HID {raw[1]:02X}")
        return text.replace("Espace","Space") if language=="en" else text
    if raw[0]==0x13:
        return combination_label(raw,language)
    if raw==bytes.fromhex("01000000"): return "Fn"
    return raw.hex(" ").upper()

def assignment_groups():
    # Pour A en AZERTY, envoyer l'usage physique Q/0x14, pas A/0x04.
    letters={k["name"][0].upper():int(k["hidCode"],16) for k in KEYS if len(k["name"])==1 and k["name"].isalpha() or k["name"]=="e€"}
    base=[(chr(letter),letters[chr(letter)]) for letter in range(65,91)]
    base += [(k["name"],int(k["hidCode"],16)) for k in KEYS if k["code"].startswith("Digit") or k["code"] in ("Minus","Equal","BracketLeft","BracketRight","Backslash","Quote","Comma","Period","Slash")]
    ext=[("Esc",0x29),("Tab",0x2B),("Caps",0x39),("Back",0x2A),("Enter",0x28),("Space",0x2C),
         ("L-Ctrl",0xE0),("R-Ctrl",0xE4),("L-Shift",0xE1),("R-Shift",0xE5),("L-Alt",0xE2),("R-Alt",0xE6),
         ("L-Win",0xE3),("R-Win",0xE7),("Menu",0x65),("←",0x50),("↑",0x52),("→",0x4F),("↓",0x51),
         ("PrtSc",0x46),("ScrLk",0x47),("Pause",0x48),("Ins",0x49),("Home",0x4A),("Del",0x4C),("End",0x4D),("PgUp",0x4B),("PgDn",0x4E)]
    ext += [(f"F{i+1}",0x3A+i) for i in range(12)]+[(f"F{i+13}",0x68+i) for i in range(12)]
    ext += [("NumLock",0x53),("Num /",0x54),("Num *",0x55),("Num −",0x56),("Num +",0x57),("Num ↵",0x58)]
    ext += [(f"Num {i}",0x58+i) for i in range(1,10)]+[("Num 0",0x62),("Num .",0x63),("<> ISO",0x64)]
    return base,ext
