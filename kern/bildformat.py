"""Kleine überprüfbare Schreibprofile. Unbekannte Eigenschaften sperren."""
from io import BytesIO
from struct import unpack_from
from zlib import crc32
import re
import warnings

from PIL import Image, ImageOps, PngImagePlugin

from .bearbeitung import transformiere
from .modell import Fehler


def _fordere(ok, grund):
    if not ok:
        raise Fehler(grund)


def _png(data):
    pos = 8
    namen, text = [], {}
    while pos < len(data):
        n, typ = unpack_from(">I4s", data, pos)
        ende = pos + 8 + n
        _fordere(ende+4 <= len(data) and crc32(data[pos+4:ende]) ==
                 unpack_from(">I", data, ende)[0], "PNG-Prüfsumme oder Länge falsch.")
        wert = data[pos+8:ende]
        _fordere(typ in (b"IHDR", b"IDAT", b"IEND", b"pHYs", b"iCCP", b"tEXt"),
                 "Ungeprüfter PNG-Block.")
        _fordere(typ in (b"IDAT", b"tEXt") or typ not in namen, "Doppelter PNG-Block.")
        if typ == b"IHDR":
            _fordere(n == 13 and wert[8] == 8 and wert[9] in (0, 2, 6)
                     and wert[10:] == bytes(3), "Nur nicht verschachteltes 8-Bit-PNG.")
        if typ == b"pHYs":
            _fordere(n == 9 and wert[-1] == 1, "Unbekannte PNG-Auflösung.")
        if typ == b"tEXt":
            key, sep, val = wert.partition(b"\0")
            key = key.decode("latin1")
            _fordere(sep and key and key not in text, "Mehrdeutige PNG-Textfelder.")
            # Pillow wertet diese Textfelder als Metadaten aus, auch nach IDAT.
            _fordere(key.casefold() not in {"xml:com.adobe.xmp", "xmp", "exif",
                                            "raw profile type exif", "raw profile type xmp"},
                     "PNG-Orientierung aus Text nicht eindeutig prüfbar.")
            text[key] = val.decode("latin1")
        if typ == b"IEND":
            _fordere(n == 0 and ende+4 == len(data), "PNG-Daten nach Bildende.")
        namen.append(typ)
        pos = ende+4
    _fordere(namen and namen[0] == b"IHDR" and namen[-1] == b"IEND"
             and b"IDAT" in namen, "Unvollständiges PNG.")
    return text, b"iCCP" in namen


def _bmp(data):
    size, reserved, offset, dib, w, h, planes, bits, compression, length, x, y, colors, important = (
        unpack_from("<IIIIiiHHIIiiII", data, 2))
    _fordere(size == len(data) and not reserved and offset == 54 and dib == 40
             and w > 0 and h > 0 and planes == 1 and bits == 24 and not compression
             and not colors and not important and size == 54+((3*w+3)//4)*4*h
             and length in (0, size-54) and min(x,y) > 0,
             "Nur unkomprimiertes 24-Bit-BMP mit eindeutiger Auflösung.")


def _tiff(data, im):
    tags = im.tag_v2
    erlaubt = {256,257,258,259,262,273,274,277,278,279,282,283,284,296,270,315,34675}
    _fordere(data[:4] == b"II*\0", "Nur Little-Endian-TIFF.")
    start = unpack_from("<I", data, 4)[0]
    anzahl = unpack_from("<H", data, start)[0]
    ende = start + 2 + 12*anzahl
    _fordere(anzahl == len(tags) and unpack_from("<I", data, ende)[0] == 0
             and set(tags) <= erlaubt, "Ungeprüfte TIFF-Tags oder weitere Seiten.")
    for i in range(anzahl):
        tag, typ, count = unpack_from("<HHI", data, start+2+12*i)
        _fordere(tag in tags and count > 0 and typ in (2,3,4,5,7), "Ungeprüfter TIFF-Eintrag.")
        if tag in (270,315):
            offset = start+2+12*i+8
            if count > 4:
                offset = unpack_from("<I",data,offset)[0]
            text = data[offset:offset+count]
            _fordere(typ==2 and text==tags[tag].encode("ascii")+bytes(1),
                     "TIFF-Text nicht eindeutig übertragbar.")
    n = 3 if im.mode == "RGB" else 1
    _fordere(tags.get(258) == (8,)*n and tags.get(277,1) == n
             and tags.get(259) == 1 and tags.get(262) == (2 if n == 3 else 1)
             and tags.get(284,1) == 1 and tags.get(274,1) == 1
             and tags.get(279) == (im.width*im.height*n,)
             and len(tags.get(273,())) == 1 and tags[273][0]+tags[279][0] == len(data),
             "Nur ein aufrechter unkomprimierter TIFF-Streifen mit 8 Bit je Kanal.")
    _fordere(not set(tags).intersection({282,283,296}) or
             ({282,283,296} <= set(tags) and tags[296] == 2),
             "Uneindeutige TIFF-Auflösung.")
    return {i:tags[i] for i in (270,315) if i in tags}


def _lesen(data, schreiben):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with Image.open(BytesIO(data)) as im:
            fmt = im.format
            _fordere(fmt in {"BMP","PNG","TIFF","JPEG","GIF"}, "Unbekanntes Format.")
            _fordere(im.width*im.height <= 50_000_000, "Pixelbudget überschritten.")
            orient = im.getexif().get(274, 1)
            _fordere(orient in range(1,9), "Ungültige EXIF-Orientierung.")
            if not schreiben:
                return ImageOps.exif_transpose(im), fmt, {}
            _fordere(type(orient) is int and orient == 1,
                     "Schreiben nur mit Orientierung 1.")
            _fordere(getattr(im, "n_frames", 1) == 1, "Mehrbilddatei ist schreibgeschützt.")
            _fordere(im.mode in {"PNG":("L","RGB","RGBA"),"BMP":("RGB",),
                                 "TIFF":("L","RGB")}.get(fmt, ()),
                     f"{fmt}/{im.mode} nur zur Ansicht zugelassen.")
            text, tags, icc = {}, {}, False
            if fmt == "PNG":
                text, icc = _png(data)
            elif fmt == "BMP":
                _bmp(data)
            else:
                tags = _tiff(data, im)
                icc = 34675 in im.tag_v2
            im.load()
            meta = {"text":text, "tags":tags}
            if icc:
                profile = im.info.get("icc_profile")
                _fordere(profile and len(profile) >= 128 and profile[36:40] == b"acsp"
                         and profile[16:20] == b"RGB " and im.mode in ("RGB","RGBA")
                         and int.from_bytes(profile[:4],"big") == len(profile), "ICC nicht prüfbar.")
                meta["icc_profile"] = profile
            if "dpi" in im.info and (fmt!="TIFF" or 282 in im.tag_v2):
                dpi = tuple(im.info["dpi"])
                _fordere(len(dpi)==2 and all(0 < x <= 100000 for x in dpi), "DPI ungültig.")
                meta["dpi"] = dpi
            return ImageOps.exif_transpose(im), fmt, meta


def lesen(data, schreiben=False):
    try:
        return _lesen(data, schreiben)
    except Fehler:
        raise
    except Exception as exc:
        raise Fehler(f"Bildstruktur nicht sicher lesbar: {exc}") from exc


def anwenden(im, plan):
    _, box = transformiere(plan, im.size)
    if plan.winkel:
        im = im.transpose(getattr(Image.Transpose, f"ROTATE_{plan.winkel}"))
    return im.crop(box)


def formatname(data):
    for signatur, name in ((b"\x89PNG\r\n\x1a\n","PNG"),(b"BM","BMP"),
                           (b"II*\x00","TIFF"),(b"MM\x00*","TIFF"),
                           (b"\xff\xd8","JPEG"),(b"GIF8","GIF")):
        if data.startswith(signatur):
            return name
    raise Fehler("Ungeprüfte Dateisignatur.")


def kodieren(data, plan, groesse=None):
    im, fmt, meta = lesen(data, True)
    _fordere(fmt==formatname(data), "Signatur und Decoder widersprechen sich.")
    _fordere(groesse is None or im.size==groesse, "Bezugsfläche geändert.")
    soll = anwenden(im, plan)
    if plan.winkel in (90,270) and "dpi" in meta:
        meta["dpi"] = meta["dpi"][::-1]
    opts = {k:v for k,v in meta.items() if k not in ("tags","text")}
    if meta["text"]:
        opts["pnginfo"] = PngImagePlugin.PngInfo()
        for k,v in meta["text"].items():
            opts["pnginfo"].add_text(k,v)
    if meta["tags"]:
        opts["tiffinfo"] = meta["tags"]
    soll.info.clear()
    out = BytesIO()
    soll.save(out, format=fmt, **opts)
    return out.getvalue(), (soll, fmt, meta)


def kontrolliere(data, referenz):
    soll, format_soll, erwartet = referenz
    ist, fmt, meta = lesen(data, True)
    _fordere(fmt == format_soll and ist.mode == soll.mode and ist.size == soll.size
             and ist.tobytes() == soll.tobytes(), "Ausgabe weicht vom Pixelplan ab.")
    _fordere(meta == erwartet, "Metadatenabweichung bei der Ausgabe.")


def _jpeg_header(data):
    """Baseline mit einem Scan oder progressives JPEG ohne fremde APP-Blöcke."""
    pos, gesehen = 2, []
    scans = 0
    while pos < len(data):
        _fordere(data[pos] == 255, "Ungültige JPEG-Markerfolge.")
        marker = data[pos+1]
        n = unpack_from(">H", data, pos+2)[0]
        _fordere(n>=2 and pos+2+n<=len(data), "JPEG-Segment abgeschnitten.")
        block = data[pos+4:pos+2+n]
        pos += 2+n
        if scans:
            _fordere(0xC2 in gesehen and marker in (0xC4,0xDA),
                     "Unerwartetes Segment zwischen JPEG-Scans.")
        _fordere(marker in (0xE0,0xE1,0xE2,0xDB,0xC0,0xC2,0xC4,0xDA),
                 "JPEG-Sonderprofil oder unbekannte Metadaten.")
        if marker not in (0xDB,0xC4,0xDA):
            _fordere(marker not in gesehen, "Mehrdeutige JPEG-Segmente.")
        gesehen.append(marker)
        if marker==0xE0:
            _fordere(block.startswith(b"JFIF\0") and len(block)==14 and
                     block[-2:]==b"\0\0" and block[7] in (0,1),
                     "Nicht unterstütztes JFIF-Profil.")
            if block[7]==0:
                _fordere(block[8:12]==b"\0\1\0\1","Abweichendes Pixelseitenverhältnis.")
        elif marker==0xE1:
            _fordere(block.startswith(b"Exif\0\0"), "Ungeprüftes APP1-Segment.")
        elif marker==0xE2:
            _fordere(block.startswith(b"ICC_PROFILE\0\1\1"), "Ungeprüftes ICC-Segment.")
        elif marker in (0xC0,0xC2):
            _fordere(not (0xC0 in gesehen and 0xC2 in gesehen), "Mehrere JPEG-Rahmen.")
            _fordere(block[0]==8 and block[5]==3, "Nur JPEG RGB mit 8 Bit je Kanal.")
        elif marker==0xDA:
            scans += 1
            _fordere(0xE0 in gesehen and (0xC0 in gesehen or 0xC2 in gesehen)
                     and scans<=64, "Unzulässige JPEG-Scanfolge.")
            # FF 00 ist ein maskiertes Datenbyte. Jeder echte Marker wird geprüft.
            ende = re.compile(rb"\xff[^\x00]").search(data, pos)
            _fordere(ende and ende.start()>pos, "Leerer oder unvollständiger JPEG-Scan.")
            pos = ende.start()
            if ende.group()==b"\xff\xd9":
                _fordere(pos+2==len(data), "Weitere Daten nach JPEG-Bildende.")
                return gesehen
    raise Fehler("JPEG-Scan fehlt.")


def _jpeg_lesen(data):
    from PIL.JpegImagePlugin import get_sampling
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        segmente = _jpeg_header(data)
        with Image.open(BytesIO(data)) as im:
            _fordere(im.format=="JPEG" and im.mode=="RGB" and im.width*im.height<=50_000_000,
                     "Ungeprüftes JPEG-Profil.")
            im.load()
            info = {}
            if 0xE2 in segmente:
                icc = im.info.get("icc_profile")
                _fordere(icc and len(icc)>=128 and int.from_bytes(icc[:4],"big")==len(icc)
                         and icc[36:40]==b"acsp" and icc[16:20]==b"RGB ", "ICC ungültig.")
                info["icc_profile"] = icc
            ex = im.getexif()
            _fordere(set(ex)<={270,271,272,274,305,306,315,33432}, "Ungeprüfte EXIF-Felder.")
            orient = ex.get(274,1)
            _fordere(orient in range(1,9), "Unbekannte Orientierung.")
            if 0xE1 in segmente:
                # Reject thumbnails, extra IFDs, discarded bytes and non-roundtrippable EXIF.
                _fordere(ex.tobytes()==im.info.get("exif"), "EXIF nicht eindeutig reproduzierbar.")
                info["exif"] = ex.tobytes()
            if im.info.get("jfif_unit")==1:
                dpi = im.info["jfif_density"]
                _fordere(min(dpi)>0, "Ungültige JPEG-Auflösung.")
                info["dpi"] = dpi
            return ImageOps.exif_transpose(im), info, orient, get_sampling(im)


def jpeg_kodieren(data, plan, groesse, qualitaet):
    """Geprüftes Baseline-Profil. Freigabe über Sitzung, nie über die Dateiendung."""
    _fordere(type(qualitaet) is int and 1<=qualitaet<=100,"Ungültige JPEG-Qualität.")
    try:
        im, info, orient, _ = _jpeg_lesen(data)
        _fordere(im.size==groesse,"JPEG-Bezugsfläche geändert.")
        soll = anwenden(im,plan)
        if "dpi" in info and ((orient>=5) != (plan.winkel in (90,270))):
            info["dpi"] = info["dpi"][::-1]
        if "exif" in info:
            tags = Image.Exif()
            tags.load(info["exif"])
            if 274 in tags:
                tags[274]=1
            info["exif"]=tags.tobytes()
        soll.info.clear()
        buf=BytesIO()
        soll.save(buf,"JPEG",quality=qualitaet,subsampling=0,**info)
        raw=buf.getvalue()
        from hashlib import sha256
        return raw,(soll,"JPEG",info,sha256(raw).digest())
    except Fehler:
        raise
    except Exception as exc:
        raise Fehler(f"JPEG-Ausgabe gesperrt: {exc}") from exc


def jpeg_kontrolle(data, referenz):
    from hashlib import sha256
    soll, _, erwartet, digest = referenz
    _fordere(sha256(data).digest()==digest, "JPEG-Strom stimmt nicht mit Auftrag überein.")
    ist, info, orient, sampling = _jpeg_lesen(data)
    _fordere(orient==1 and sampling==0 and info==erwartet and ist.size==soll.size
             and ist.mode==soll.mode, "JPEG-Ausgabe oder Metadaten abweichend.")
    # Die vollständige Rücklesung muss dem erzeugten Strom bytegenau entsprechen
    # (dateizugriff.speichern). Verlustmessungen gehören zum Schriftkorpus.


def jpeg_probe(im, qualitaet=100):
    """Nur Messdaten im Speicher. Keine Dateiveröffentlichung in dieser Funktion."""
    _fordere(type(qualitaet) is int and 1 <= qualitaet <= 100, "JPEG-Qualität 1 bis 100.")
    out = BytesIO()
    im.convert("RGB").save(out, "JPEG", quality=qualitaet, subsampling=0)
    return out.getvalue()
