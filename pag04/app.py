"""Start im Projektstamm mit python -B -m pag04.app."""
import tkinter as tk
import json
import os
import ctypes as c
from ctypes.wintypes import RECT
from .einstellungen import Einstellungen, werkzeughinweise
from tkinter import messagebox, filedialog
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from threading import Event
from pathlib import Path
from PIL import Image, ImageTk
from kern.speicherlauf import Sitzung
from .basis import fenster, muster
from .oberflaeche import Oberflaeche
from .navigation import Navigation
from .bildansicht import Bildansicht
from .bearbeitung import Bearbeitung


def ist_bild(p):
    if p.is_symlink() or not p.is_file():
        return False
    try:
        with Image.open(p, formats=('PNG','BMP','TIFF','JPEG','GIF')):
            return True
    except (Image.UnidentifiedImageError, FileNotFoundError):
        return False


def monitors():
    areas = []
    callback = c.WINFUNCTYPE(c.c_int,c.c_void_p,c.c_void_p,c.POINTER(RECT),c.c_void_p)
    @callback
    def collect(handle,dc,rect,param):
        info = (c.c_long*10)()
        info[0] = c.sizeof(info)
        if c.windll.user32.GetMonitorInfoW(c.c_void_p(handle),info):
            areas.append(tuple(info[5:9]))
        return 1
    c.windll.user32.EnumDisplayMonitors(None,None,collect,0)
    return areas


class Platz(Oberflaeche, Navigation, Bildansicht, Bearbeitung):
    def __init__(self, root, scale, files, config=None, testquellen=()):
        self.testquellen = frozenset(testquellen)
        self.panel = None
        self.results = ()
        self.thumb_revision = 0
        self.config = config
        self.folder = 0
        self.folders = (files[0].parent,files[0].parent/'Serie-B') if self.testquellen else ()
        self.r, self.files = root, files
        self.pool = ThreadPoolExecutor(2)
        self.core = Sitzung(budget=112*1024**2, jpeg=not self.testquellen)
        self.seq = self.i = self.page = self.rejected = 0
        self.s = self.drag = self.job = None
        self.halts = {}
        self.pending_loads = {}
        self.busy = False
        self.mode = 'Rahmen'
        self.stop = Event()
        self.icons, self.thumbs, self.marks = [], {}, {}
        self.note = tk.StringVar(value='Über „Ordner wechseln“ einen Bildordner wählen.')
        self.info = tk.StringVar()
        self.pc = tk.StringVar()
        self.title = tk.StringVar()
        self.px = round(20*scale)
        root.geometry('1260x840+24+24')
        self.natural = self.tips = self.show_pages = True
        self.aufbauen(scale)
        werkzeughinweise(self)
        self.restore()
        root.update_idletasks()
        self.track()
        root.state('zoomed')
        root.update()
        self.files = self.sortiert(self.files)
        self.thumbs.clear()
        if not self.show_pages:
            self.toggle()
        self.go(0)

    def restore(self):
        self.quality = 100
        self.normal = None
        self.r.bind('<Configure>',self.track,add='+')
        if not self.config or not self.config.exists():
            return
        try:
            data = json.loads(self.config.read_text(encoding='utf8'))
            q = data['quality']
            if type(q)!=int or not 1<=q<=100:
                raise ValueError
            prefs = [data.get(key,True) for key in ('natural','tips','pages')]
            if any(type(value)!=bool for value in prefs):
                raise ValueError
            self.natural,self.tips,self.show_pages = prefs
            self.quality = 100
            w,h,x,y = data['normal']
            if not all(type(v)==int for v in (w,h,x,y)):
                raise ValueError
            areas = monitors()
            last = data.get('monitor',[x,y])
            l,t,r,d = next((m for m in areas if m[0]<=last[0]<m[2] and m[1]<=last[1]<m[3]),
                           next((m for m in areas if m[0]<=0<m[2]),areas[0]))
            w,h = min(w,r-l-20),min(h,d-t-50)
            x,y = max(l+8,min(x,r-w-10)),max(t,min(y,d-h-45))
            self.r.geometry(f'{w}x{h}+{x}+{y}')
            self.r.update_idletasks()
        except (OSError,ValueError,TypeError,KeyError,IndexError,tk.TclError):
            self.note.set('Einstellungen ungültig. Standardfenster wird verwendet.')

    def track(self,e=None):
        if e is not None and e.widget!=self.r:
            return
        if self.r.state() not in ('normal','zoomed'):
            return
        self.monitor = (self.r.winfo_x()+self.r.winfo_width()//2,
                        self.r.winfo_y()+self.r.winfo_height()//2)
        if self.r.state()=='normal':
            self.normal = (self.r.winfo_width(),self.r.winfo_height(),self.r.winfo_x(),self.r.winfo_y())

    def persist(self,options=None):
        if not self.config:
            return
        self.config.parent.mkdir(parents=True,exist_ok=True)
        q,natural,pages,tips = options or (self.quality,self.natural,bool(self.side.winfo_manager()),self.tips)
        data = dict(normal=self.normal,quality=q,monitor=self.monitor,natural=natural,pages=pages,tips=tips)
        tmp = self.config.with_suffix('.tmp')
        tmp.write_text(json.dumps(data),encoding='utf8')
        tmp.replace(self.config)

    def settings(self):
        if self.busy or self.panel:
            return
        result = Einstellungen(self).result
        if result is None:
            return
        try:
            self.persist(result)
        except OSError as exc:
            self.note.set(f'Einstellungen nicht gespeichert: {exc}')
            return
        old = self.natural
        self.quality,self.natural,pages,self.tips = result
        if old!=self.natural:
            self.sortieren()
        if pages!=bool(self.side.winfo_manager()):
            self.toggle()

    def verlassen(self,titel):
        if not self.marks:
            return True
        wahl = messagebox.askyesnocancel(titel,
            f'{len(self.marks)} offene Bearbeitungen. Speicherarbeitsplatz öffnen?\n\n'
            'Ja – prüfen und speichern, danach erneut fortfahren.\n'
            'Nein – alle offenen Bearbeitungen verwerfen.\n'
            'Abbrechen – ohne Änderung zurück.\n\n'
            'Bereits gespeicherte Dateien bleiben erhalten.',
            parent=self.r,default='cancel')
        if wahl:
            self.arbeitsplatz()
        return wahl is False

    def switch(self):
        if self.busy or self.halts or self.panel:
            self.note.set('Vor Ordnerwechsel Lauf oder Prüfhalt abschließen.')
            return
        if self.testquellen:
            target = 1-self.folder
            folder = self.folders[target]
        else:
            name = filedialog.askdirectory(parent=self.r,title='Bildordner auswählen',mustexist=True)
            if not name:
                return
            folder = Path(name)
            target = 0
        try:
            files = self.sortiert(p for p in folder.iterdir()
                                  if p.suffix.lower() in {'.png','.bmp','.tif','.tiff','.jpg','.jpeg','.gif'}
                                  and (not self.testquellen or p.match('Blatt-*.png'))
                                  and ist_bild(p))
            if not files:
                raise ValueError('Keine unterstützten Bilddateien im Ordner.')
        except (OSError,ValueError) as exc:
            self.note.set(str(exc))
            return
        if not self.verlassen('Ordner wechseln'):
            return
        self.seq += 1
        self.open_folder.place_forget()
        self.folder,self.files = target,files
        self.collection.set('Mustersammlung '+('B' if target else 'A') if self.testquellen
                            else (folder.name or folder.anchor)[:22])
        self.r.title(f'Pagina 2.0.0   ·   {folder}')
        self.core = Sitzung(budget=112*1024**2, jpeg=not self.testquellen)
        self.thumbs.clear()
        self.marks.clear()
        self.results = ()
        self.total.configure(text=f'/ {len(files)}')
        self.go(0,'Rahmen')
        if not self.side.winfo_manager():
            self.page = 0

    def close(self):
        if self.busy:
            self.stop.set()
            return
        if self.panel:
            self.panel.close()
            return
        if self.verlassen('Pagina beenden'):
            try:
                self.persist()
            except OSError as exc:
                self.note.set(str(exc))
                return
            self.r.destroy()

def startbild(r):
    path = Path(__file__).resolve().parent.parent/'assets'/'pagina_splash.png'
    window = tk.Toplevel(r)
    window.overrideredirect(True)
    try:
        with Image.open(path) as image:
            image.thumbnail((360,360))
            window.logo = ImageTk.PhotoImage(image)
        tk.Label(window,image=window.logo,bd=0).pack()
    except OSError:
        tk.Label(window,text='Pagina · Startbild nicht verfügbar',padx=24,pady=16).pack()
    window.update_idletasks()
    window.geometry(f'+{(r.winfo_screenwidth()-window.winfo_reqwidth())//2}'
                    f'+{(r.winfo_screenheight()-window.winfo_reqheight())//2}')
    window.update()
    return window


def start(test=None,anzahl=None):
    if test is None:
        r,k = fenster()
        splash = startbild(r)
        cfg = Path(os.environ['LOCALAPPDATA'])/'Pagina'/'fenster.json'
        a = Platz(r,k,[],cfg)
        splash.destroy()
        try:
            r.mainloop()
        finally:
            a.pool.shutdown(cancel_futures=True)
        return
    with TemporaryDirectory(prefix='pag053-') as tmp:
        files = [Path(tmp)/f'Blatt-{i+1}.png' for i in range(anzahl or (1000 if test else 25))]
        r,k = fenster()
        r.withdraw()
        splash = startbild(r)
        for i,p in enumerate(files):
            muster(p,i,i%50==0)
            if i%5==0:
                splash.update()
        other = Path(tmp)/'Serie-B'
        other.mkdir()
        for i in range(5):
            muster(other/f'Blatt-{i+1}.png',i+11)
        splash.destroy()
        r.deiconify()
        a = Platz(r,k,files,Path(tmp)/'fenster.json',files+list(other.glob('Blatt-*.png')))
        try:
            test(a)
        finally:
            a.pool.shutdown(cancel_futures=True)
            r.destroy()


if __name__=='__main__':
    start()
