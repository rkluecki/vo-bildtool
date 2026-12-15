"""Nur synthetische Integrationsproben im eigenen temporären Verzeichnis."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

testordner = Path(__file__).resolve().parent
sys.path[:0] = [str(testordner.parent), str(testordner)]
from PIL import Image, ImageCms, JpegImagePlugin
from kern import speicherlauf as sl, bearbeitung as b, dateizugriff as dz, bildformat as bf
from kern.modell import Fehler, Status
from schriftprobe import muster


class Basis(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        self.p=self.d/"test.png"
        self.k=self.d/"export.png"
        im=Image.new("RGB",(93,61),"white")
        im.putpixel((7,13),(33,0,70))
        im.save(self.p)
        self.alt=self.p.read_bytes()
        self.s=sl.Sitzung()
        self.x=self.s.laden(self.p)
        self.ed=self.s.bearbeiten(self.x,b.drehen,90)

    def plan(self):
        return self.s.planen(ersetzen=True)

    def neuer(self,i):
        p=self.d/f"Bild{i}.png"
        p.write_bytes(self.alt)
        return self.s.bearbeiten(self.s.laden(p),b.drehen,180)

    def jpeg(self,orient=1,extra=False,*,produktiv=False):
        self.j=self.d/"brief.jpg"
        self.ex=Image.Exif()
        self.ex[274]=orient
        self.ex[315]="Pagina"
        self.ex[306]="1871:06:01 10:00:00"
        if extra:
            self.ex[33434]=(1,200)
        self.icc=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        muster("times.ttf",(25,21,17),(249,248,241),1).save(
            self.j,quality=95,subsampling=0,dpi=(300,200),exif=self.ex,icc_profile=self.icc)
        self.s=sl.Sitzung(jpeg=produktiv,jpeg_test=not produktiv)
        s=self.s.laden(self.j)
        s=self.s.bearbeiten(s,b.drehen,90)
        return self.s.bearbeiten(s,b.zuschnitt,(10,10,300,330))


class Funktion(Basis):
    def test_Einzelbild_Reset_Vorschau(self):
        s=self.s.bearbeiten(self.ed,b.zuschnitt,(10,70,25,90))
        s=self.s.bearbeiten(s,b.reset)
        s=self.s.bearbeiten(s,b.zurueck)
        s=self.s.bearbeiten(s,b.wiederholen)
        _,v=self.s.vorschau(s)
        self.assertEqual(v.size,(20,15))
        self.assertEqual(v.getpixel((4,3)),(33,0,70))
        r,=self.s.speichern(self.plan())
        self.assertEqual(r.status,Status.ERFOLG,r)
        neu=self.s.stand(self.p)
        self.assertFalse(neu.geaendert)
        self.assertEqual(self.s.vorschau(neu)[1].tobytes(),v.tobytes())
        self.assertEqual(self.plan(),())

    def test_D02_Auswahl_Kopie(self):
        z=self.neuer(2)
        plan=self.s.planen([self.p],kopien={self.p:self.k})
        r,=self.s.speichern(plan)
        self.assertEqual(r.status,Status.ERFOLG)
        self.assertTrue(self.s.stand(self.p).exportiert)
        self.assertEqual(self.s.stand(z.quelle.pfad),z)
        self.assertEqual(len(self.plan()),2)
        self.assertEqual(self.p.read_bytes(),self.alt)
        self.assertEqual(self.k.read_bytes()[:8],self.alt[:8])

    def test_Auswahl_Ersatz(self):
        s2,s3=self.neuer(2),self.neuer(3)
        p2,p3=s2.quelle.pfad,s3.quelle.pfad
        r=self.s.speichern(self.s.planen([p2,p3],ersetzen=True))
        self.assertEqual([x.status for x in r],[Status.ERFOLG]*2)
        self.assertEqual(len(self.plan()),1)
        self.assertEqual(self.p.read_bytes(),self.alt)

    def test_D05_Stapel_lokaler_Fehler(self):
        bad=self.neuer(2)
        self.neuer(3)
        bad.quelle.pfad.write_bytes(b"fremd")
        r=self.s.speichern(self.plan())
        self.assertEqual([e.status for e in r],[Status.ERFOLG,Status.FEHLER,Status.ERFOLG])
        self.assertEqual(self.s.stand(bad.quelle.pfad),bad)
        self.assertEqual(bad.quelle.pfad.read_bytes(),b"fremd")

    def test_Abbruch_am_Dateirand(self):
        self.neuer(2)
        log=[]
        r=self.s.speichern(self.plan(),abbruch=lambda:bool(log),melden=log.append)
        self.assertEqual(tuple(log),r)
        self.assertEqual([e.status for e in r],[Status.ERFOLG,Status.OFFEN])

    def test_JPEG_Orientierungen_Kopie(self):
        for i in range(1,9):
            with self.subTest(orient=i):
                s=self.jpeg(i,produktiv=True)
                alt=self.j.read_bytes()
                v=self.s.vorschau(s)[1]
                k=self.d/f"ausgabe{i}.jpeg"
                r,=self.s.speichern(self.s.planen(kopien={self.j:k}))
                self.assertEqual(r.status,Status.ERFOLG,r.meldung)
                self.assertEqual(self.j.read_bytes(),alt)
                with Image.open(k) as im:
                    self.assertEqual(im.size,(290,320))
                    self.assertEqual(im.info["icc_profile"],self.icc)
                    self.assertEqual(im.info["dpi"],(200,300) if i<5 else (300,200))
                    self.assertEqual(im.getexif()[274],1)
                    self.assertEqual(im.getexif()[315],"Pagina")
                    self.assertEqual(im.getexif()[306],self.ex[306])
                    self.assertEqual(JpegImagePlugin.get_sampling(im),0)
                    self.assertTrue(all(v==1 for t in im.quantization.values() for v in t))
                    with Image.open(io.BytesIO(bf.jpeg_probe(v))) as ref:
                        self.assertEqual(im.tobytes(),ref.tobytes())

    def test_JPEG_Produktiv_Qualitaet(self):
        self.jpeg(produktiv=True)
        alt=self.j.read_bytes()
        with self.assertRaises(Fehler):
            self.s.speichern(self.s.planen(ersetzen=True,qualitaet=95))
        self.assertEqual(self.j.read_bytes(),alt)

    def test_JPEG_Ersatz(self):
        self.jpeg(produktiv=True)
        r,=self.s.speichern(self.plan())
        self.assertEqual(r.status,Status.ERFOLG,r.meldung)
        self.assertEqual(self.s.stand(self.j).groesse,(290,320))
        self.assertEqual(dz.pruefe_reste(self.d),"frei")

    def test_JPEG_konfigurierbar(self):
        self.jpeg()
        for q in (80,95,100):
            k=self.d/f"q{q}.jpg"
            r,=self.s.speichern(self.s.planen(kopien={self.j:k},qualitaet=q))
            self.assertEqual(r.status,Status.ERFOLG,r.meldung)
            with Image.open(k) as im:
                self.assertEqual(JpegImagePlugin.get_sampling(im),0)
                self.assertEqual(im.quantization[0][0],{80:6,95:2,100:1}[q])

    def test_JPEG_ohne_exif(self):
        p=self.d/"plain.jpg"
        Image.new("RGB",(64,32),"red").save(p)
        s=sl.Sitzung(jpeg_test=True)
        s.bearbeiten(s.laden(p),b.drehen,90)
        r,=s.speichern(s.planen(ersetzen=True))
        self.assertEqual(r.status,Status.ERFOLG,r.meldung)
        with Image.open(p) as im:
            self.assertNotIn("dpi",im.info)
            self.assertFalse(im.getexif())

    def test_Cache_Kopien(self):
        im=self.s.vorschau(self.ed)[1]
        im.paste("red",(0,0,10,10))
        self.assertEqual(self.s.vorschau(self.ed)[1].getpixel((0,0)),(255,255,255))

    def test_Cache_LRU(self):
        s=sl.Sitzung(25000)
        a=s.laden(self.p)
        k=self.d/"2.png"
        k.write_bytes(self.alt)
        s.laden(k)
        with patch.object(dz,"lesen",wraps=dz.lesen) as read:
            s.vorschau(a)
            self.assertEqual(read.call_count,1)
        self.assertLessEqual(s.cache_bytes,25000)

    def test_ACL_geerbt(self):
        r,=self.s.speichern(self.plan())
        self.assertEqual(r.status,Status.ERFOLG,r.meldung)



    def test_JPEG_Schriftkorpus_ueber_Sitzung(self):
        import math
        for font,farbe,grund,breite in [
                ("times.ttf",(25,21,17),(249,248,241),1),
                ("georgia.ttf",(119,98,79),(224,214,178),1),
                ("timesbd.ttf",(26,49,121),(242,224,182),2)]:
            p=self.d/(font+".jpg")
            p.write_bytes(bf.jpeg_probe(muster(font,farbe,grund,breite),95))
            s=sl.Sitzung(jpeg_test=True)
            a=s.bearbeiten(s.laden(p),b.drehen,270)
            a=s.bearbeiten(a,b.zuschnitt,(10,10,350,890))
            ref=s.vorschau(a)[1]
            r,=s.speichern(s.planen(ersetzen=True))
            self.assertEqual(r.status,Status.ERFOLG,r.meldung)
            with Image.open(p) as out:
                diff=[abs(x-y) for x,y in zip(ref.tobytes(),out.tobytes(),strict=True)]
                mse=sum(x*x for x in diff)/len(diff)
                self.assertLessEqual(max(diff),5)
                self.assertLessEqual(mse,65025/(10**5.5))

    def test_B08_manuelle_Klaerung(self):
        # Externe Klärung wird durch den Ersteller des Testfragments simuliert.
        fremd=self.d/".pag-unklar.neu"
        fremd.write_bytes(b"fremd")
        plan=self.plan()
        self.assertEqual(self.s.speichern(plan)[0].status,Status.HALT)
        with self.assertRaises(Fehler):
            self.s.klaeren(self.p,bestaetigt=True)
        self.assertEqual(fremd.read_bytes(),b"fremd")
        fremd.rename(self.d/"extern-geprueft.bin")
        with self.assertRaises(Fehler):
            self.s.speichern(plan)
        self.assertTrue(self.s.klaeren(self.p,bestaetigt=True)["frei"])
        with self.assertRaises(Fehler):
            self.s.speichern(plan)
        with self.assertRaises(Fehler):
            self.s.laden(self.p)
        neu=self.s.laden(self.p,verwerfen=True)
        self.assertFalse(neu.geaendert)

    def test_Abbruch_bei_Kopie(self):
        z=self.neuer(2)
        kopien={self.p:self.k,z.quelle.pfad:self.d/"zweite.png"}
        plan=self.s.planen(kopien=kopien)
        r=self.s.speichern(plan,abbruch=lambda:self.k.exists())
        self.assertEqual([x.status for x in r],[Status.ERFOLG,Status.OFFEN])
        self.assertFalse(self.s.stand(z.quelle.pfad).exportiert)
        self.assertTrue(self.s.stand(self.p).exportiert)


class Schutz(Basis):

    def test_keine_Klaerung_ohne_Halt(self):
        with self.assertRaises(Fehler):
            self.s.klaeren(self.p,bestaetigt=True)
        self.assertEqual(self.s.stand(self.p),self.ed)

    def test_Wiederholter_Auftrag(self):
        plan=self.s.planen(kopien={self.p:self.k})
        self.assertEqual(self.s.speichern(plan)[0].status,Status.ERFOLG)
        with self.assertRaises(Fehler):
            self.s.speichern(plan)

    def test_JPEG_falsches_Format(self):
        self.jpeg()
        r,=self.s.speichern(self.s.planen(kopien={self.j:self.k}))
        self.assertEqual(r.status,Status.FEHLER)
        self.assertFalse(self.k.exists())

    def test_JPEG_Konflikt_Schutz(self):
        self.jpeg()
        plan=self.plan()
        data=bytearray(self.j.read_bytes())
        data[-8]^=1
        self.j.write_bytes(data)
        r,=self.s.speichern(plan)
        self.assertEqual(r.status,Status.FEHLER)
        self.assertEqual(self.j.read_bytes(),data)

    def test_JPEG_vertauschter_Strom(self):
        stand=self.jpeg()
        raw,ref=bf.jpeg_kodieren(self.j.read_bytes(),stand.plan,stand.groesse,100)
        anders,_=bf.jpeg_kodieren(self.j.read_bytes(),stand.plan,stand.groesse,95)
        self.assertNotEqual(raw,anders)
        with self.assertRaises(Fehler):
            bf.jpeg_kontrolle(anders,ref)

    def test_JPEG_falscher_Strom(self):
        self.jpeg()
        with patch.object(bf,"jpeg_kodieren",side_effect=Fehler("JPEG gesperrt")):
            r,=self.s.speichern(self.plan())
        self.assertEqual(r.status,Status.FEHLER)
        self.assertEqual(dz.pruefe_reste(self.d),"frei")

    def test_Kein_Neuschreiben_Mehrbild(self):
        for fmt in ("GIF","TIFF"):
            p=self.d/("mehr."+fmt.lower())
            Image.new("RGB",(25,18),"red").save(p,fmt,save_all=True,
                append_images=[Image.new("RGB",(25,18),"green")])
            alt=p.read_bytes()
            s=sl.Sitzung(jpeg_test=True)
            s.bearbeiten(s.laden(p),b.drehen,90)
            r,=s.speichern(s.planen(ersetzen=True))
            self.assertEqual(r.status,Status.FEHLER)
            self.assertEqual(p.read_bytes(),alt)

    def test_ACL_explizit(self):
        # Nur die Testdatei. Geerbte ACEs werden explizit kopiert.
        subprocess.run(["icacls.exe",str(self.p),"/inheritance:d"],check=True,capture_output=True)
        s=sl.Sitzung()
        s.bearbeiten(s.laden(self.p),b.drehen,90)
        r,=s.speichern(s.planen(ersetzen=True))
        self.assertEqual(r.status,Status.FEHLER,r)
        self.assertIn("Berechtigungen",r.meldung)
        self.assertEqual(self.p.read_bytes(),self.alt)
        self.assertEqual(dz.pruefe_reste(self.d),"frei")

    def test_JPEG_ohne_Testfreigabe(self):
        self.jpeg()
        s=sl.Sitzung()
        s.bearbeiten(s.laden(self.j),b.drehen,90)
        r,=s.speichern(s.planen(ersetzen=True))
        self.assertEqual(r.status,Status.FEHLER)

    def test_JPEG_unbekannte_EXIF(self):
        self.jpeg(extra=True,produktiv=True)
        alt=self.j.read_bytes()
        r,=self.s.speichern(self.plan())
        self.assertEqual(r.status,Status.FEHLER)
        self.assertEqual(self.j.read_bytes(),alt)

    def test_JPEG_fremdes_APP(self):
        self.jpeg(produktiv=True)
        alt=self.j.read_bytes()
        self.j.write_bytes(alt[:2]+b"\xff\xed\x00\x06abcd"+alt[2:])
        s=self.s.laden(self.j,verwerfen=True)
        self.s.bearbeiten(s,b.drehen,180)
        r,=self.s.speichern(self.plan())
        self.assertEqual(r.status,Status.FEHLER)

    def test_Revision_ABA(self):
        plan=self.plan()
        s=self.s.bearbeiten(self.ed,b.reset)
        self.s.bearbeiten(s,b.drehen,90)
        with self.assertRaises(Fehler):
            self.s.speichern(plan)
        self.assertEqual(self.p.read_bytes(),self.alt)

    def test_Revision_neu_geladen(self):
        plan=self.plan()
        with self.assertRaises(Fehler):
            self.s.laden(self.p)
        self.s.bearbeiten(self.s.laden(self.p,verwerfen=True),b.drehen,90)
        with self.assertRaises(Fehler):
            self.s.speichern(plan)

    def test_Verspaetete_Antwort(self):
        r,=self.s.speichern(self.s.planen(kopien={self.p:self.k}))
        neu=self.s.bearbeiten(self.s.stand(self.p),b.drehen,90)
        with self.assertRaises(Fehler):
            sl.uebernehmen(neu,r)
        self.assertEqual(neu,self.s.stand(self.p))

    def test_Revision_waehrend_Lauf(self):
        start,weiter=threading.Event(),threading.Event()
        real=bf.kontrolliere
        def warte(*args):
            start.set()
            if not weiter.wait(10):
                raise TimeoutError
            return real(*args)
        r=[]
        plan=self.plan()
        with patch.object(bf,"kontrolliere",warte):
            t=threading.Thread(target=lambda:r.extend(self.s.speichern(plan)))
            t.start()
            try:
                self.assertTrue(start.wait(10))
                with self.assertRaises(Fehler):
                    self.s.bearbeiten(self.ed,b.reset)
                with self.assertRaises(Fehler):
                    self.s.speichern(plan)
                with self.assertRaises(Fehler):
                    self.s.laden(self.p,verwerfen=True)
            finally:
                weiter.set()
                t.join(10)
        self.assertEqual(r[0].status,Status.ERFOLG)

    def test_Cache_kein_Identitaetsersatz(self):
        data=bytearray(self.alt)
        data[-1]^=1
        self.p.write_bytes(data)
        t=self.ed.quelle.zeit_ns
        os.utime(self.p,ns=(t,t))
        self.s.vorschau(self.ed)
        r,=self.s.speichern(self.plan())
        self.assertEqual(r.status,Status.FEHLER)
        self.assertEqual(self.p.read_bytes(),data)

    def test_Cache_externe_Aenderung(self):
        self.p.write_bytes(b"fremd")
        with self.assertRaises(Fehler):
            self.s.vorschau(self.ed)
        self.assertEqual(self.s.cache_bytes,0)

    def test_D05_Pruefhalt(self):
        self.neuer(2)
        with patch.object(dz,"_entfernen",side_effect=OSError("Abbruch")):
            r=self.s.speichern(self.plan())
        self.assertEqual([e.status for e in r],[Status.HALT,Status.OFFEN])
        self.assertFalse(dz.klaerung(self.d)["frei"])

    def test_Klaerung(self):
        m=self.d/".pag-unklar.hinweis"
        m.write_bytes(b"fremd")
        d=dz.klaerung(self.d)
        self.assertFalse(d["frei"])
        self.assertIn(m.name,d["namen"])
        self.assertIn("Nichts löschen",d["schritt"])
        self.assertEqual(self.s.speichern(self.plan())[0].status,Status.HALT)
        self.assertEqual(m.read_bytes(),b"fremd")
        self.assertEqual(self.p.read_bytes(),self.alt)


if __name__=="__main__":
    unittest.main(verbosity=2)
