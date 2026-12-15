"""Start im Projektstamm mit python -B -m pag04.app."""
import tkinter as tk
import json
import os
import ctypes as c
from ctypes.wintypes import RECT
from tkinter import simpledialog
from tkinter import ttk, messagebox
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from threading import Event
from queue import SimpleQueue
from pathlib import Path
from PIL import Image, ImageTk
from kern import bearbeitung as b
from kern.speicherlauf import Sitzung, Status
from .basis import GRUEN, CREME, fenster, symbol, muster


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


class Platz:
    def __init__(self, root, scale, files, config=None):
        self.config = config
        self.folder = 0
        self.folders = (files[0].parent,files[0].parent/'Serie-B')
        self.r, self.files = root, files
        self.pool = ThreadPoolExecutor(2)
        self.core = Sitzung(budget=112*1024**2)
        self.seq = self.i = self.page = self.rejected = 0
        self.s = self.drag = self.job = None
        self.halts = {}
        self.pending_loads = {}
        self.busy = False
        self.mode = 'Rahmen'
        self.stop = Event()
        self.icons, self.thumbs, self.marks = [], {}, {}
        self.note = tk.StringVar(value='Synthetische Sammlung')
        self.info = tk.StringVar()
        self.pc = tk.StringVar()
        self.title = tk.StringVar()
        self.px = round(20*scale)
        root.geometry(f'{min(1260,root.winfo_screenwidth()-60)}x{min(840,root.winfo_screenheight()-100)}+24+24')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', background=CREME, foreground=GRUEN, font=('Segoe UI',10))
        style.configure('TButton', padding=(7,6), borderwidth=0, anchor='center')
        style.map('TButton', background=[('pressed','#b1ccb8'),('active','#dce9db')],
                  foreground=[('disabled','#808580')])
        style.configure('TProgressbar',background=GRUEN)
        root.configure(bg=CREME)
        top = tk.Frame(root,bg=GRUEN)
        top.pack(fill='x')
        for opts in [dict(text='Pagina',font=('Georgia',19)),dict(textvariable=self.title,font=('Segoe UI',11))]:
            tk.Label(top,**opts,bg=GRUEN,fg=CREME,padx=18,pady=9).pack(side='left')
        tk.Label(top,text='SYNTHETISCHE SAMMLUNG',bg=GRUEN,fg=CREME,padx=20).pack(side='right')
        bar = ttk.Frame(root,padding=6)
        bar.pack(fill='x')
        def btn(text,fn,icon=None,parent=bar):
            opts = {}
            if icon:
                self.icons.append([symbol(icon,self.px,c) for c in (GRUEN,'#747c77','#006b45')])
                normal,off,on = self.icons[-1]
                opts.update(image=(normal,'disabled',off,'active',on),compound='left')
            item = ttk.Button(parent,text=text,command=fn,width=0,**opts)
            item.pack(side='left',padx=2)
            return item
        def sep():
            ttk.Separator(bar,orient='vertical').pack(side='left',fill='y',padx=8)
        btn(' Seiten',self.toggle,'folder-open')
        sep()
        btn('',lambda:self.zoom(.8),'zoom-out')
        ttk.Label(bar,textvariable=self.pc,width=7,anchor='center').pack(side='left')
        btn('',lambda:self.zoom(1.25),'zoom-in')
        btn(' Einpassen',self.fit,'maximize')
        btn('1:1',lambda:self.zoom(1/self.z) if self.s else None)
        sep()
        btn(' Drehen',lambda:self.edit(b.drehen,270),'rotate-cw')
        btn('Zurück',lambda:self.edit(b.zurueck))
        btn('Wiederholen',lambda:self.edit(b.wiederholen))
        sep()
        bar = ttk.Frame(root,padding=3)
        bar.pack(fill='x')
        btn('Ordner A/B',self.switch,parent=bar)
        btn('Einstellungen',self.settings,parent=bar)
        for mode in ('Rahmen','Original','Vorschau'):
            btn(mode,lambda m=mode:self.go(self.i,m),parent=bar)
        self.save = btn(' Testexport',self.export,'save',bar)
        foot = ttk.Frame(root,padding=7)
        foot.pack(side='bottom',fill='x')
        self.progress = ttk.Progressbar(foot,length=135)
        self.progress.pack(side='right',padx=10)
        btn('Abbrechen',self.stop.set,parent=foot)
        ttk.Label(foot,textvariable=self.note,wraplength=round(450*scale)).pack(side='left',padx=8)
        nav = ttk.Frame(root,padding=5)
        nav.pack(side='bottom',fill='x')
        for text,step in [('Anfang',-len(files)),('−10',-10),('‹',-1),('›',1),('+10',10),('Ende',len(files))]:
            btn(text,lambda n=step:self.go(self.i+n),parent=nav)
        self.entry = ttk.Entry(nav,width=5,justify='center')
        self.entry.pack(side='left',padx=6)
        self.entry.bind('<Return>',self.jump)
        self.total = ttk.Label(nav,text=f'/ {len(files)}')
        self.total.pack(side='left')
        ttk.Label(root,textvariable=self.info).pack(side='bottom',pady=3)
        self.side = ttk.Frame(root,padding=6)
        self.side.pack(side='left',fill='y')
        self.cv = tk.Canvas(root,bg='#272b2d',highlightthickness=0)
        self.cv.pack(fill='both',expand=True)
        self.rows = []
        for j in range(5):
            item = ttk.Button(self.side,compound='left',width=18,command=lambda j=j:self.go(self.page+j))
            item.pack(fill='both',expand=True)
            self.rows.append(item)
        self.side.bind_all('<MouseWheel>',self.wheel)
        for key,step in dict(Left=-1,Right=1,Prior=-10,Next=10,Home=-len(files),End=len(files)).items():
            root.bind('<'+key+'>',lambda e,n=step:self.go(self.i+n) if e.widget!=self.entry else None)
        self.cv.bind('<Configure>',lambda e:self.fit())
        for n in (1,3):
            self.cv.bind(f'<Button-{n}>',self.press)
            self.cv.bind(f'<B{n}-Motion>',self.motion)
            self.cv.bind(f'<ButtonRelease-{n}>',self.release)
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.update()
        self.restore()
        self.r.update()
        self.track()
        self.r.minsize(max(round(760*scale),root.winfo_reqwidth()),round(550*scale**.7))
        self.strip(0)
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
            self.quality = q
            w,h,x,y = data['normal']
            if not all(type(v)==int for v in (w,h,x,y)):
                raise ValueError
            areas = monitors()
            l,t,r,d = next((m for m in areas if m[0]<=x<m[2] and m[1]<=y<m[3]),
                           next(m for m in areas if m[0]<=0<m[2]))
            w,h = min(w,r-l-20),min(h,d-t-50)
            x,y = max(l+8,min(x,r-w-10)),max(t,min(y,d-h-45))
            self.r.geometry(f'{w}x{h}+{x}+{y}')
            self.r.update()
            self.track()
            if data.get('maximized') is True:
                self.r.state('zoomed')
        except (OSError,ValueError,TypeError,KeyError,tk.TclError):
            self.note.set('Einstellungen ungültig. Standardfenster wird verwendet.')

    def track(self,e=None):
        if (e is None or e.widget==self.r) and self.r.state()=='normal':
            self.normal = (self.r.winfo_width(),self.r.winfo_height(),self.r.winfo_x(),self.r.winfo_y())

    def persist(self):
        if not self.config:
            return
        self.config.parent.mkdir(parents=True,exist_ok=True)
        data = dict(normal=self.normal,quality=self.quality,maximized=self.r.state()=='zoomed')
        tmp = self.config.with_suffix('.tmp')
        tmp.write_text(json.dumps(data),encoding='utf8')
        tmp.replace(self.config)

    def settings(self):
        q = simpledialog.askinteger('Einstellungen','JPEG-Qualität (Testwert, JPEG bleibt gesperrt)',
                                    initialvalue=self.quality,minvalue=1,maxvalue=100,parent=self.r)
        if q is not None:
            self.quality = q
            try:
                self.persist()
            except OSError as exc:
                self.note.set(f'Einstellungen nicht gespeichert: {exc}')

    def switch(self):
        if self.busy or self.halts:
            self.note.set('Vor Ordnerwechsel Lauf oder Prüfhalt abschließen.')
            return
        target = 1-self.folder
        try:
            files = sorted(p for p in self.folders[target].iterdir() if p.match('Blatt-*.png'))
            if not files:
                raise ValueError('Keine Musterbilder')
            with Image.open(files[0]) as im:
                im.verify()
        except (OSError,ValueError,SyntaxError) as exc:
            self.note.set(f'{self.folders[target]}: {exc}')
            return
        if self.marks and not messagebox.askyesno('Ordner wechseln',
                f'{len(self.marks)} offene Bearbeitungen verwerfen und Musterordner wechseln?'):
            return
        self.seq += 1
        self.folder,self.files = target,files
        self.core = Sitzung(budget=112*1024**2)
        self.thumbs.clear()
        self.marks.clear()
        self.total.configure(text=f'/ {len(files)}')
        self.go(0,'Rahmen')
        if not self.side.winfo_manager():
            self.page = 0

    def close(self):
        if self.busy:
            self.stop.set()
            return
        if not self.marks or messagebox.askyesno('Test beenden','Änderungen und temporäre Testkopien verwerfen?'):
            try:
                self.persist()
            except OSError as exc:
                self.note.set(str(exc))
                return
            self.r.destroy()

    def jump(self,e=None):
        try:
            n = int(self.entry.get())
            if 1 <= n <= len(self.files):
                self.cv.focus_set()
                return self.go(n-1)
        except ValueError:
            pass
        self.note.set(f'Bitte eine Bildnummer von 1 bis {len(self.files)} eingeben.')

    def toggle(self):
        if self.side.winfo_manager():
            self.side.pack_forget()
        else:
            self.side.pack(side='left',before=self.cv,fill='y')
            self.strip(self.i//5*5)

    def wheel(self,e):
        if e.widget.master == self.side or e.widget == self.side:
            self.strip(self.page+(-5 if e.delta>0 else 5))
        elif e.widget == self.cv:
            self.zoom(1.15 if e.delta>0 else 1/1.15,e.x,e.y)

    def strip(self,page):
        self.page = min(max(0,page),(len(self.files)-1)//5*5)
        for j,row in enumerate(self.rows):
            i = self.page+j
            if i>=len(self.files):
                row.configure(image='',text='',state='disabled')
                continue
            label = ('▶  ' if i==self.i else '')+f'{i+1:04}'+self.marks.get(i,'')
            row.configure(image=self.thumbs.get(i,''),text=label)
        if not self.job:
            self.thumbnail()

    def thumbnail(self):
        def read(p):
            with Image.open(p) as im:
                im.thumbnail((48,32))
                return im.copy()
        for i in range(self.page,min(self.page+5,len(self.files))):
            if i in self.thumbs:
                continue
            source = self.files
            self.job = self.pool.submit(read,self.files[i])
            def poll():
                if not self.job.done():
                    self.r.after(5,poll)
                    return
                f,self.job = self.job,None
                try:
                    photo = ImageTk.PhotoImage(f.result())
                except Exception as exc:
                    self.note.set(f'Miniatur {i+1}: {exc}')
                    return
                if source is self.files and self.page<=i<self.page+5:
                    self.thumbs[i] = photo
                    self.rows[i-self.page].configure(image=photo)
                    if len(self.thumbs)>40:
                        del self.thumbs[next(k for k in self.thumbs if not self.page<=k<self.page+5)]
                self.thumbnail()
            self.r.after(5,poll)
            break

    def load(self,i,mode,core,p):
        s = core.stand(p) or core.laden(p)
        if mode=='Vorschau' or not s.geaendert:
            return s,core.vorschau(s)[1]
        # Unbeschnittene Bezugsfläche nur aus den privaten Mustern.
        with Image.open(p) as im:
            return s,im.rotate(s.plan.winkel if mode=='Rahmen' else 0,expand=True)

    def go(self,i,mode=None):
        if self.busy:
            return
        self.i = i = max(0,min(i,len(self.files)-1))
        self.mode = mode or self.mode
        self.seq += 1
        token = self.seq
        self.s = self.drag = self.im = self.photo = None
        self.cv.delete('all')
        self.handles = {}
        self.info.set('')
        self.title.set(f'Blatt {i+1}   ·   Laden …')
        self.entry.delete(0,'end')
        self.entry.insert(0,str(i+1))
        if self.side.winfo_manager():
            self.strip(i//5*5)
        if self.files[i] in self.halts:
            self.title.set('Prüfhalt  ·  '+self.files[i].name)
            self.note.set('Zum erneuten Prüfen Blatt erneut anwählen.')
            self.resolve(self.halts[self.files[i]])
            return
        for old in self.pending_loads.values():
            old.cancel()
        self.pending_loads[token] = self.pool.submit(self.load,i,self.mode,self.core,self.files[i])
        def poll():
            f = self.pending_loads[token]
            if not f.done():
                self.r.after(5,poll)
                return
            del self.pending_loads[token]
            if token!=self.seq:
                self.rejected += 1
                return
            try:
                s,im = f.result()
                if self.core.stand(self.files[i]) != s:
                    self.note.set('Revision veraltet. Bild erneut aufrufen.')
                    return
                self.s,self.im = s,im
                self.fit()
                self.note.set('Links ziehen für Zuschnitt   ·   Rechts ziehen zum Verschieben   ·   Strg + Rad zum Zoomen')
            except Exception as exc:
                self.note.set(f'{self.files[i].name}: {exc}')
        poll()

    def edit(self,op,*args):
        if not self.s or self.busy or self.mode!='Rahmen':
            self.note.set('Zum Bearbeiten zuerst Rahmen wählen und Laden abwarten.')
            return
        try:
            self.s = self.core.bearbeiten(self.s,op,*args)
        except Exception as exc:
            self.note.set(str(exc))
            return
        if self.s.geaendert:
            self.marks[self.i]='  •'
        else:
            self.marks.pop(self.i,None)
        self.strip(self.page)
        if op==b.drehen:
            self.im = self.im.transpose(getattr(Image.Transpose, f'ROTATE_{args[0]}'))
            self.fit()
        elif op==b.zuschnitt:
            self.overlay()
        else:
            self.go(self.i)

    def fit(self):
        if self.s:
            self.z = min((self.cv.winfo_width()-36)/self.im.width,(self.cv.winfo_height()-36)/self.im.height)
            self.z = max(.01,self.z)
            self.x,self.y = [(n-round(m*self.z))//2 for n,m in zip((self.cv.winfo_width(),self.cv.winfo_height()),self.im.size)]
            self.draw()

    def zoom(self,k,x=None,y=None):
        if not self.s:
            return
        if x is None:
            x,y = self.cv.winfo_width()/2,self.cv.winfo_height()/2
        z = min(16,max(.01,self.z*k))
        self.x,self.y = round(x+(self.x-x)*z/self.z),round(y+(self.y-y)*z/self.z)
        self.z = z
        self.draw()

    def draw(self):
        c = self.cv
        w,h = self.size = tuple(max(1,round(n*self.z)) for n in self.im.size)
        l,t = max(0,-self.x),max(0,-self.y)
        r,d = min(w,c.winfo_width()-self.x),min(h,c.winfo_height()-self.y)
        c.delete('all')
        if r>l and d>t:
            sx,sy = self.im.width/w,self.im.height/h
            area = (l*sx,t*sy,min(r*sx,self.im.width),min(d*sy,self.im.height))
            part = self.im.resize((r-l,d-t),Image.Resampling.NEAREST if self.z>=1 else Image.Resampling.BILINEAR,area,reducing_gap=2)
            self.photo = ImageTk.PhotoImage(part)
            c.create_image(self.x+l,self.y+t,image=self.photo,anchor='nw')
        self.pc.set(f'{self.z:.1%}')
        self.overlay()

    def overlay(self,box=None):
        c,s = self.cv,self.s
        c.delete('box')
        self.handles = {}
        w,h = s.groesse
        self.title.set(f'{s.quelle.pfad.name}     /     {self.mode}     ·     Revision {s.revision}'+('    • offen' if s.geaendert else '')+('    · exportiert' if s.exportiert else ''))
        self.info.set(f'PNG    {w} × {h} px    {s.quelle.laenge/1024:.1f} KiB    300 dpi    {s.plan.winkel}°')
        if self.mode!='Rahmen' or (not box and not s.plan.box):
            return
        box = box or b.transformiere(s.plan,s.groesse)[1]
        self.info.set(self.info.get()+f'     |     {box[2]-box[0]} × {box[3]-box[1]} px')
        l,t,r,d = [round(v*self.size[j%2]/self.im.size[j%2])+(self.x,self.y)[j%2] for j,v in enumerate(box)]
        for col,width in [('black',3),('#ffcc59',1)]:
            c.create_rectangle(l,t,r,d,outline=col,width=width,tags='box')
        for i,x in enumerate((l,(l+r)//2,r)):
            for j,y in enumerate((t,(t+d)//2,d)):
                if (i,j)!=(1,1):
                    self.handles[i,j]=(x,y)
                    c.create_rectangle(x-5,y-5,x+5,y+5,fill='#ffdc83',outline='#14241e',tags='box')

    def press(self,e):
        if not self.s or self.busy:
            return
        self.cv.focus_set()
        hit = next((k for k,(x,y) in self.handles.items() if abs(e.x-x)<=6 and abs(e.y-y)<=6),None)
        pan = e.num==3 or self.mode!='Rahmen'
        self.drag = e.x,e.y,self.x,self.y,hit,pan,self.s
        self.pending = None

    def motion(self,e):
        if not self.drag:
            return
        x,y,a,f,hit,pan,s = self.drag
        if pan:
            self.x,self.y = a+e.x-x,f+e.y-y
            self.draw()
            return
        try:
            if hit:
                box = list(b.transformiere(s.plan,s.groesse)[1])
                for j,v in enumerate(hit):
                    if v!=1:
                        n = self.im.size[j]
                        q = round(((e.x-self.x,e.y-self.y)[j])*n/self.size[j])
                        box[j+v] = min(n,max(0,q))
                self.pending = b.validiere(tuple(box),self.im.size)
            else:
                plan = b.auswahl(s,(x,y,e.x,e.y),(self.x,self.y),self.size).plan
                self.pending = b.transformiere(plan,s.groesse)[1]
        except b.Fehler:
            self.pending = None
        self.overlay(self.pending)

    def release(self,e):
        if self.drag:
            if self.pending and self.drag[-1]==self.s:
                self.edit(b.zuschnitt,self.pending)
            self.drag = None

    def export(self):
        if self.busy or not self.s or not self.marks:
            self.note.set('Zuerst ein Muster bearbeiten.')
            return
        if self.halts:
            self.go(self.files.index(next(iter(self.halts))))
            return
        self.drag = None
        targets = {p:p.with_name(f'Kopie-{self.core.stand(p).revision}.png')
                   for p in (self.files[i] for i in self.marks)}
        try:
            plan = self.core.planen(kopien=targets)
        except Exception as exc:
            self.note.set(str(exc))
            return
        self.busy = True
        self.stop.clear()
        self.save.state(['disabled'])
        self.progress.configure(maximum=len(plan),value=0)
        q = SimpleQueue()
        f = self.pool.submit(self.core.speichern,plan,abbruch=self.stop.is_set,melden=q.put)
        results = []
        def poll():
            done = f.done()
            while not q.empty():
                results.append(q.get())
            self.progress.configure(value=sum(e.status!=Status.OFFEN for e in results))
            self.note.set('Abbruch nach aktueller Datei …' if self.stop.is_set() else f'Testexport   {len(results)} / {len(plan)}')
            if not done:
                self.r.after(30,poll)
                return
            self.busy = False
            self.save.state(['!disabled'])
            try:
                f.result()
                for e in results:
                    if e.status==Status.ERFOLG:
                        self.marks[self.files.index(e.auftrag.stand.quelle.pfad)]='  • ✓'
                self.s = self.core.stand(self.files[self.i])
                self.strip(self.page)
                self.overlay()
                self.note.set('Testkopien temporär · Bearbeitungen bleiben offen')
                self.halts.update({e.auftrag.stand.quelle.pfad:e for e in results if e.status==Status.HALT})
                if self.halts:
                    self.go(self.files.index(next(iter(self.halts))))
                if any(e.status!=Status.ERFOLG for e in results):
                    messagebox.showwarning('Testexport', '\n'.join(
                        f'{e.auftrag.stand.quelle.pfad.name}: {e.status} {e.meldung}' for e in results))
            except Exception as exc:
                self.note.set(f'Export angehalten: {exc}')
        poll()

    def resolve(self,e):
        p = self.files[self.i]
        try:
            if self.halts[p] is not None:
                if not messagebox.askyesno('Prüfhalt',f'{e.meldung}\n{p}\n{e.auftrag.ziel}\nQuelle und Ziel manuell zuordnen. Danach erneut prüfen?'):
                    return
                self.core.klaeren(p,bestaetigt=True)
                self.halts[p] = None
            if messagebox.askyesno('Neu laden',f'{p.name} neu laden und offene Bearbeitung verwerfen?'):
                self.core.laden(p,verwerfen=True)
                del self.halts[p]
                self.marks.pop(self.files.index(p),None)
                self.go(self.files.index(p))
        except Exception as exc:
            self.note.set(f'Prüfhalt bleibt bestehen. {exc}')


def start(test=None,anzahl=None):
    with TemporaryDirectory(prefix='pag043-') as tmp:
        files = [Path(tmp)/f'Blatt-{i+1:04}.png' for i in range(anzahl or (1000 if test else 25))]
        for i,p in enumerate(files):
            muster(p,i,i%50==0)
        other = Path(tmp)/'Serie-B'
        other.mkdir()
        for i in range(5):
            muster(other/f'Blatt-{i+1:04}.png',i+11)
        r,k = fenster()
        cfg = Path(tmp) if test else Path(os.environ['LOCALAPPDATA'])/'Pagina-PAG04-Test'
        a = Platz(r,k,files,cfg/'fenster.json')
        try:
            if test:
                test(a)
            else:
                r.mainloop()
        finally:
            a.pool.shutdown(cancel_futures=True)
            if test:
                r.destroy()


if __name__=='__main__':
    start()