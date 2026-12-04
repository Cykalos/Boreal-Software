"""Construit le .ico original depuis notre SVG, sans logo tiers ni dépendance image."""
import struct
from pathlib import Path
from PySide6.QtCore import QByteArray,QBuffer,QIODevice
from PySide6.QtGui import QGuiApplication,QImage,QPainter
from PySide6.QtSvg import QSvgRenderer

root=Path(__file__).resolve().parents[1]
app=QGuiApplication([])
renderer=QSvgRenderer(str(root/"assets/boreal.svg"))
payloads=[]
for size in (16,24,32,48,64,128,256):
    image=QImage(size,size,QImage.Format.Format_ARGB32); image.fill(0)
    painter=QPainter(image); renderer.render(painter); painter.end()
    array=QByteArray(); buffer=QBuffer(array); buffer.open(QIODevice.OpenModeFlag.WriteOnly); image.save(buffer,"PNG")
    payloads.append((size,bytes(array)))
offset=6+16*len(payloads); header=struct.pack("<HHH",0,1,len(payloads)); entries=[]
for size,data in payloads:
    entries.append(struct.pack("<BBBBHHII",size%256,size%256,0,0,1,32,len(data),offset)); offset+=len(data)
(root/"assets/boreal.ico").write_bytes(header+b"".join(entries)+b"".join(data for _,data in payloads))
