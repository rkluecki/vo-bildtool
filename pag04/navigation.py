"""Seitenwahl, Miniaturen und asynchrones Laden."""
import re
from PIL import ImageTk
from kern import bildformat, dateizugriff
from kern import bearbeitung as b


class Navigation:
    def sortiert(self,files):
        def key(p):
            name = p.name.casefold()
            parts = tuple(int(s) if s.isdecimal() else s for s in re.split(r'(\d+)',name))
            return (parts,name,p.name) if self.natural else (name,p.name)
        return sorted(files,key=key)

    def sortieren(self):
        if not self.files:
            return
        old = self.files
        self.files = self.sortiert(old)
        index = {p:i for i,p in enumerate(self.files)}
        self.marks = {index[old[i]]:mark for i,mark in self.marks.items()}
        self.thumbs = {index[old[i]]:img for i,img in self.thumbs.items()}
        self.i = index[old[self.i]]
        self.page = self.i//5*5
        if not self.s:
            self.go(self.i)
            return
        self.entry.delete(0,'end')
        self.entry.insert(0,str(self.i+1))
        self.strip(self.page)

    def shortcuts(self):
        inputs = ('Entry','TEntry','Text','Spinbox','TSpinbox','TCombobox')
        def handle(e,ctrl=False):
            if self.panel:
                if e.keysym=='Escape':
                    self.panel.close()
                    return 'break'
                return
            if self.busy or self.r.grab_current():
                return
            key = e.keysym
            if ctrl and key.lower()=='s':
                self.arbeitsplatz()
                return 'break'
            if e.widget.winfo_class() in inputs:
                return
            if ctrl:
                if key.lower() in ('z','y'):
                    self.edit(b.zurueck if key.lower()=='z' else b.wiederholen)
                elif key in ('Up','Down'):
                    self.go(self.i+(-10 if key=='Up' else 10))
                else:
                    return
            elif key in ('Left','Up','Right','Down'):
                self.go(self.i+(-1 if key in ('Left','Up') else 1))
            elif key in ('Home','End'):
                self.go(0 if key=='Home' else len(self.files)-1)
            elif key in ('r','l','u'):
                self.edit(b.drehen,{'r':270,'l':90,'u':180}[key])
            elif key=='Delete':
                self.edit(b.zuschnitt,None)
            elif key=='0':
                self.edit(b.reset)
            else:
                return
            return 'break'
        def focus(e):
            if self.panel and e.widget.winfo_toplevel()==self.r:
                if not str(e.widget).startswith(str(self.panel)+'.') and e.widget!=self.panel:
                    self.panel.table.focus_set()
        def leave_input(e):
            if not self.panel and self.r.focus_get()==self.entry and e.widget.winfo_class() not in inputs:
                self.cv.focus_set()
        self.r.bind('<ButtonPress-1>',leave_input,add='+')
        self.r.bind('<FocusIn>',focus,add='+')
        # Tk ordnet die Modifikatoren zu. Unter Windows kann Mod1 (0x8) Num-Lock sein.
        self.r.bind('<KeyPress>',handle,add='+')
        self.r.bind('<Control-KeyPress>',lambda e:handle(e,True),add='+')
        self.r.bind('<Alt-KeyPress>',lambda e:None,add='+')
        self.r.bind('<Control-Alt-KeyPress>',lambda e:None,add='+')

    def jump(self,e=None):
        try:
            n = int(self.entry.get())
            if 1 <= n <= len(self.files):
                self.cv.focus_set()
                return self.go(n-1)
        except ValueError:
            pass
        self.entry.delete(0,'end')
        if self.files:
            self.entry.insert(0,str(self.i+1))
        self.note.set(f'Bitte eine Bildnummer von 1 bis {len(self.files)} eingeben.')

    def toggle(self):
        if self.side.winfo_manager():
            self.side.pack_forget()
            self.pages_button.configure(style='TButton')
        else:
            self.pages_button.configure(style='Aktiv.TButton')
            self.side.pack(side='left',before=self.cv,fill='y')
            self.strip(self.i//5*5)

    def wheel(self,e):
        if self.panel:
            return
        if e.widget.master == self.side or e.widget == self.side:
            self.strip(self.page+(-5 if e.delta>0 else 5))
        elif e.widget == self.cv:
            self.zoom(1.15 if e.delta>0 else 1/1.15,e.x,e.y)

    def strip(self,page):
        self.offen.set(f'{len(self.marks)} ungespeichert' if self.marks else 'Keine Änderungen')
        self.page = min(max(0,page),max(0,len(self.files)-1)//5*5)
        for j,row in enumerate(self.rows):
            i = self.page+j
            if i>=len(self.files):
                row.configure(image='',text='',state='disabled',style='Seite.TButton')
                continue
            label = ('▶  ' if i==self.i else '')+f'{i+1:04}'+self.marks.get(i,'')
            row.configure(style='Wahl.TButton' if i==self.i else 'Seite.TButton',state='normal',image=self.thumbs.get(i,''),text=label)
        if not self.job:
            self.thumbnail()

    def thumbnail(self):
        if self.busy:
            return
        size = self.thumbsize or 32
        def read(p):
            _,data = dateizugriff.lesen(p,anzeige=True)
            im,_,_ = bildformat.lesen(data)
            im.thumbnail((138,size))
            return im
        for i in range(self.page,min(self.page+5,len(self.files))):
            if i in self.thumbs:
                continue
            source = self.files
            revision = self.thumb_revision
            self.job = self.pool.submit(read,self.files[i])
            def poll():
                if not self.job.done():
                    self.r.after(5,poll)
                    return
                f,self.job = self.job,None
                try:
                    photo = ImageTk.PhotoImage(f.result())
                except Exception as exc:
                    if source is self.files and revision==self.thumb_revision:
                        self.thumbs[i] = ''
                        self.note.set(f'Miniatur {i+1}: {exc}')
                    self.thumbnail()
                    return
                if source is self.files and revision==self.thumb_revision and size==self.thumbsize and self.page<=i<self.page+5:
                    self.thumbs[i] = photo
                    self.rows[i-self.page].configure(image=photo)
                    if len(self.thumbs)>40:
                        del self.thumbs[next(k for k in self.thumbs if not self.page<=k<self.page+5)]
                self.thumbnail()
            self.r.after(5,poll)
            break

    def load(self,i,mode,core,p):
        s = core.stand(p) or core.laden(p)
        _,im = core.vorschau(s,basis=mode!='Vorschau')
        dpi = im.info.get('dpi')
        if not isinstance(dpi,tuple) or len(dpi)!=2 or not all(isinstance(v,(int,float)) and v>0 for v in dpi):
            dpi = None
        meta = im.format or p.suffix[1:].upper(), dpi
        if mode=='Rahmen' and s.plan.winkel:
            im = im.rotate(s.plan.winkel,expand=True)
        return s,im,meta

    def go(self,i,mode=None):
        if self.busy:
            return
        if not self.files:
            self.title.set('Bildordner auswählen')
            self.status()
            return
        self.i = i = max(0,min(i,len(self.files)-1))
        self.mode = mode or self.mode
        self.seq += 1
        token = self.seq
        self.s = self.drag = self.im = self.photo = None
        self.cv.delete('all')
        self.handles = {}
        if not self.side.winfo_manager():
            self.offen.set(f'{len(self.marks)} ungespeichert' if self.marks else 'Keine Änderungen')
        self.info.set('')
        self.status()
        self.pc.set('–')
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
        self.working(True)
        for old in self.pending_loads.values():
            old.cancel()
        # stand() kann während eines anderen Ladevorgangs auf die Sitzung warten.
        # Bei jedem Bild-/Sitzungswechsel sperrt seq bereits laufende Antworten.
        def checked(core,path,mode):
            stand,image,meta = self.load(i,mode,core,path)
            if core.stand(path)!=stand:
                raise ValueError('Revision veraltet. Bild erneut aufrufen.')
            return stand,image,meta
        self.pending_loads[token] = self.pool.submit(checked,self.core,self.files[i],self.mode)
        def poll():
            f = self.pending_loads[token]
            if not f.done():
                self.r.after(5,poll)
                return
            del self.pending_loads[token]
            if token!=self.seq:
                self.rejected += 1
                return
            self.working(False)
            try:
                s,im,meta = f.result()
                self.s,self.im,self.meta = s,im,meta
                self.fit()
                self.note.set('JPEG · Qualität 100 · 4:4:4 · verlustbehaftet' if self.files[i].suffix.lower() in ('.jpg','.jpeg') else 'F1 · Hilfe')
            except Exception as exc:
                self.title.set('Ladefehler')
                self.note.set(f'{self.files[i].name}: {exc}')
        poll()
