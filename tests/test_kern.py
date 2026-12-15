"""PAG-03.3 – nur frische synthetische Dateien, keine Benutzereingaben."""
from pathlib import Path
import sys, os, tempfile, unittest, io, mmap, subprocess, json, struct, zlib
from unittest.mock import patch
from dataclasses import replace
testordner = Path(__file__).resolve().parent
sys.path[:0] = [str(testordner.parent), str(testordner)]
from PIL import Image, ImageCms, ImageOps, PngImagePlugin
from kern import bearbeitung as b, bildformat as bf, dateizugriff as dz, speicherlauf as sl
from kern.modell import Auftrag, Fehler, Pruefhalt, Stand, Plan, Status


# Die alten Einzelprüfungen erhalten eine explizite, konstante Revisionsquelle.
# Der öffentliche Integrationsweg wird separat mit echter Sitzung geprüft.
def einzelprobe(a, aktuell=None):
    return sl._speichern(a, aktuell or (lambda p:a.stand))


def stapelprobe(plan, **kwargs):
    staende={a.stand.quelle.pfad:a.stand for a in plan}
    return sl._stapel(plan,aktuell=staende.get,**kwargs)


def bild(mode="RGB"):
    x=Image.new("RGBA",(43,29))
    for i in range(43):
        for j in range(29):
            x.putpixel((i,j),(i*5,j*7,i+j,(i*9+j)%256))
    return x.convert(mode)


class Basis(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        self.p=self.d/"Quelle.png"
        bild().save(self.p)
        self.alt=self.p.read_bytes()
        self.s=sl.laden(self.p)
        self.ed=b.drehen(self.s,90)

    def lauf(self,phase=lambda x:None,check=bf.kontrolliere):
        return dz.speichern(self.s.quelle,None,lambda data:bf.kodieren(data,self.ed.plan),
                             check,phase)

    def intakt(self):
        self.assertEqual(self.p.read_bytes(),self.alt)
        self.assertEqual(list(self.d.iterdir()),[self.p])


class Positiv(Basis):
    def test_T001_ersatz(self):
        erwartet = sl.vorschau(self.ed)[1].tobytes()
        r=einzelprobe(Auftrag.ersatz(self.ed))
        self.assertEqual(r.status,Status.ERFOLG,r)
        with Image.open(self.p) as out:
            self.assertEqual(out.tobytes(), erwartet)
        self.assertEqual(r.fassung,sl.laden(self.p).quelle)
        self.assertEqual(sl.uebernehmen(self.ed,r).groesse,(29,43))
        self.assertEqual(list(self.d.iterdir()),[self.p])

    def test_T001_kopie(self):
        k=self.d/"Kopie.png"
        r=einzelprobe(Auftrag(self.ed,k))
        self.assertEqual(r.status,Status.ERFOLG,r)
        self.assertEqual(self.p.read_bytes(),self.alt)
        with Image.open(k) as out:
            self.assertEqual(out.tobytes(), sl.vorschau(self.ed)[1].tobytes())
        neu=sl.uebernehmen(self.ed,r)
        self.assertTrue(neu.exportiert and neu.geaendert)
        self.assertEqual(len(list(self.d.iterdir())),2)


    def test_T002_dreimal(self):
        for i in range(3):
            s=b.drehen(sl.laden(self.p),180)
            r=einzelprobe(Auftrag.ersatz(s))
            self.assertEqual(r.status,Status.ERFOLG,r)
            self.assertEqual(list(self.d.iterdir()),[self.p])
            self.assertEqual(dz.pruefe_reste(self.d),"frei")

    def test_T003_auswahl(self):
        alle=[]
        for i in range(5):
            p=self.d/f"{i}.png"
            p.write_bytes(self.alt)
            s=sl.laden(p)
            alle.append(b.drehen(s,90) if i<4 else s)
        for n in (1,2,4):
            wahl=[s.quelle.pfad for s in alle[:n]] if n<4 else None
            kopien={s.quelle.pfad:self.d/f"neu{n}-{i}.png" for i,s in enumerate(alle)}
            plan=sl.vorbereiten(alle,wahl,kopien=kopien)
            self.assertEqual(len(plan),n)
            self.assertTrue(all(r.status==Status.ERFOLG for r in stapelprobe(plan)))

    def test_T003_teilstatus(self):
        staende=[]
        for i in range(4):
            p=self.d/f"{i}.png"
            p.write_bytes(self.alt)
            staende.append(b.drehen(sl.laden(p),90))
        plan=sl.vorbereiten(staende,ersetzen=True)
        (self.d/"1.png").write_bytes(b"fremd")
        log=[]
        r=stapelprobe(plan,abbruch=lambda:len(log)==3,melden=log.append)
        self.assertEqual(tuple(log),r)
        self.assertEqual([x.status for x in r],[Status.ERFOLG,Status.FEHLER,Status.ERFOLG,Status.OFFEN])
        self.assertEqual((self.d/"1.png").read_bytes(),b"fremd")
        self.assertEqual((self.d/"3.png").read_bytes(),self.alt)

    def test_T007_reset(self):
        s=replace(self.s,groesse=(4000,3000))
        box=(100,200,500,600)
        for winkel,erwartet in [(90,(200,3500,600,3900)),(180,(3500,2400,3900,2800)),
                                 (270,(2400,100,2800,500))]:
            x=b.drehen(b.zuschnitt(s,box),winkel)
            self.assertEqual(b.transformiere(x.plan,x.groesse)[1],erwartet)
            y=b.zuschnitt(b.drehen(s,winkel),erwartet)
            self.assertEqual(b.reset(y).plan,Plan(0,box))
            self.assertEqual(b.wiederholen(b.zurueck(x)).plan,x.plan)
        for _ in range(4):
            s=b.drehen(s,90)
        self.assertFalse(s.geaendert)

    def test_T015_zoom(self):
        for x,y in [(0,0),(42,0),(0,28),(42,28)]:
            s=b.auswahl(self.s,(x+1,y+1,x,y),(0,0),(43,29))
            for i in range(20):
                self.assertEqual(sl.vorschau(s,(i+2,i+3))[1].getpixel((0,0)),bild().getpixel((x,y)))
            self.assertEqual(s.plan.box,(x,y,x+1,y+1))
        s=b.auswahl(self.ed,(12,22,32,42),(10,20),(58,86))
        self.assertEqual(s.plan.box,(32,1,42,11))

    def test_F05_exif(self):
        for i in range(1,9):
            ex=Image.Exif()
            ex[274]=i
            p=self.d/f"bild{i}.jpg"
            bild().save(p,exif=ex,quality=100,subsampling=0)
            s=sl.laden(p)
            with Image.open(p) as im:
                ref=ImageOps.exif_transpose(im)
            self.assertEqual(sl.vorschau(s)[1].tobytes(),ref.tobytes())
            self.assertEqual(s.groesse,ref.size)

    def profil(self,fmt,mode):
        p=self.d/("profil."+fmt.lower())
        opts={"dpi":(300,200)}
        if fmt!="BMP" and mode!="L":
            opts["icc_profile"]=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        if fmt=="PNG":
            opts["pnginfo"]=PngImagePlugin.PngInfo()
            opts["pnginfo"].add_text("Titel","Postamt")
        if fmt=="TIFF":
            opts["tiffinfo"]={270:"Postamt",315:"Pagina"}
        bild(mode).save(p,fmt,**opts)
        s=b.zuschnitt(b.drehen(sl.laden(p),90),(2,3,25,38))
        v=sl.vorschau(s)[1]
        r=einzelprobe(Auftrag.ersatz(s))
        self.assertEqual(r.status,Status.ERFOLG,r.meldung)
        with Image.open(p) as im:
            self.assertEqual(im.size,(23,35))
            self.assertEqual(im.tobytes(),v.tobytes())
            self.assertEqual(im.getpixel((0,0)),bild(mode).getpixel((39,2)))
            self.assertAlmostEqual(im.info["dpi"][0],200,delta=0.03)
            self.assertEqual(im.info.get("icc_profile"),opts.get("icc_profile"))
            if fmt=="PNG":
                self.assertEqual(im.info["Titel"],"Postamt")
            if fmt=="TIFF":
                self.assertEqual(im.tag_v2[315],"Pagina")

    def test_F01_rgb(self): self.profil("PNG","RGB")
    def test_F01_rgba(self): self.profil("PNG","RGBA")
    def test_F01_l(self): self.profil("PNG","L")
    def test_F02_bmp(self): self.profil("BMP","RGB")
    def test_F03_tiff(self): self.profil("TIFF","RGB")
    def test_F03_tiff_l(self): self.profil("TIFF","L")



    def test_F06_konfiguration(self):
        from PIL.JpegImagePlugin import get_sampling
        s=self.ed
        standard=sl.jpeg_messung(Auftrag.ersatz(s))
        self.assertEqual(standard,sl.jpeg_messung(Auftrag.ersatz(s,qualitaet=100)))
        self.assertNotEqual(standard,sl.jpeg_messung(Auftrag.ersatz(s,qualitaet=80)))
        with Image.open(io.BytesIO(standard)) as im:
            self.assertEqual(get_sampling(im),0)
        self.intakt()

    def test_F06_schrift(self):
        import schriftprobe
        werte=list(schriftprobe.messen())
        self.assertEqual(len(werte),9)
        for _,q,_,_,psnr,maxdiff,_ in werte:
            if q==100:
                self.assertGreaterEqual(psnr,55)
                self.assertLessEqual(maxdiff,5)

    def test_T003_keine_pflichtaktion(self):
        self.assertEqual(sl.vorbereiten([self.s],ersetzen=True),())
        with self.assertRaises(Fehler):
            sl.vorbereiten([self.ed])
        self.intakt()

    def test_F08_kein_dpi(self):
        k=self.d/"ERGEBNIS.PNG"
        self.assertEqual(einzelprobe(Auftrag(self.ed,k)).status,Status.ERFOLG)
        with Image.open(k) as im:
            self.assertNotIn("dpi",im.info)

    def test_S04_aktiv(self):
        def probe(x):
            if x=="geprueft":
                self.assertNotEqual(dz.pruefe_reste(self.d),"frei")
        self.lauf(probe)


class Schutz(Basis):
    def test_T005_gesperrte_konkurrenz(self):
        code="import sys;open('Quelle.png','r+b').close()"
        def probe(x):
            if x=="vorher":
                r=subprocess.run([sys.executable,"-I","-B","-c",code],cwd=self.d,
                                 capture_output=True,timeout=10)
                self.assertIn(b"PermissionError",r.stderr)
        self.lauf(probe)

    def test_S06_prozess(self):
        code="with open('Quelle.png','xb') as f: f.write(b'andere')"
        def probe(x):
            if x=="luecke":
                subprocess.run([sys.executable,"-I","-B","-c",code],cwd=self.d,check=True,timeout=10)
        with self.assertRaises(Pruefhalt):
            self.lauf(probe)
        self.assertEqual(self.p.read_bytes(),b"andere")
        self.assertEqual(next(self.d.glob("*.halt")).read_bytes(),self.alt)

    def test_T005_zeit_allein(self):
        t=self.s.quelle.zeit_ns+10000000
        os.utime(self.p,ns=(t,t))
        self.assertEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.FEHLER)
        self.intakt()

    def test_T005_gleiche_bytes_neue_id(self):
        self.p.rename(self.d/"erster.png")
        self.p.write_bytes(self.alt)
        t=self.s.quelle.zeit_ns
        os.utime(self.p,ns=(t,t))
        self.assertEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.FEHLER)

    def test_T003_keine_stille_wahl(self):
        with self.assertRaises(TypeError):
            Auftrag(self.ed)

    def test_T003_fehlende_quelle(self):
        zweite=self.d/"zweite.png"
        zweite.write_bytes(self.alt)
        s=b.drehen(sl.laden(zweite),90)
        zweite.rename(self.d/"verschoben.png")
        r=stapelprobe(sl.vorbereiten([s,self.ed],ersetzen=True))
        self.assertEqual([x.status for x in r],[Status.FEHLER,Status.ERFOLG])

    def test_T010_verschwunden(self):
        self.p.rename(self.d/"anderer.png")
        r=einzelprobe(Auftrag.ersatz(self.ed))
        self.assertNotEqual(r.status,Status.ERFOLG)
        self.assertFalse(self.p.exists())

    def test_T003_empfaengerfehler(self):
        def fail(_):
            raise OSError("Statusanzeige")
        a=Auftrag.ersatz(self.ed)
        r=stapelprobe([a,a],melden=fail)
        self.assertEqual([x.status for x in r],[Status.ERFOLG,Status.OFFEN])

    def test_T003_abbruch_vorab(self):
        r=stapelprobe([Auftrag.ersatz(self.ed)],abbruch=lambda:True)
        self.assertEqual(r[0].status,Status.OFFEN)
        self.intakt()

    def test_S08_lesefehler(self):
        def probe(x):
            if x=="sichtbar":
                raise OSError("Lesefehler")
        with self.assertRaises(Pruefhalt):
            self.lauf(probe)
        self.assertIn("Ausgabe vorhanden",dz.pruefe_reste(self.d))

    def test_S09_kopie_abbruch(self):
        k=self.d/"Kopie.png"
        def probe(x):
            if x=="vorher":
                raise OSError("Stopp")
        with self.assertRaises(OSError):
            dz.speichern(self.ed.quelle,k,lambda x:bf.kodieren(x,self.ed.plan),
                         bf.kontrolliere,probe)
        self.intakt()

    def test_S03_aktive_arbeitsnamen(self):
        fremd=self.d/".pag-fremd.neu"
        fremd.write_bytes(b"fremd")
        self.assertEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.HALT)
        self.assertEqual(fremd.read_bytes(),b"fremd")

    def test_B02_png_text(self):
        ex = Image.Exif()
        ex[274] = 3
        raw = ex.tobytes()
        for key, value in [
            ("XML:com.adobe.xmp", 'tiff:Orientation="3"'),
            ("XML:com.adobe.xmp", '<tiff:Orientation>3</tiff:Orientation>'),
            ("Raw profile type exif", f"\nexif\n{len(raw)}\n{raw.hex()}"),
        ]:
            with self.subTest(key=key, value=value):
                meta = PngImagePlugin.PngInfo()
                meta.add_text(key, value)
                bild().save(self.p, pnginfo=meta)
                self.alt = self.p.read_bytes()
                stand = b.drehen(sl.laden(self.p), 90)
                ref = bild().transpose(Image.Transpose.ROTATE_270)
                self.assertEqual(sl.vorschau(stand)[1].tobytes(), ref.tobytes())
                with self.assertRaisesRegex(Fehler, "Orientierung"):
                    bf.lesen(self.alt, True)
                for a in (Auftrag(stand, self.d/"Kopie.png"), Auftrag.ersatz(stand)):
                    r = einzelprobe(a)
                    self.assertEqual(r.status, Status.FEHLER, r)
                    self.assertIn("Orientierung", r.meldung)
                    self.intakt()

    def test_B02_png_unklar(self):
        meta = PngImagePlugin.PngInfo()
        meta.add_text("XML:com.adobe.xmp", 'tiff:Orientation="?"')
        bild().save(self.p, pnginfo=meta)
        with self.assertRaisesRegex(Fehler, "Orientierung"):
            bf.lesen(self.p.read_bytes(), True)

    def test_F03_orientiertes_tiff(self):
        self.sperre("RGB","TIFF",tiffinfo={274:6})

    def test_T015_box(self):
        for box in [(-1,0,1,1),(0,1,3,1),(1,0,0,3),(0,0,44,2),(0.5,0,3,3)]:
            with self.assertRaises(Fehler):
                b.zuschnitt(self.s,box)
        self.intakt()

    def test_T005_hash(self):
        data=bytearray(self.alt)
        data[-1]^=1
        self.p.write_bytes(data)
        t=self.s.quelle.zeit_ns
        os.utime(self.p,ns=(t,t))
        self.assertEqual(dz.lesen(self.p)[0].zeit_ns,t)
        self.assertEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.FEHLER)
        with self.assertRaises(Fehler):
            sl.vorschau(self.ed)
        self.assertEqual(self.p.read_bytes(),data)

    def test_T005_revision(self):
        s=b.reset(self.ed)
        r=einzelprobe(Auftrag.ersatz(self.ed),lambda p:s)
        self.assertEqual(r.status,Status.FEHLER)
        with self.assertRaises(Fehler):
            sl.uebernehmen(s,r)
        self.intakt()

    def test_T010_lesen(self):
        self.p.write_bytes(b"Fehler")
        with self.assertRaises(Fehler):
            sl.laden(self.p)

    def test_T003_kollision(self):
        with self.assertRaises(Fehler):
            sl.vorbereiten([self.ed],kopien={self.p:self.p})
        r=einzelprobe(Auftrag(self.ed,self.p))
        self.assertEqual(r.status,Status.FEHLER)
        self.intakt()

    def test_S01_io(self):
        for phase in ["schreiben","geprueft","vorher","luecke"]:
            def fail(x):
                if x==phase:
                    raise OSError("I/O simuliert")
            with self.assertRaises(OSError):
                self.lauf(fail)
            self.intakt()

    def test_S02_platz(self):
        with patch.object(dz.os,"fsync",side_effect=[None,OSError(28,"voll")]):
            r=stapelprobe([Auftrag.ersatz(self.ed),Auftrag.ersatz(self.ed)])
        self.assertEqual([x.status for x in r],[Status.HALT,Status.OFFEN])
        self.intakt()

    def test_S03_manipuliert(self):
        m=self.d/".pag-falsch.hinweis"
        m.write_text('{"name":"../fremd"}')
        self.assertIn("Prüfhalt",dz.pruefe_reste(self.d))
        self.assertEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.HALT)
        self.assertTrue(m.exists())

    def test_S06_fremd(self):
        def race(x):
            if x=="luecke":
                self.p.write_bytes(b"fremd")
        with self.assertRaises(Pruefhalt):
            self.lauf(race)
        self.assertEqual(self.p.read_bytes(),b"fremd")
        self.assertIn("Prüfhalt",dz.pruefe_reste(self.d))
        self.assertEqual(next(self.d.glob("*.halt")).read_bytes(),self.alt)

    def test_S08_bereinigung(self):
        with patch.object(dz,"_entfernen",side_effect=PermissionError("Test")):
            r=einzelprobe(Auftrag.ersatz(self.ed))
        self.assertEqual(r.status,Status.HALT)
        self.assertIn("Ausgabe vorhanden",dz.pruefe_reste(self.d))
        self.assertEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.HALT)

    def test_S10_elternbindung(self):
        def probe(x):
            if x=="gebunden":
                with self.assertRaises(PermissionError):
                    self.d.rename(self.d.with_name(self.d.name+"-verschoben"))
        self.lauf(probe)

    def test_S10_mapping(self):
        with self.p.open("r+b") as f:
            mapping=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_WRITE)
        with mapping:
            r=einzelprobe(Auftrag.ersatz(self.ed))
            self.assertNotEqual(r.status,Status.ERFOLG,r)
        self.intakt()

    def test_S10_ads(self):
        ads=Path(str(self.p)+":probe")
        ads.write_bytes(b"Test")
        self.assertNotEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.ERFOLG)
        self.assertEqual(ads.read_bytes(),b"Test")
        self.intakt()

    def test_S10_schreibschutz(self):
        self.p.chmod(0o444)
        try:
            self.assertNotEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.ERFOLG)
        finally:
            self.p.chmod(0o666)
        self.intakt()

    def test_S10_rechte(self):
        with patch.object(dz,"_rechte",side_effect=[b"a",b"b"]):
            self.assertEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.FEHLER)
        self.intakt()

    def test_S10_link(self):
        os.link(self.p,self.d/"alias.png")
        self.assertEqual(einzelprobe(Auftrag.ersatz(self.ed)).status,Status.FEHLER)

    def test_S10_umleitung(self):
        link=self.d/"umleitung"
        ziel=self.d/"ordner"
        ziel.mkdir()
        (ziel/"x.png").write_bytes(self.alt)
        subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(link),str(ziel)],
                       check=True,capture_output=True)
        try:
            with self.assertRaises(Fehler):
                dz.lesen(link/"x.png")
        finally:
            link.rmdir()
        self.assertEqual((ziel/"x.png").read_bytes(),self.alt)

    def test_S13_relativ(self):
        with self.assertRaises(Fehler):
            dz.lesen("bild.png")

    def test_F07_falsche_endung(self):
        p=self.d/"falsch.bmp"
        p.write_bytes(self.alt)
        r=einzelprobe(Auftrag.ersatz(b.drehen(sl.laden(p),90)))
        self.assertEqual(r.status,Status.FEHLER)
        self.assertEqual(p.read_bytes(),self.alt)

    def test_F07_ausgabe(self):
        def falsch(daten,soll):
            bf.kontrolliere(self.alt,soll)
        with self.assertRaises(Fehler):
            self.lauf(check=falsch)
        self.intakt()

    def sperre(self,mode,fmt,**opts):
        p=self.d/("test."+fmt.lower())
        bild().convert(mode).save(p,fmt,**opts)
        alt=p.read_bytes()
        r=einzelprobe(Auftrag.ersatz(b.drehen(sl.laden(p),90)))
        self.assertEqual(r.status,Status.FEHLER,r)
        self.assertEqual(p.read_bytes(),alt)

    def test_F01_palette(self): self.sperre("P","PNG")
    def test_F02_bmp8(self): self.sperre("L","BMP")
    def test_F03_mehrseiten(self): self.sperre("RGB","TIFF",save_all=True,append_images=[bild()])
    def test_F03_tiff16(self): self.sperre("I;16","TIFF")
    def test_F04_animation(self): self.sperre("RGB","GIF",save_all=True,append_images=[Image.new("RGB",(43,29))])
    def test_F06_jpeg(self): self.sperre("RGB","JPEG")

    def test_F01_rgb16(self):
        def chunk(tag,body):
            return struct.pack(">I",len(body))+tag+body+struct.pack(">I",zlib.crc32(tag+body))
        header=struct.pack(">IIBBBBB",2,1,16,2,0,0,0)
        row=b"\0"+struct.pack(">6H",256,512,768,257,513,769)
        blob=(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+
              chunk(b"IDAT",zlib.compress(row))+chunk(b"IEND",b""))
        self.assertEqual(bf.lesen(blob)[0].mode,"RGB")
        with self.assertRaises(Fehler):
            bf.lesen(blob,True)


    def test_F03_unsicheres_tag(self):
        self.sperre("RGB","TIFF",tiffinfo={305:"Test"})

    def test_F01_ungepruefter_block(self):
        info=PngImagePlugin.PngInfo()
        info.add_itxt("Beleg","Berlin")
        self.sperre("RGB","PNG",pnginfo=info)

    def test_T004_metadatenfehler(self):
        def pruefen(data,soll):
            im,fmt,meta=soll
            bf.kontrolliere(data,(im,fmt,{**meta,"dpi":(300,300)}))
        with self.assertRaises(Fehler):
            self.lauf(check=pruefen)
        self.intakt()

    def test_S09_kopierkonflikt(self):
        k=self.d/"Ziel.png"
        def race(phase):
            if phase=="vorher":
                k.write_bytes(b"fremd")
        with self.assertRaises(Fehler):
            dz.speichern(self.ed.quelle,k,lambda x:bf.kodieren(x,self.ed.plan),
                         bf.kontrolliere,race)
        self.assertEqual(k.read_bytes(),b"fremd")
        self.assertEqual(self.p.read_bytes(),self.alt)
        self.assertEqual(len(list(self.d.iterdir())),2)

    def test_S10_hinweis_mit_pruefsumme(self):
        m=self.d/".pag-xyz.hinweis"
        raw=json.dumps(["../ausserhalb.png",m.name,self.d.stat().st_ino,[],[]]).encode()
        m.write_bytes(raw+b"\n"+dz.sha256(raw).hexdigest().encode())
        self.assertIn("Prüfhalt",dz.pruefe_reste(self.d))
        self.assertTrue(m.exists())

    def test_S11_gleiche_namen(self):
        d2=self.d/"zweiter"
        d2.mkdir()
        (d2/self.p.name).write_bytes(self.alt)
        self.assertNotEqual(self.s.quelle,sl.laden(d2/self.p.name).quelle)

    def test_S12_rueckkehr(self):
        def fail(phase):
            if phase=="luecke":
                self.p.write_bytes(b"neuer Stand")
                raise OSError("Abbruch")
        with self.assertRaises(Pruefhalt):
            self.lauf(fail)
        self.assertEqual(self.p.read_bytes(),b"neuer Stand")
        self.assertEqual(next(self.d.glob("*.halt")).read_bytes(),self.alt)

    def test_S13_unc(self):
        with self.assertRaises(Fehler):
            dz._pfad(Path(r"\\server\bilder\bild.png"))

    def test_T005_aktualisierung(self):
        aktuelle=iter([self.ed,b.reset(self.ed)])
        r=einzelprobe(Auftrag.ersatz(self.ed),lambda p:next(aktuelle))
        self.assertEqual(r.status,Status.FEHLER)
        self.intakt()


class Abbruch(Basis):
    def kind(self,phase):
        # Das Kind darf ausschließlich den eben erzeugten Testbestand bearbeiten.
        result=subprocess.run([sys.executable,"-I","-B",__file__,"--kind",self.d.name,phase],
                              capture_output=True,timeout=15)
        self.assertEqual(result.returncode,73,result.stderr)
        text=dz.pruefe_reste(self.d)
        self.assertEqual(text,dz.pruefe_reste(self.d))
        return text

    def test_S05_vorher(self):
        self.assertIn("Original vorhanden",self.kind("vorher"))
        self.assertEqual(self.p.read_bytes(),self.alt)

    def test_S05_luecke(self):
        self.assertIn("Ziel fehlt",self.kind("luecke"))
        self.assertFalse(self.p.exists())
        self.assertEqual(next(self.d.glob("*.halt")).read_bytes(),self.alt)

    def test_S07_sichtbar(self):
        self.assertIn("Ausgabe vorhanden",self.kind("sichtbar"))
        self.assertNotEqual(self.p.read_bytes(),self.alt)

    def test_S08_abschluss(self):
        self.assertIn("Ausgabe vorhanden",self.kind("abschluss"))
        self.assertFalse(list(self.d.glob("*.halt")))

    def test_S01_unbekannt(self):
        self.assertIn("Unzugeordnete",self.kind("geprueft"))
        self.assertEqual(self.p.read_bytes(),self.alt)


def kind(name,phase):
    base=Path(__file__).resolve().parent
    d=(base/name).resolve(strict=True)
    if d.parent!=base or d.name!=name or not name.startswith("tmp"):
        raise ValueError("Kein Testverzeichnis")
    p=d/"Quelle.png"
    buf=io.BytesIO()
    bild().save(buf,"PNG")
    if p.read_bytes()!=buf.getvalue():
        raise ValueError("Falsche Testquelle")
    s=b.drehen(sl.laden(p),90)
    def aus(x):
        if x==phase:
            os._exit(73)
    dz.speichern(s.quelle,None,lambda data:bf.kodieren(data,s.plan),bf.kontrolliere,aus)


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--kind":
        kind(*sys.argv[2:])
    else:
        unittest.main(verbosity=2)
