"""Zentrale Einstellungen und gemeinsame Werkzeughinweise."""
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
from . import hilfe
from .basis import GRUEN, CREME, VERSION


class Einstellungen(simpledialog.Dialog):
    def __init__(self, app):
        self.app = app
        super().__init__(app.r,'Pagina · Einstellungen')

    def body(self, master):
        self.configure(bg=CREME)
        master.configure(bg=CREME)
        box = ttk.Frame(master,padding=(18,10))
        box.pack()
        ttk.Label(box,text='Einstellungen',font=('Georgia',17)).grid(row=0,columnspan=2,sticky='w',pady=(0,12))
        def field(row,text,widget,tip):
            ttk.Label(box,text=text).grid(row=row,column=0,sticky='w',padx=(0,20))
            widget.grid(row=row,column=1,sticky='ew',pady=6)
            widget.tipp = tip
            return widget
        self.order = field(1,'Dateisortierung',ttk.Combobox(box,state='readonly',width=28,
                           values=('Natürlich  ·  1, 2, 10','Lexikografisch  ·  1, 10, 2')),
                           'Die aktuelle Datei und ihre Bearbeitung bleiben ausgewählt.')
        self.order.current(0 if self.app.natural else 1)
        self.pages = field(2,'Miniaturleiste',ttk.Checkbutton(box,text='Seiten anzeigen'),
                           'Die Seitenleiste beim Start einblenden.')
        self.pages.state(['!alternate','selected' if self.app.side.winfo_manager() else '!selected'])
        self.tips = field(3,'Bedienung',ttk.Checkbutton(box,text='Tooltips anzeigen'),
                          'Hinweise mit Tastenkürzeln anzeigen.')
        self.tips.state(['!alternate','selected' if self.app.tips else '!selected'])
        ttk.Label(box,text='JPEG · Qualität 100 · 4:4:4 · verlustbehaftet').grid(row=4,columnspan=2,sticky='w')
        ttk.Separator(box).grid(row=6,columnspan=2,sticky='ew',pady=14)
        ttk.Label(box,text=f'Über Pagina   ·   {VERSION}').grid(row=7,columnspan=2,sticky='w')
        self.bind("<F1>", lambda e: hilfe.anzeigen(self, "Einstellungen"))
        return self.order

    def buttonbox(self):
        bar = ttk.Frame(self,padding=(20,8,20,16))
        bar.pack(fill='x')
        for label,fn,style,tip in [('Übernehmen',self.ok,'Primaer.TButton','Einstellungen speichern · Eingabe'),
                                  ('Abbrechen',self.cancel,'TButton','Ohne Änderungen schließen · Esc')]:
            btn = ttk.Button(bar,text=label,command=fn,style=style)
            btn.tipp = tip
            btn.pack(side='right',padx=4)
        self.bind('<Return>',self.ok)
        self.bind('<Escape>',self.cancel)

    def validate(self):
        q = 100
        self.result = (q,self.order.current()==0,self.pages.instate(['selected']),self.tips.instate(['selected']))
        return True


HINWEISE = {
    'Speichern':'Aktuelles Bild speichern · Strg+S',
    'Speicherarbeitsplatz':'Offene Bilder auswählen und speichern',
    'Ordner wechseln':'Bildordner auswählen',
    'Einstellungen':'Sortierung, Seitenleiste, Tooltips und JPEG-Profil',
    'Seiten':'Miniaturen ein- oder ausblenden',
    'Links':'90° nach links drehen · L', 'Rechts':'90° nach rechts drehen · R',
    '180°':'Um 180° drehen · U', 'Reset':'Drehung zurücksetzen, Ausschnitt erhalten · 0',
    'Rahmen löschen':'Zuschnitt entfernen · Entf',
    'Rückgängig':'Letzte Bearbeitung zurücknehmen · Strg+Z',
    'Wiederholen':'Bearbeitung wiederholen · Strg+Y',
    'Original':'Unveränderte Quelle anzeigen', 'Rahmen':'Drehen und Zuschnitt bearbeiten',
    'Vorschau':'Ergebnis mit Drehung und Zuschnitt anzeigen',
    'chevron-left':'Vorheriges Bild · ← / ↑', 'chevron-right':'Nächstes Bild · → / ↓',
    '−10':'Zehn Bilder zurück · Strg+↑', '+10':'Zehn Bilder vor · Strg+↓',
    'zoom-in':'Vergrößern · Strg+Mausrad auf', 'zoom-out':'Verkleinern · Strg+Mausrad ab',
    'Einpassen':'Ganzes Bild einpassen', '1:1':'Ein Bildpixel je Anzeigepixel',
    'Abbrechen':'Nach der aktuellen Datei anhalten',
}


def werkzeughinweise(app):
    root = app.r
    timer = popup = None

    def hide(event=None):
        nonlocal timer,popup
        if timer is not None:
            root.after_cancel(timer)
            timer = None
        if popup is not None:
            tip,popup = popup,None
            tip.destroy()

    def enter(event):
        nonlocal timer
        w = event.widget
        if not isinstance(w,tk.Misc) or not app.tips or app.drag:
            return
        text = getattr(w,'tipp',None)
        if not text and isinstance(w,(ttk.Button,ttk.Radiobutton)):
            text = w.cget('text')
        if not text:
            return
        hide()
        def show():
            nonlocal popup,timer
            timer = None
            if not app.tips or not w.winfo_exists():
                return
            x,y = root.winfo_pointerxy()
            if root.winfo_containing(x,y)!=w:
                return
            popup = tk.Toplevel(w.winfo_toplevel())
            popup.withdraw()
            popup.overrideredirect(True)
            tk.Label(popup,text=text,bg=GRUEN,fg=CREME,padx=10,pady=6,
                     font=('Segoe UI',10)).pack()
            popup.update_idletasks()
            x = min(x+10,root.winfo_rootx()+root.winfo_width()-popup.winfo_reqwidth()-8)
            if y+30+popup.winfo_reqheight()>root.winfo_rooty()+root.winfo_height():
                y -= popup.winfo_reqheight()+35
            popup.geometry(f'+{x}+{y+22}')
            popup.deiconify()
        timer = root.after(480,show)
    root.bind_all('<Enter>',enter,add='+')
    for event in ('<Leave>','<ButtonPress>','<KeyPress>','<Unmap>'):
        root.bind_all(event,hide,add='+')
