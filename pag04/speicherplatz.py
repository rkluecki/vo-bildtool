"""Speicherarbeitsplatz für die aktuelle Auswahl."""
import tkinter as tk
from tkinter import ttk, messagebox
from collections import Counter
from kern.modell import Status
from .oberflaeche import CREME, GRUEN, GRAU, MINT, RAND, PAPIER


class Speicherplatz(tk.Frame):
    def __init__(self, app, aktuell):
        super().__init__(app.r, bg=CREME, highlightthickness=2, highlightbackground=GRUEN,
                         padx=22, pady=17)
        self.app = app
        self.wahl = set()
        self.umfang = tk.StringVar(value='Aktuell' if aktuell else 'Alle')
        self.ziel = tk.StringVar(value='')
        self.hinweis = tk.StringVar()
        self.ergebnis = False
        self.place(relx=.5, rely=.5, anchor='center', width=712, height=494)
        self.lift()
        self.grab_set()
        head = ttk.Frame(self)
        head.pack(fill='x')
        self.titel = ttk.Label(head,text='  Speicherarbeitsplatz',font=('Georgia',18),
                               image=app.icons['copy'],compound='left',padding=(0,0,10,0))
        self.titel.pack(side='left')
        ttk.Label(head,text='JPEG 100 · 4:4:4',foreground=GRAU,font=('Segoe UI Semibold',9)).pack(side='right')
        self.optionen = ttk.Frame(self)
        self.optionen.pack(fill='x',pady=(14,9))
        for key,text in [('Aktuell','Aktuelles Bild'),('Wahl','Ausgewählte Bilder'),('Alle','Alle bearbeiteten Bilder')]:
            radio = ttk.Radiobutton(self.optionen,text=text,value=key,variable=self.umfang,command=self.refresh)
            radio.pack(side='left',padx=(0,22))
            if key=='Aktuell' and app.i not in app.marks:
                radio.state(['disabled'])
        style = ttk.Style()
        style.configure('Lauf.Treeview',rowheight=31,background=PAPIER,fieldbackground=PAPIER,
                        foreground=GRUEN,borderwidth=0,font=('Segoe UI',10))
        style.configure('Lauf.Treeview.Heading',background='#eeeade',foreground=GRUEN,font=('Segoe UI Semibold',10))
        style.map('Lauf.Treeview',background=[('selected','#c4ddcf')],foreground=[('selected',GRUEN)])
        self.fuss = ttk.Frame(self)
        self.fuss.pack(side='bottom',fill='x',pady=(10,0))
        self.start = ttk.Button(self.fuss,text='Speichern',style='Primaer.TButton',command=self.begin)
        self.start.tipp = 'Gewählten Umfang mit dem gewählten Ziel speichern'
        self.start.pack(side='right')
        self.cancel = ttk.Button(self.fuss,text='Abbrechen',command=self.close)
        self.cancel.tipp = 'Zurück oder laufenden Vorgang anhalten · Esc'
        self.cancel.pack(side='right',padx=10)
        self.count = ttk.Label(self.fuss,font=('Segoe UI Semibold',10))
        self.count.pack(side='left')
        ttk.Label(self,textvariable=self.hinweis,foreground=GRAU,wraplength=650,
                  justify='left').pack(side='bottom',fill='x',pady=(6,0))
        self.zielzeile = ttk.Frame(self)
        self.zielzeile.pack(side='bottom',fill='x',pady=(14,4))
        for key,text in [('kopie','Kopie speichern'),('original','Original überschreiben')]:
            ttk.Radiobutton(self.zielzeile,text=text,variable=self.ziel,value=key,
                            command=self.refresh).pack(side='left',padx=(0,25))
        self.balken = ttk.Progressbar(self)
        area = ttk.Frame(self)
        area.pack(fill='both',expand=True)
        self.table = ttk.Treeview(area,style='Lauf.Treeview',show='headings',
                                  columns=('wahl','bild','info','zustand'),selectmode='browse')
        scroll = ttk.Scrollbar(area,command=self.table.yview)
        scroll.pack(side='right',fill='y')
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(fill='both',expand=True)
        self.columns(('Wahl','Bild','Bearbeitung','Status'),(60,185,208,180))
        self.table.tag_configure('aktiv',background=MINT)
        self.table.tipp = 'Bilder mit Klick oder Leertaste auswählen'
        self.table.bind('<Button-1>',self.click)
        self.table.bind('<space>',self.space)
        self.table.bind('<<TreeviewSelect>>',self.detail)
        self.table.bind('<MouseWheel>',self.scroll)
        if app.results:
            ttk.Button(self.fuss,text='Letzter Lauf',command=self.previous,width=0).pack(side='right')
        self.refresh()
        self.table.focus_set()

    def previous(self):
        if self.app.busy or self.ergebnis:
            return
        self.optionen.pack_forget()
        self.zielzeile.pack_forget()
        self.start.pack_forget()
        self.finish(self.app.results)

    def columns(self,names,widths):
        for col,name,w in zip(self.table['columns'],names,widths):
            self.table.heading(col,text=name,anchor='w')
            self.table.column(col,width=w,minwidth=30,anchor='w')

    def scroll(self,e):
        self.table.yview_scroll(-1 if e.delta>0 else 1,'units')
        return 'break'

    def close(self):
        if self.app.busy:
            self.app.stop.set()
            self.hinweis.set('Abbruch angefordert. Die laufende Datei wird abgeschlossen.')
            return
        self.grab_release()
        self.destroy()
        # Tk-Variablen vor der späteren zyklischen Speicherbereinigung im UI-Thread freigeben.
        del self.umfang, self.ziel, self.hinweis
        self.app.panel = None
        self.app.cv.focus_set()
        if self.ergebnis and self.app.halts:
            self.app.go(self.app.files.index(next(iter(self.app.halts))))

    def indices(self):
        if self.umfang.get()=='Aktuell':
            return {self.app.i} & self.app.marks.keys()
        if self.umfang.get()=='Wahl':
            return self.wahl & self.app.marks.keys()
        return set(self.app.marks)

    def toggle(self,row):
        if not row or self.ergebnis or self.app.busy:
            return
        self.umfang.set('Wahl')
        self.wahl.symmetric_difference_update({int(row)})
        self.refresh()
        self.table.focus(row)
        self.table.selection_set(row)

    def click(self,e):
        if not self.ergebnis and not self.app.busy:
            self.toggle(self.table.identify_row(e.y))
            self.table.focus_set()
            return 'break'

    def space(self,e):
        self.toggle(self.table.focus())
        return 'break'

    def refresh(self):
        a = self.app
        chosen = self.indices()
        for i in sorted(a.marks):
            s = a.core.stand(a.files[i])
            attrs = []
            if s.plan.winkel:
                attrs.append(f'{s.plan.winkel}°')
            if s.plan.box:
                attrs.append('Zuschnitt')
            row = str(i)
            if not self.table.exists(row):
                self.table.insert('','end',iid=row)
            self.table.item(row,values=('  ☑' if i in chosen else '  ☐',
                            a.files[i].name+('  ·  aktuell' if i==a.i else ''),
                            '  +  '.join(attrs),'Kopie · offen' if s.exportiert else 'Ungespeichert'),
                            tags=('aktiv',) if i in chosen else ())
        if not self.table.focus() and a.marks:
            row = str(a.i if a.i in a.marks else min(a.marks))
            self.table.focus(row)
            self.table.see(row)
        self.count.configure(text=f'{len(chosen)} von {len(a.marks)} offenen Bildern')
        mode = self.ziel.get()
        self.start.state(['!disabled' if chosen and mode else 'disabled'])
        if not a.marks:
            self.hinweis.set('Keine offenen Bearbeitungen.')
        elif not chosen:
            self.hinweis.set('Zeilen anklicken oder mit der Leertaste auswählen.')
        elif mode=='kopie':
            self.hinweis.set('Neue Kopien im Quellordner. Die Originale bleiben unverändert und die Bearbeitungen offen.')
        elif mode=='original':
            self.hinweis.set('Die gewählten Originale werden ohne Sicherung ersetzt. Danach ist kein Rückgängig mehr möglich.')
        else:
            self.hinweis.set('Ziel bewusst wählen. JPEG wird auch bei Qualität 100 verlustbehaftet neu kodiert.')

    def begin(self):
        indices = self.indices()
        mode = self.ziel.get()
        if not indices or not mode or self.app.busy:
            return
        if mode=='original' and not messagebox.askyesno('Überschreiben bestätigen',
                f'{len(indices)} Original(e) unwiderruflich ersetzen?',parent=self.app.r,default='no'):
            return
        try:
            self.app.speichern(indices,mode)
        except Exception as exc:
            self.hinweis.set(str(exc))
            return
        self.optionen.pack_forget()
        self.zielzeile.pack_forget()
        self.start.pack_forget()
        self.balken.pack(side='bottom',fill='x',pady=12)
        self.balken.configure(maximum=len(indices))
        for row in self.table.get_children():
            if int(row) not in indices:
                self.table.delete(row)
            else:
                self.table.set(row,'zustand','Ausstehend')
        self.titel.configure(text='  Speichervorgang')
        self.cancel.focus_set()

    def progress(self,results,total):
        for e in results:
            i = self.app.files.index(e.auftrag.stand.quelle.pfad)
            self.table.set(str(i),'zustand',e.status.value)
        n = sum(e.status!=Status.OFFEN for e in results)
        self.balken.configure(value=n)
        self.count.configure(text=f'{n} von {total} abgeschlossen')
        if not self.app.stop.is_set():
            self.hinweis.set('Abbruch ist zwischen zwei Dateien möglich.')

    def finish(self,results):
        self.ergebnis = True
        for btn in self.fuss.winfo_children():
            if btn not in (self.count,self.cancel,self.start):
                btn.pack_forget()
        self.results = results
        self.titel.configure(text='  Ergebnisübersicht')
        self.cancel.configure(text='Schließen')
        self.cancel.tipp = 'Ergebnis schließen · Esc'
        self.table.tipp = 'Zeile für Details wählen'
        self.table.delete(*self.table.get_children())
        self.columns(('Nr.','Quelle','Ziel','Ergebnis'),(48,175,260,150))
        for i,e in enumerate(results):
            auftrag = e.auftrag
            self.table.insert('','end',iid=str(i),values=(i+1,auftrag.stand.quelle.pfad.name,
                              auftrag.ziel.name,e.status.value))
        counts = Counter(e.status for e in results)
        self.count.configure(text='   ·   '.join(f'{counts[s]} {s.value}' for s in Status if counts[s]))
        self.hinweis.set('Zeile für Details wählen.')
        self.cancel.focus_set()

    def detail(self,e):
        if self.ergebnis and self.table.selection():
            result = self.results[int(self.table.selection()[0])]
            self.hinweis.set(result.meldung)
