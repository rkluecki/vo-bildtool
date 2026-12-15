"""Freigegebene Prüfkonfiguration ohne Umgebungsänderungen verifizieren."""
import sys
import struct
import tkinter
from PIL import features
import PIL
from pathlib import Path
import hashlib
import platform

def pruefen():
    erwartet={"Python":"3.15.2","Pillow":"13.0.0","Tk":"9.0","Tcl":"9.0.4",
              "libjpeg_turbo":"3.2.0","libtiff":"4.7.2","littlecms2":"2.19",
              "System":"Windows","Bit":64}
    aktuell={"Python":platform.python_version(),"Pillow":PIL.__version__,
             "Tk":str(tkinter.TkVersion),"Tcl":tkinter.Tcl().eval("info patchlevel"),
             "System":platform.system(),"Bit":struct.calcsize("P")*8}
    for k in ("libjpeg_turbo","libtiff","littlecms2"):
        aktuell[k]=features.version(k)
    print(sys.executable,platform.platform(),aktuell)
    if aktuell!=erwartet:
        raise RuntimeError(f"Abweichung gegenüber {erwartet}")
    for f in [Path(sys.executable),Path(PIL.__file__)]:
        print(f.name, hashlib.sha256(f.read_bytes()).hexdigest())

if __name__=="__main__":
    pruefen()
