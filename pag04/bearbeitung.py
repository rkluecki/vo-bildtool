"""Befehle und Rückmeldungen der Sitzung für Bilddateien."""
from concurrent.futures import wait
from queue import SimpleQueue
from .speicherplatz import Speicherplatz
from tkinter import messagebox
from PIL import Image
from kern import bearbeitung as b
from kern.speicherlauf import Status


class Bearbeitung:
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

    def arbeitsplatz(self,aktuell=False):
        if self.busy or self.panel:
            return
        if self.halts:
            self.go(self.files.index(next(iter(self.halts))))
            return
        if self.pending_loads or (not self.s and aktuell):
            self.note.set('Laden abwarten oder ein lesbares Bild auswählen.')
            return
        if aktuell and self.i not in self.marks:
            self.note.set('Aktuelles Bild hat keine offene Bearbeitung.')
            return
        self.drag = None
        self.panel = Speicherplatz(self,aktuell)

    def speichern(self,indices,mode):
        if self.busy or self.halts or not indices or not set(indices)<=self.marks.keys():
            raise ValueError('Auswahl erneut prüfen.')
        paths = [self.files[i] for i in sorted(indices)]
        if any((self.testquellen and p not in self.testquellen) or p.resolve()!=p or p.is_symlink() for p in paths):
            raise ValueError('Quelle unzulässig oder umgeleitet.')
        if mode=='kopie':
            targets = {}
            for p in paths:
                k = 1
                while (ziel:=p.with_name(f'Kopie-{p.stem}-{k}{p.suffix}')).exists():
                    k += 1
                targets[p] = ziel
            plan = self.core.planen(paths,kopien=targets)
        elif mode=='original':
            plan = self.core.planen(paths,ersetzen=True)
        else:
            raise ValueError('Speicherziel wählen.')
        if len(plan)!=len(paths):
            raise ValueError('Bearbeitungsstand geändert. Auswahl erneut prüfen.')
        self.stop.clear()
        q = SimpleQueue()
        miniatur = self.job

        def speichern_nach_miniatur():
            if miniatur is not None:
                wait([miniatur])
            return self.core.speichern(plan,abbruch=self.stop.is_set,melden=q.put)

        f = self.pool.submit(speichern_nach_miniatur)
        self.busy = True
        self.working(True)
        self.workspace.state(['disabled'])
        self.progress.configure(maximum=len(plan),value=0)
        results = []
        def poll():
            done = f.done()
            while not q.empty():
                results.append(q.get())
            n = sum(e.status!=Status.OFFEN for e in results)
            self.progress.configure(value=n)
            if self.panel:
                self.panel.progress(results,len(plan))
            self.note.set('Abbruch nach aktueller Datei …' if self.stop.is_set() else f'Speichern   {n} / {len(plan)}')
            if not done:
                self.r.after(30,poll)
                return
            self.busy = False
            self.working(False)
            self.workspace.state(['!disabled'])
            try:
                f.result()
                self.results = tuple(results)
                replaced = set()
                for e in results:
                    p = e.auftrag.stand.quelle.pfad
                    i = self.files.index(p)
                    if e.status==Status.HALT:
                        self.halts[p] = e
                    if e.status!=Status.ERFOLG:
                        continue
                    if e.auftrag.kopie is None:
                        self.marks.pop(i,None)
                        self.thumbs.pop(i,None)
                        replaced.add(i)
                    else:
                        self.marks[i]='  • ✓'
                if replaced:
                    self.thumb_revision += 1
                if self.panel:
                    self.panel.finish(results)
                self.strip(self.page)
                if self.i in replaced:
                    self.go(self.i)
                elif self.s:
                    self.s = self.core.stand(self.files[self.i])
                    self.overlay()
                self.note.set('Ergebnis unter „Letzter Lauf“')
                if self.halts and not self.panel:
                    self.go(self.files.index(next(iter(self.halts))))
            except Exception as exc:
                self.note.set(f'Speichern angehalten: {exc}')
                if self.panel:
                    self.panel.cancel.configure(text='Schließen')
                    self.panel.hinweis.set(str(exc))
        self.r.after(20,poll)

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
