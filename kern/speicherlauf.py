"""Ein Dateiweg für Einzelbild, Auswahl und Stapel."""
from dataclasses import replace
from pathlib import Path
from collections import OrderedDict
from threading import RLock

from . import bildformat, dateizugriff
from .bearbeitung import transformiere
from .modell import Auftrag, Ergebnis, Fehler, Pruefhalt, Stand, Status


def laden(pfad):
    quelle, daten = dateizugriff.lesen(pfad)
    im, _, _ = bildformat.lesen(daten)
    return Stand(quelle, im.size)


def vorschau(stand, groesse=None):
    fassung, daten = dateizugriff.lesen(stand.quelle.pfad)
    if fassung != stand.quelle:
        raise Fehler("Vorschau veraltet. Neu laden.")
    im, _, _ = bildformat.lesen(daten)
    if im.size != stand.groesse:
        raise Fehler("Falsche Bezugsfläche.")
    v = bildformat.anwenden(im, stand.plan)
    if groesse:
        v.thumbnail(groesse)
    return stand, v


def jpeg_messung(auftrag):
    """JPEG ausschließlich als Messstrom, ohne Zugriff auf ein Schreibziel."""
    _, bild = vorschau(auftrag.stand)
    return bildformat.jpeg_probe(bild, auftrag.qualitaet)


def vorbereiten(staende, auswahl=None, *, ersetzen=False, kopien=None, qualitaet=100):
    """Ohne Auswahl alle Änderungen. Einzelbild als Auswahl mit einem Pfad."""
    if ersetzen == (kopien is not None):
        raise Fehler("Entweder Kopierziele oder bewusstes Ersetzen wählen.")
    if type(qualitaet) is not int or not 1 <= qualitaet <= 100:
        raise Fehler("Ungültige Qualitätsstufe.")
    liste = tuple(staende)
    quellen = {s.quelle.pfad for s in liste}
    if len(quellen)!=len(liste):
        raise Fehler("Doppelte Quelle.")
    wahl = quellen if auswahl is None else set(auswahl)
    if not wahl <= quellen:
        raise Fehler("Auswahl veraltet.")
    plan = []
    ziele = set()
    for s in liste:
        p = s.quelle.pfad
        if not s.geaendert or p not in wahl:
            continue
        if not ersetzen and (p not in kopien or kopien[p] is None):
            raise Fehler("Kopierziel fehlt.")
        k = None if ersetzen else Path(kopien[p])
        if k is not None and (k in ziele or k in quellen):
            raise Fehler("Zielkonflikt im Stapel.")
        ziele.add(k)
        plan.append(Auftrag(s,k,qualitaet))
    return tuple(plan)


def _speichern(auftrag, aktuell, *, jpeg_test=False):
    s = auftrag.stand
    def erzeugen(daten):
        if not s.geaendert:
            raise Fehler("Keine Änderungen.")
        if aktuell(s.quelle.pfad)!=s:
            raise Fehler("Auftrag veraltet.")
        fmt = bildformat.formatname(daten)
        endungen = {"PNG":(".png",),"BMP":(".bmp",),"TIFF":(".tif",".tiff")}.get(fmt,())
        if fmt=="JPEG" and jpeg_test:
            endungen=(".jpg",".jpeg")
        if not endungen:
            raise Fehler(f"{fmt} nur zur Ansicht zugelassen.")
        if any(p.suffix.lower() not in endungen for p in (s.quelle.pfad,auftrag.ziel)):
            raise Fehler("Endung und tatsächliches Format stimmen nicht überein.")
        if fmt=="JPEG":
            return bildformat.jpeg_kodieren(daten,s.plan,s.groesse,auftrag.qualitaet)
        return bildformat.kodieren(daten,s.plan,s.groesse)

    def punkt(phase):
        if phase=="vorher" and aktuell(s.quelle.pfad)!=s:
            raise Fehler("Revision zwischenzeitlich geändert.")

    def pruefen(data,soll):
        if soll[1]=="JPEG" and jpeg_test:
            bildformat.jpeg_kontrolle(data,soll)
        else:
            bildformat.kontrolliere(data,soll)

    try:
        final = dateizugriff.speichern(s.quelle,auftrag.kopie,erzeugen,pruefen,punkt)
        _, (l,t,r,b) = transformiere(s.plan,s.groesse)
        return Ergebnis(auftrag,Status.ERFOLG,"Ausgabe geprüft.",final,(r-l,b-t))
    except Pruefhalt as exc:
        return Ergebnis(auftrag,Status.HALT,str(exc))
    except Fehler as exc:
        return Ergebnis(auftrag,Status.FEHLER,str(exc))
    except Exception as exc:
        # Der Aufrufer erhält auch bei Fremdfehlern einen vollständigen Laufstatus.
        return Ergebnis(auftrag,Status.HALT,
                        f"Vorgang angehalten. Dateistand prüfen. {type(exc).__name__}: {exc}")


def uebernehmen(stand, ergebnis):
    if stand!=ergebnis.auftrag.stand:
        raise Fehler("Neuere Revision bleibt erhalten. Dateistand prüfen.")
    if ergebnis.status!=Status.ERFOLG:
        return stand
    if ergebnis.auftrag.kopie is not None:
        return replace(stand,exportiert=True)
    return Stand(ergebnis.fassung,ergebnis.groesse,stand.revision+1)


def _stapel(plan, *, aktuell, jpeg_test=False, abbruch=lambda:False, melden=lambda e:None):
    ergebnisse = []
    halt = False
    for a in plan:
        if halt or abbruch():
            halt = True
            e = Ergebnis(a,Status.OFFEN,"Nicht begonnen.")
        else:
            e = _speichern(a,aktuell,jpeg_test=jpeg_test)
            halt = e.status==Status.HALT
        ergebnisse.append(e)
        try:
            melden(e)
        except Exception:
            # Nie eine erfolgreiche Ausgabe wegen eines Meldungsfehlers wiederholen.
            halt = True
    return tuple(ergebnisse)


class Sitzung:
    """Einziger öffentlicher Speicherweg. Änderungen während des Laufs ablehnen."""

    def __init__(self, budget=64*1024**2, *, jpeg=False, jpeg_test=False):
        if type(budget) is not int or budget<0:
            raise Fehler("Ungültiges Cachebudget.")
        self._lock = RLock()
        self._lauf = False
        self._staende = {}
        self._gesperrt = set()
        self._neuladen = set()
        self._cache = OrderedDict()
        self._budget = budget
        self._bytes = 0
        self._produktiv_jpeg = jpeg is True
        self._jpeg = self._produktiv_jpeg or jpeg_test is True
        self._revision = 0

    @property
    def cache_bytes(self):
        with self._lock:
            return self._bytes

    def _frei(self):
        if self._lauf:
            raise Fehler("Speichern läuft. Änderung nach Abschluss wiederholen.")

    def _entfernen(self, p):
        paar = self._cache.pop(p,None)
        if paar:
            self._bytes -= paar[2]
            paar[1].close()

    def _merken(self, s, im):
        # Nur dekodierte Pixel behalten, keine Metadaten oder weiteren Dateistreams.
        p = s.quelle.pfad
        self._entfernen(p)
        kosten = 4*im.width*im.height+1024
        if kosten>self._budget or im.mode not in ("L","RGB","RGBA"):
            return
        while self._bytes+kosten>self._budget or len(self._cache)>=64:
            self._entfernen(next(iter(self._cache)))
        pixel = im.copy()
        pixel.info.clear()
        self._cache[p] = (s.quelle,pixel,kosten)
        self._bytes += kosten

    def stand(self,p):
        with self._lock:
            return self._staende.get(Path(p))

    def klaeren(self,p,*,bestaetigt=False):
        """Lesender Befund. Nach externer Klärung muss die Quelle neu geladen werden."""
        with self._lock:
            self._frei()
            p=Path(p)
            befund=dateizugriff.klaerung(p.parent)
            if bestaetigt:
                if p not in self._gesperrt:
                    raise Fehler("Kein Prüfhalt für diesen Pfad.")
                if not befund["frei"]:
                    raise Fehler("Reste nicht geklärt. Keine Freigabe.")
                self._entfernen(p)
                self._gesperrt.discard(p)
                # Ursprüngliche Vormerkung bis zur bewussten Neuladung erhalten.
                if p in self._staende:
                    self._revision+=1
                    self._staende[p]=replace(self._staende[p],revision=self._revision)
                    self._neuladen.add(p)
            return befund

    def _pruefe(self,p,*,laden=False):
        if not laden and p in self._neuladen:
            raise Fehler("Dateistand vor Weiterarbeit neu laden.")
        if p in self._gesperrt:
            raise Fehler("Prüfhalt. Klärung bestätigen und Quelle neu laden.")

    def laden(self,p,*,verwerfen=False):
        with self._lock:
            self._frei()
            p=Path(p)
            self._pruefe(p,laden=True)
            alt=self.stand(p)
            if alt and alt.geaendert and not verwerfen:
                raise Fehler("Offene Bearbeitung zuerst abschließen oder ausdrücklich verwerfen.")
            self._entfernen(p)
            self._staende.pop(p,None)
            f,daten=dateizugriff.lesen(p,anzeige=True)
            im,_,_=bildformat.lesen(daten)
            self._revision+=1
            s=Stand(f,im.size,self._revision)
            self._staende[p]=s
            self._neuladen.discard(p)
            self._merken(s,im)
            return s

    def bearbeiten(self,s,aktion,*args):
        with self._lock:
            self._frei()
            p=s.quelle.pfad
            self._pruefe(p)
            if self.stand(p)!=s:
                raise Fehler("Bearbeitungsstand veraltet.")
            neu=aktion(s,*args)
            if neu.quelle!=s.quelle or neu.groesse!=s.groesse or self.stand(p)!=s:
                raise Fehler("Unzulässiger Fassungswechsel.")
            transformiere(neu.plan,neu.groesse)
            if neu!=s:
                self._revision+=1
                self._staende[p]=replace(neu,revision=self._revision)
            return self._staende[p]

    def vorschau(self,s,groesse=None,*,basis=False):
        with self._lock:
            self._frei()
            p=s.quelle.pfad
            self._pruefe(p)
            if self.stand(p)!=s:
                raise Fehler("Ansicht veraltet.")
            try:
                st=p.lstat()
                f=s.quelle
                if (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=(f.volume,f.datei,f.laenge,f.zeit_ns):
                    raise Fehler("Quelle geändert. Neu laden.")
            except (OSError,Fehler):
                self._entfernen(p)
                raise
            if p in self._cache and self._cache[p][0]==f:
                self._cache.move_to_end(p)
                im=self._cache[p][1]
            else:
                neu,daten=dateizugriff.lesen(p,anzeige=True)
                if neu!=f:
                    raise Fehler("Quelle geändert. Neu laden.")
                im,_,_=bildformat.lesen(daten)
                self._merken(s,im)
            ansicht=im.copy() if basis else bildformat.anwenden(im,s.plan)
            if groesse:
                ansicht.thumbnail(groesse)
            return s,ansicht

    def planen(self,auswahl=None,**optionen):
        with self._lock:
            self._frei()
            return vorbereiten(self._staende.values(),auswahl,**optionen)

    def speichern(self,plan,*,abbruch=lambda:False,melden=lambda e:None):
        with self._lock:
            self._frei()
            plan=tuple(plan)
            quellen=set()
            ziele=set()
            for a in plan:
                p=a.stand.quelle.pfad
                self._pruefe(p)
                self._pruefe(a.ziel)
                if self._produktiv_jpeg and a.qualitaet != 100:
                    raise Fehler("Produktive JPEG-Qualität muss 100 sein.")
                if a.stand!=self.stand(p):
                    raise Fehler("Veralteter Auftrag. Auswahl erneut bestätigen.")
                if p in quellen or a.ziel in ziele or (
                        a.kopie is not None and a.ziel in self._staende):
                    raise Fehler("Doppelte Quelle oder kollidierendes Ziel.")
                quellen.add(p)
                ziele.add(a.ziel)
            self._lauf=True

        def abschluss(e):
            with self._lock:
                p=e.auftrag.stand.quelle.pfad
                if e.status==Status.ERFOLG:
                    s=uebernehmen(self._staende[p],e)
                    self._revision+=1
                    self._staende[p]=replace(s,revision=self._revision)
                if e.status==Status.HALT:
                    self._gesperrt.update((p,e.auftrag.ziel))
                if e.status==Status.HALT or (e.auftrag.kopie is None and e.status==Status.ERFOLG):
                    self._entfernen(p)
            melden(e)

        try:
            return _stapel(plan,aktuell=self.stand,abbruch=abbruch,melden=abschluss,
                           jpeg_test=self._jpeg)
        finally:
            with self._lock:
                self._lauf=False
