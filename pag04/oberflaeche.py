"""Gestaltung des Arbeitsbereichs und Rückmeldung laufender Vorgänge."""
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from PIL import Image, ImageTk
from kern import bearbeitung as b
from .einstellungen import HINWEISE
from . import hilfe
from .basis import GRUEN, CREME, symbol

PAPIER = '#fffdf7'
RAND = '#d9d5c7'
MINT = '#dcebe1'
GRAU = '#53675d'
KOHLE = '#282c2d'


class Oberflaeche:
    def aufbauen(self,scale):
        r = self.r
        r.configure(bg=RAND)
        style = ttk.Style(r)
        style.theme_use('clam')
        style.configure('.',background=CREME,foreground=GRUEN,font=('Segoe UI',10))
        for name,bg,fg in [('TButton',CREME,GRUEN),('Aktiv.TButton',MINT,GRUEN),
                           ('Primaer.TButton',GRUEN,'white'),('Seite.TButton',PAPIER,GRAU),
                           ('Wahl.TButton',MINT,GRUEN)]:
            main = name=='Primaer.TButton'
            style.configure(name,padding=(9,7),background=bg,foreground=fg,
                            borderwidth=0,anchor='center',focuscolor='#ac803c')
            style.map(name,background=[('disabled','#e4e3db'),('pressed','#accbb7'),
                      ('active','#236645' if main else '#e2ede3')],
                      foreground=[('disabled','#727b74'),('pressed',GRUEN)])
        style.configure('TProgressbar',background=GRUEN,troughcolor='#dfded4',
                        borderwidth=0,thickness=7)
        self.icons = {}
        self.px = round(19*scale)
        def frame(parent,**kw):
            return tk.Frame(parent,bg=CREME,**kw)
        def label(parent,text='',**kw):
            opts = dict(bg=parent['bg'],fg=GRUEN,font=('Segoe UI',10))
            opts.update(kw)
            return tk.Label(parent,text=text,**opts)
        def button(parent,text,fn,icon=None,style='TButton',side='left',**kw):
            if icon:
                color = '#ffffff' if style=='Primaer.TButton' else GRUEN
                if icon not in self.icons:
                    self.icons[icon] = symbol(icon,self.px,color)
                kw.update(image=self.icons[icon],compound='left')
            item = ttk.Button(parent,text=('  ' if icon and text else '')+text,
                              width=0,command=fn,style=style,**kw)
            item.tipp = HINWEISE[text or icon]
            item.pack(side=side,padx=2)
            return item
        def line(parent):
            tk.Frame(parent,width=1,bg=RAND).pack(side='left',fill='y',padx=10,pady=4)
        head = frame(r,padx=16,pady=9)
        head.pack(fill='x',pady=(0,1))
        ico = Path(__file__).resolve().parent.parent/'assets'/'pagina_icon.ico'
        if ico.exists():
            r.iconbitmap(str(ico))
            with Image.open(ico) as im:
                self.logo = ImageTk.PhotoImage(im.resize((42,42),Image.Resampling.LANCZOS))
            label(head,image=self.logo).pack(side='left',padx=(0,9))
        label(head,'Pagina',font=('Georgia',21)).pack(side='left')
        line(head)
        self.collection = tk.StringVar(value='Mustersammlung A' if self.testquellen else 'Kein Ordner')
        label(head,textvariable=self.collection,font=('Segoe UI Semibold',11)).pack(side='left')
        self.save = button(head,'Speichern',lambda:self.arbeitsplatz(True),'save','Primaer.TButton','right')
        self.workspace = button(head,'Speicherarbeitsplatz',self.arbeitsplatz,'copy',side='right')
        prefs = button(head,'Einstellungen',self.settings,'settings',side='right')
        folders = button(head,'Ordner wechseln',self.switch,'folder-open',side='right')

        tools = frame(r,padx=10,pady=5)
        tools.pack(fill='x',pady=(0,1))
        left = frame(tools)
        left.pack(anchor='w')
        self.pages_button = button(left,'Seiten',self.toggle,'list','Aktiv.TButton')
        line(left)
        button(left,'Links',lambda:self.edit(b.drehen,90),'rotate-ccw')
        button(left,'Rechts',lambda:self.edit(b.drehen,270),'rotate-cw')
        line(left)
        button(left,'180°',lambda:self.edit(b.drehen,180))
        self.reset = button(left,'Reset',lambda:self.edit(b.reset))
        self.clear = button(left,'Rahmen löschen',lambda:self.edit(b.zuschnitt,None))
        line(left)
        self.undo = button(left,'Rückgängig',lambda:self.edit(b.zurueck))
        self.redo = button(left,'Wiederholen',lambda:self.edit(b.wiederholen))
        self.modes = {}
        modes = frame(tools)
        for mode,icon in [('Original','file-text'),('Rahmen','pencil'),('Vorschau','book-open')]:
            self.modes[mode] = button(modes,mode,lambda m=mode:self.go(self.i,m),icon)
        foot = frame(r,padx=14,pady=6)
        foot.pack(side='bottom',fill='x',pady=(1,0))
        self.ring = tk.Canvas(foot,width=22,height=22,bg=CREME,highlightthickness=0)
        self.ring.pack(side='left',padx=(0,6))
        self.arc = self.ring.create_arc(3,3,19,19,style='arc',width=3,outline=GRUEN,extent=265)
        self.timer = None
        self.cancel = button(foot,'Abbrechen',self.stop.set,side='right')
        self.progress = ttk.Progressbar(foot,length=140)
        self.progress.pack(side='right',padx=10)
        self.offen = tk.StringVar()
        label(foot,textvariable=self.offen,font=('Segoe UI Semibold',10)).pack(side='left',padx=(0,12))
        label(foot,textvariable=self.note,anchor='w',fg=GRAU,wraplength=290,justify='left').pack(side='left',fill='x',expand=True)
        self.working(False)
        nav = frame(r,padx=10,pady=5)
        nav.pack(side='bottom',fill='x')
        for icon,step in [('chevrons-left',-10),('chevron-left',-1)]:
            button(nav,'−10' if step==-10 else '',lambda n=step:self.go(self.i+n),icon)
        self.entry = ttk.Entry(nav,width=5,justify='center')
        self.entry.tipp = 'Bildnummer eingeben · Eingabe zum Springen · Pos1 / Ende außerhalb des Felds'
        self.entry.pack(side='left',padx=4)
        self.entry.bind('<Return>',self.jump)
        self.total = label(nav,f'/ {len(self.files)}')
        self.total.pack(side='left',padx=4)
        for icon,step in [('chevron-right',1),('chevrons-right',10)]:
            button(nav,'+10' if step==10 else '',lambda n=step:self.go(self.i+n),icon)
        button(nav,'Einpassen',self.fit,'maximize',side='right')
        button(nav,'1:1',lambda:self.zoom(1/self.z) if self.s else None,side='right')
        button(nav,'',lambda:self.zoom(1.25),'zoom-in',side='right')
        label(nav,textvariable=self.pc,width=7).pack(side='right')
        button(nav,'',lambda:self.zoom(.8),'zoom-out',side='right')
        self.caption = label(nav,textvariable=self.title,anchor='center',fg=GRAU)
        self.caption.pack(fill='x',expand=True)

        body = tk.Frame(r,bg=KOHLE)
        body.pack(fill='both',expand=True)
        self.side = frame(body,padx=10,pady=8)
        self.side.pack(side='left',fill='y')
        label(self.side,'Seiten',font=('Georgia',14)).pack(anchor='w',pady=(2,8))
        self.rows = []
        for j in range(5):
            item = ttk.Button(self.side,compound='top',width=18,style='Seite.TButton',
                              command=lambda j=j:self.go(self.page+j))
            item.pack(fill='both',expand=True,pady=3)
            item.tipp = 'Seite öffnen · Mausrad zum Blättern'
            self.rows.append(item)
        self.side.bind_all('<MouseWheel>',self.wheel)
        self.details = frame(body,padx=18,pady=16)
        self.details.pack(side='right',fill='y')
        label(self.details,'Bildinformationen',font=('Georgia',15)).pack(anchor='w')
        self.filename = tk.StringVar()
        label(self.details,textvariable=self.filename,font=('Segoe UI Semibold',11)).pack(anchor='w',pady=(15,5))
        self.values = {}
        for key in ('Format','Bildgröße','Dateigröße','Auflösung','Drehung','Auswahl','Revision'):
            row = frame(self.details)
            row.pack(fill='x',pady=6)
            label(row,key,fg=GRAU).pack(side='left')
            v = self.values[key] = tk.StringVar(value='–')
            label(row,textvariable=v,anchor='e',width=16).pack(side='right')
        tk.Frame(self.details,bg=RAND,height=1).pack(fill='x',pady=12)
        self.state_text = tk.StringVar()
        label(self.details,textvariable=self.state_text,anchor='w',bg=MINT,padx=10,pady=8).pack(fill='x')
        label(self.details,'Bedienung',font=('Georgia',13)).pack(anchor='w',pady=(24,8))
        label(self.details,'Links ziehen     Zuschnitt\nRechts ziehen   Verschieben\nStrg + Rad        Zoom\nPos1 / Ende      Erste / letzte Seite',
              justify='left',fg=GRAU).pack(anchor='w')
        self.cv = tk.Canvas(body,bg=KOHLE,highlightthickness=0,width=1,height=1)
        self.cv.tipp = 'Links ziehen zum Zuschneiden, innen verschieben · Rechts ziehen zum Schwenken'
        hilfe.einrichten(self,nav)
        self.open_folder = ttk.Button(self.cv,text='Bildordner auswählen',command=self.switch,style='Primaer.TButton')
        if not self.files:
            self.open_folder.place(relx=.5,rely=.5,anchor='center')
        self.cv.pack(fill='both',expand=True)
        self.smallinfo = label(r,textvariable=self.info)
        self.compact = None
        self.thumbsize = 0

        def layout(e):
            if e.widget!=r:
                return
            compact = e.width < max(1080*scale,left.winfo_reqwidth()+modes.winfo_reqwidth()+60)
            if self.compact!=compact:
                self.compact = compact
                folders.configure(text='' if compact else '  Ordner wechseln')
                prefs.configure(text='' if compact else '  Einstellungen')
                left.pack_forget()
                modes.pack_forget()
                left.pack(side='top' if compact else 'left',anchor='w')
                modes.pack(side='top' if compact else 'right',anchor='w')
                if compact:
                    self.details.pack_forget()
                    self.smallinfo.pack(side='bottom',before=body,fill='x')
                else:
                    self.smallinfo.pack_forget()
                    self.details.pack(side='right',before=self.cv,fill='y')
        r.bind('<Configure>',layout,add='+')
        def thumb_layout(e):
            size = max(24,min(94,(e.height-65)//5-46))
            for row in self.rows:
                row.configure(compound='left' if e.height<430 else 'top')
            size = size//4*4
            if size!=self.thumbsize:
                self.thumbsize = size
                self.thumbs.clear()
                self.strip(self.page)
        self.side.bind('<Configure>',thumb_layout)
        self.shortcuts()
        self.cv.bind('<Configure>',lambda e:self.fit())
        for n in (1,3):
            self.cv.bind(f'<Button-{n}>',self.press)
            self.cv.bind(f'<B{n}-Motion>',self.motion)
            self.cv.bind(f'<ButtonRelease-{n}>',self.release)
        r.minsize(max(round(800*scale),head.winfo_reqwidth()),620)
        r.protocol('WM_DELETE_WINDOW',self.close)

    def working(self,active):
        if self.timer is not None:
            self.r.after_cancel(self.timer)
            self.timer = None
        self.ring.delete('idle')
        self.ring.itemconfigure(self.arc,state='normal' if active else 'hidden')
        self.cancel.state(['!disabled' if self.busy else 'disabled'])
        if not active:
            self.ring.create_oval(6,6,16,16,fill=GRUEN,outline='',tags='idle')
            return
        def tick(angle=90):
            self.ring.itemconfigure(self.arc,start=angle)
            self.timer = self.r.after(35,tick,(angle-16)%360)
        tick()

    def status(self,box=None):
        s = self.s
        self.reset.state(['!disabled' if s and s.plan.winkel and self.mode=='Rahmen' else 'disabled'])
        self.clear.state(['!disabled' if s and s.plan.box and self.mode=='Rahmen' else 'disabled'])
        self.undo.state(['!disabled' if s and s.vorher and self.mode=='Rahmen' else 'disabled'])
        self.redo.state(['!disabled' if s and s.nachher and self.mode=='Rahmen' else 'disabled'])
        for key,btn in self.modes.items():
            btn.configure(style='Aktiv.TButton' if self.mode==key else 'TButton')
        self.filename.set(self.files[self.i].name if self.files else "")
        if not s:
            for v in self.values.values():
                v.set('–')
            self.state_text.set('Keine Bearbeitung möglich')
            return
        w,h = self.im.size
        fmt,dpi = self.meta
        angle = 0 if self.mode=='Original' else s.plan.winkel
        resolution = 'Keine Angabe'
        if dpi and len(dpi)==2 and all(v>0 for v in dpi):
            axes = dpi[::-1] if angle in (90,270) else dpi
            x,y = [f'{v:.2f}'.rstrip('0').rstrip('.').replace('.',',') for v in axes]
            resolution = (x if x==y else f'{x} × {y}')+' dpi'
        size = f'{s.quelle.laenge:,} B'.replace(',','.')
        crop = f'{box[2]-box[0]} × {box[3]-box[1]} px' if box else '–'
        for var,value in zip(self.values.values(),(fmt,f'{w} × {h} px',size,resolution,
                                                   f'{angle}°',crop,str(s.revision))):
            var.set(value)
        self.state_text.set('Exportiert · offen' if s.exportiert else 'Änderungen offen' if s.geaendert else 'Unverändert')
        self.title.set(f'{s.quelle.pfad.name}   ·   {self.mode}')
        self.info.set(f'{fmt}    {w} × {h} px    {size}    {resolution}    {angle}°    Auswahl {crop}')
