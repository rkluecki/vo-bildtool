"""Lokales Windows/NTFS, vertrauenswürdiges Testverzeichnis. Kein Pfad-Ersatz."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import json
import msvcrt
import os
from pathlib import Path
import stat
from uuid import uuid4

from .modell import Fassung, Fehler, Pruefhalt

K = c.WinDLL("kernel32", use_last_error=True)
A = c.WinDLL("advapi32", use_last_error=True)
K.CreateFileW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
K.CreateFileW.restype = w.HANDLE
K.CloseHandle.argtypes = [w.HANDLE]
K.SetFileInformationByHandle.argtypes = [w.HANDLE,c.c_int,c.c_void_p,w.DWORD]
K.FindFirstStreamW.restype = w.HANDLE
K.FindNextStreamW.argtypes = [w.HANDLE,c.c_void_p]
K.FindClose.argtypes = [w.HANDLE]
A.GetKernelObjectSecurity.argtypes = [w.HANDLE,w.DWORD,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)]
INVALID = c.c_void_p(-1).value
REPARSE = stat.FILE_ATTRIBUTE_REPARSE_POINT
GRENZE = 256 * 1024**2


def _win(ok):
    if not ok:
        raise c.WinError(c.get_last_error())


def _pfad(p):
    p = Path(p)
    if (not p.is_absolute() or len(p.drive)!=2 or not p.name or
            any(x in (".","..") or x.endswith((" ",".")) or os.path.isreserved(x)
                for x in p.parts[1:])):
        raise Fehler("Nur eindeutige absolute lokale Dateipfade.")
    fs = c.create_unicode_buffer(64)
    if K.GetDriveTypeW(p.anchor)!=3:
        raise Fehler("Kein lokales Festlaufwerk.")
    _win(K.GetVolumeInformationW(p.anchor,None,0,None,None,None,fs,len(fs)))
    if fs.value!="NTFS":
        raise Fehler("Nur lokale NTFS-Laufwerke werden unterstützt.")
    return p


def _handle(p, zugriff, teilen, modus, flags, tx=None):
    # Innerhalb einer NTFS-Transaktion muss jeder Strom derselben Datei transaktional
    # geöffnet werden, sonst verweigert NTFS den Zugriff (WinError 32).
    if tx is not None:
        h = _transaktional()(str(p), zugriff, teilen, None, modus, flags|0x200000, None, tx, None, None)
    else:
        h = K.CreateFileW(str(p), zugriff, teilen, None, modus, flags|0x200000, None)
    _win(h != INVALID)
    return h


def _transaktional():
    oeffnen = K.CreateFileTransactedW
    oeffnen.argtypes = K.CreateFileW.argtypes + [w.HANDLE,c.c_void_p,c.c_void_p]
    oeffnen.restype = w.HANDLE
    return oeffnen


@contextmanager
def _ordner(p):
    with ExitStack() as stack:
        for parent in reversed(p.parents):
            if parent == Path(p.anchor):
                continue
            h = _handle(parent, 128, 3, 3, 0x02000000)
            stack.callback(K.CloseHandle, h)
            if parent.lstat().st_file_attributes & REPARSE:
                raise Fehler("Pfadumleitung im Elternverzeichnis.")
        yield


@contextmanager
def _datei(p, neu=False, loeschen=False):
    if not neu and p.lstat().st_file_attributes & REPARSE:
        raise Fehler("Umgeleitete Datei.")
    access = 0x80000000 | (0x10000 if neu or loeschen else 0) | (0x40000000 if neu else 0)
    h = _handle(p, access, 1, 1 if neu else 3, 128)
    try:
        fd = msvcrt.open_osfhandle(h,os.O_BINARY | (os.O_RDWR if neu else os.O_RDONLY))
    except BaseException:
        K.CloseHandle(h)
        raise
    with os.fdopen(fd,"r+b" if neu else "rb",buffering=0) as f:
        yield f


class _Stream(c.Structure):
    _fields_ = [("size",c.c_longlong),("name",c.c_wchar*296)]


def _pruefe_pfad(p, f, *, anzeige=False, tx=None):
    st = p.lstat()
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or
            st.st_file_attributes & ~(stat.FILE_ATTRIBUTE_NORMAL | stat.FILE_ATTRIBUTE_ARCHIVE)
            or not os.path.samestat(st,os.fstat(f.fileno()))):
        raise Fehler("Datei-ID, Attribute oder Verknüpfungen nicht zulässig.")
    zone = None
    stream = _Stream()
    handle = K.FindFirstStreamW(str(p),0,c.byref(stream),0)
    _win(handle != INVALID)
    try:
        if stream.name != "::$DATA":
            raise Fehler("Zusätzlicher Datenstrom.")
        while K.FindNextStreamW(handle,c.byref(stream)):
            if stream.name != ":Zone.Identifier:$DATA":
                raise Fehler("Zusätzlicher Datenstrom.")
            zone = _zone(p, stream.size, tx=tx)
        _win(c.get_last_error()==38)
        return zone  # ERROR_HANDLE_EOF
    finally:
        K.FindClose(handle)


def _zone(p, size=None, *, schreiben=None, tx=None):
    # Der Hauptstrom bleibt gebunden. DELETE-Freigabe auch beim Umbenennen.
    neu = schreiben is not None
    h = _handle(str(p)+":Zone.Identifier", 0x40000000 if neu else 0x80000000,
                5, 1 if neu else 3, 0, tx)
    try:
        fd = msvcrt.open_osfhandle(h, os.O_BINARY | (os.O_WRONLY if neu else os.O_RDONLY))
    except BaseException:
        K.CloseHandle(h)
        raise
    with os.fdopen(fd, "wb" if neu else "rb", buffering=0) as f:
        if neu:
            return _schreiben(f, schreiben)
        if not 0 <= size <= GRENZE:
            raise Fehler("Herkunftsmarkierung zu groß.")
        data = f.read(size+1)
        if len(data)!=size:
            raise Fehler("Herkunftsmarkierung geändert.")
        return data


def _rechte(f, maske=7):
    # Besitzer, primäre Gruppe und DACL. Keine stillschweigende Rechteänderung.
    h = msvcrt.get_osfhandle(f.fileno())
    size = w.DWORD()
    A.GetKernelObjectSecurity(h,maske,None,0,c.byref(size))
    _win(size.value > 0)
    buf = c.create_string_buffer(size.value)
    _win(A.GetKernelObjectSecurity(h,maske,buf,len(buf),c.byref(size)))
    return buf.raw


def _info(f, kind, data):
    _win(K.SetFileInformationByHandle(msvcrt.get_osfhandle(f.fileno()),kind,
                                       c.byref(data),c.sizeof(data)))


def _umbenennen(f, ziel):
    name = str(ziel)
    size = len(name.encode("utf-16le"))
    class Rename(c.Structure):
        _fields_ = [("replace",w.DWORD),("root",w.HANDLE),("size",w.DWORD),
                    ("name",c.c_wchar*(size//2+1))]
    _info(f,3,Rename(0,None,size,name))


def _entfernen(f, p):
    _pruefe_pfad(p,f)
    _info(f,4,w.BOOL(1))
    f.close()
    if os.path.lexists(p):
        raise Pruefhalt("Arbeitsname noch vorhanden.")


def _schreiben(f, daten):
    if f.write(daten) != len(daten):
        raise OSError("Unvollständige Ausgabe.")
    os.fsync(f.fileno())


def _daten(p, f, *, anzeige=False, tx=None):
    zone = _pruefe_pfad(p,f,anzeige=anzeige,tx=tx)
    vor = os.fstat(f.fileno())
    if vor.st_size > GRENZE:
        raise Fehler("Dateibudget überschritten.")
    f.seek(0)
    b = f.read(vor.st_size+1)
    st = os.fstat(f.fileno())
    if len(b)!=vor.st_size or st.st_mtime_ns!=vor.st_mtime_ns or st.st_size!=len(b):
        raise Fehler("Änderung beim Lesen.")
    return Fassung(p,st.st_dev,st.st_ino,len(b),st.st_mtime_ns,sha256(b).hexdigest(),
                   sha256(zone).hexdigest() if zone is not None else None), b


def lesen(p, *, anzeige=False):
    p = _pfad(p)
    with _ordner(p), _datei(p) as f:
        return _daten(p,f,anzeige=anzeige)


def _kennung(fassung):
    return [fassung.volume, fassung.datei, fassung.laenge, fassung.sha256] + ([fassung.zone_hash] if fassung.zone_hash else [])


def _reste(d):
    return [p for p in d.iterdir() if p.name.lower().startswith(".pag-")]


def pruefe_reste(ordner):
    """Diagnose ohne Schreibzugriff. Hinweise berechtigen niemals zum Löschen."""
    p = _pfad(Path(ordner)/"probe")
    with _ordner(p):
        reste = _reste(p.parent)
        if not reste:
            return "frei"
        marker = [x for x in reste if x.suffix==".hinweis"]
        if len(marker)!=1:
            return "Unzugeordnete Arbeitsreste. Manuell prüfen."
        m = marker[0]
        try:
            if m.lstat().st_size>4096:
                raise ValueError
            raw, checksum = lesen(m)[1].split(b"\n")
            if sha256(raw).hexdigest().encode()!=checksum:
                raise ValueError
            name, hint, parent, alt, neu = json.loads(raw)
            if (not isinstance(name,str) or Path(name).name!=name or hint!=m.name
                    or name.lower().startswith(".pag-") or parent!=m.parent.stat().st_ino):
                raise ValueError
            ziel = _pfad(m.parent/name)
            h, n = m.with_suffix(".halt"), m.with_suffix(".neu")
            def passt(p, erwartet):
                return os.path.lexists(p) and _kennung(lesen(p)[0])==erwartet
            if set(reste)-{h,n,m}:
                raise ValueError
            if passt(ziel,alt) and passt(n,neu) and not os.path.lexists(h):
                return "Original vorhanden. Ausgabe nicht übernommen."
            if not os.path.lexists(ziel) and passt(h,alt) and passt(n,neu):
                return "Ziel fehlt. Gehaltenes Original manuell prüfen."
            if passt(ziel,neu) and not os.path.lexists(n) and (
                    not os.path.lexists(h) or passt(h,alt)):
                return "Ausgabe vorhanden. Nicht erneut schreiben. Reste prüfen."
        except (OSError, Fehler, ValueError, TypeError, RecursionError):
            pass
        return "Prüfhalt. Hinweis oder Dateistand unklar."


def klaerung(ordner):
    """Momentaufnahme für den Bediener. Keine Aktion allein aus einem Hinweis ableiten."""
    p = _pfad(Path(ordner)/"probe")
    with _ordner(p):
        befund = pruefe_reste(p.parent)
        namen = tuple(sorted(x.name for x in _reste(p.parent)))
    if befund=="frei" and not namen:
        schritt="Bild neu laden, Änderungen prüfen und neuen Auftrag bestätigen."
    elif befund.startswith("Ziel fehlt"):
        schritt=("Alle Bearbeitungen anhalten. Haltenamen und Quelle unabhängig prüfen. "
                 "Nur bei zweifelsfreier Zuordnung manuell an einen freien Namen zurückführen.")
    elif befund.startswith("Ausgabe vorhanden"):
        schritt="Zielbild zuerst prüfen. Nicht erneut speichern. Reste einzeln zuordnen."
    elif befund.startswith("Original vorhanden"):
        schritt="Original prüfen. Ausgabefragment nicht ungeprüft verwenden."
    else:
        schritt="Aktive Vorgänge ausschließen. Nichts löschen oder umbenennen. Klärung anfordern."
    return {"ordner":p.parent,"befund":befund,"namen":namen,"schritt":schritt,
            "frei":befund=="frei" and not namen}


def _ersatz_mit_alter_sid(quelle, original, rechte, ausgabe, pruefen, soll, punkt):
    """Identische DACL, abweichender Besitzer und Gruppe. Nur mit NTFS-Rollback."""
    ktm = c.WinDLL("KtmW32", use_last_error=True)
    ktm.CreateTransaction.restype = w.HANDLE
    ktm.CommitTransaction.argtypes = [w.HANDLE]
    oeffnen = _transaktional()
    p = quelle.pfad
    tx = ktm.CreateTransaction(None,None,0,0,0,0,None)
    _win(tx != INVALID)
    try:
        original.close()
        h = oeffnen(str(p),0xC0000000,1,None,3,0x200080,None,tx,None,None)
        _win(h != INVALID)
        try:
            fd = msvcrt.open_osfhandle(h,os.O_BINARY | os.O_RDWR)
        except BaseException:
            K.CloseHandle(h)
            raise
        with os.fdopen(fd,"r+b",buffering=0) as f:
            if _daten(p,f,tx=tx)[0]!=quelle or _rechte(f)!=rechte:
                raise Fehler("Quelle oder Berechtigungen geändert.")
            punkt("schreiben")
            f.seek(0)
            _schreiben(f,ausgabe)
            f.truncate(len(ausgabe))
            os.fsync(f.fileno())
            kandidat, test = _daten(p,f,tx=tx)
            if kandidat.zone_hash!=quelle.zone_hash or test!=ausgabe or _rechte(f)!=rechte:
                raise Fehler("Ausgabe oder Berechtigungen abweichend.")
            pruefen(test,soll)
            punkt("geprueft")
        _win(ktm.CommitTransaction(tx))
    finally:
        K.CloseHandle(tx)  # Ohne Commit verwirft NTFS alle Änderungen.
    try:
        with _datei(p) as f:
            final, test = _daten(p,f)
            if _kennung(final)!=_kennung(kandidat) or test!=ausgabe or _rechte(f)!=rechte:
                raise Fehler("Ziel oder Berechtigungen abweichend.")
            return final
    except Exception as exc:
        raise Pruefhalt(f"Ausgabe geschrieben. Ziel prüfen. {exc}") from exc


def speichern(quelle, ziel, erzeugen, pruefen, punkt=lambda phase: None):
    """ziel=None bedeutet bewusster Ersatz. punkt dient reproduzierbaren Fehlerproben."""
    o = _pfad(quelle.pfad)
    z = _pfad(ziel) if ziel is not None else o
    ersetzen = ziel is None
    if z.name.lower().startswith(".pag-") or (not ersetzen and z==o):
        raise Fehler("Unzulässiges Kopierziel.")
    with ExitStack() as stack:
        for ordner in {o.parent,z.parent}:
            stack.enter_context(_ordner(ordner/"probe"))
            if _reste(ordner):
                raise Pruefhalt("Arbeitsreste im Ordner. Zuerst prüfen.")
        try:
            original = stack.enter_context(_datei(o,loeschen=ersetzen))
            aktuell, daten = _daten(o,original)
        except (FileNotFoundError, PermissionError) as exc:
            raise Fehler(f"Quelldatei fehlt oder ist gesperrt: {o.name}") from exc
        if aktuell!=quelle or str(o)!=str(quelle.pfad):
            raise Fehler("Quelldatei geändert. Bitte neu laden.")
        if not ersetzen and os.path.lexists(z):
            raise Fehler("Kopierziel bereits vorhanden.")
        punkt("gebunden")
        ausgabe, soll = erzeugen(daten)
        m = z.parent/(".pag-"+uuid4().hex+".hinweis")
        n, h = m.with_suffix(".neu"), m.with_suffix(".halt")
        neu = marker = None
        gehalten = publiziert = False
        try:
            neu = stack.enter_context(_datei(n,True))
            rechte = _rechte(original) if ersetzen else None
            if ersetzen and rechte!=_rechte(neu):
                if (_rechte(original,4)!=_rechte(neu,4) or
                        _rechte(original,1)==_rechte(neu,1) or
                        _rechte(original,2)==_rechte(neu,2)):
                    raise Fehler("Abweichende Berechtigungen vor temporärer Ausgabe.")
                _entfernen(neu,n)
                return _ersatz_mit_alter_sid(quelle,original,rechte,ausgabe,pruefen,soll,punkt)
            punkt("schreiben")
            _schreiben(neu,ausgabe)
            if quelle.zone_hash is not None:
                _zone(n, schreiben=_pruefe_pfad(o,original))
            kandidat, test = _daten(n,neu)
            if kandidat.zone_hash != quelle.zone_hash:
                raise Fehler("Herkunftsmarkierung abweichend.")
            if test!=ausgabe:
                raise Fehler("Fehler beim Rücklesen.")
            pruefen(test,soll)
            punkt("geprueft")
            if ersetzen:
                if _rechte(original)!=_rechte(neu):
                    raise Fehler("Abweichende Berechtigungen.")
                marker = stack.enter_context(_datei(m,True))
                raw = json.dumps([z.name,m.name,z.parent.stat().st_ino,
                                  _kennung(quelle),_kennung(kandidat)]).encode()
                hinweis = raw+b"\n"+sha256(raw).hexdigest().encode()
                _schreiben(marker,hinweis)
                if _daten(m,marker)[1]!=hinweis:
                    raise Fehler("Hinweis fehlerhaft.")
            punkt("vorher")
            if _daten(o,original)[0]!=quelle:
                raise Fehler("Quelle während der Ausgabe geändert.")
            if ersetzen:
                _umbenennen(original,h)
                gehalten = True
                punkt("luecke")
            _umbenennen(neu,z)
            publiziert = True
            punkt("sichtbar")
            result, enddaten = _daten(z,neu)
            if _kennung(result)!=_kennung(kandidat) or enddaten!=ausgabe:
                raise Fehler("Zielprüfung fehlgeschlagen.")
            if gehalten:
                if _kennung(_daten(h,original)[0])!=_kennung(quelle):
                    raise Fehler("Gehaltene Fassung geändert.")
                punkt("bereinigen")
                _entfernen(original,h)
                gehalten = False
                punkt("abschluss")
                _entfernen(marker,m)
            neu.close()
            if _reste(z.parent):
                raise Fehler("Arbeitsreste vorhanden.")
            # Windows kann die endgültige Schreibzeit erst beim Schließen setzen.
            final = lesen(z)[0]
            if _kennung(final)!=_kennung(result):
                raise Fehler("Ziel nach Veröffentlichung geändert.")
            return final
        except Exception as exc:
            if publiziert:
                raise Pruefhalt(f"Ausgabe möglicherweise geschrieben. Nicht wiederholen. {exc}") from exc
            try:
                if gehalten:
                    if _kennung(_daten(h,original)[0])!=_kennung(quelle):
                        raise Fehler("Gehaltenes Original verändert.")
                    _umbenennen(original,z)
                for f,p in ((neu,n),(marker,m)):
                    if f is not None and not f.closed:
                        _entfernen(f,p)
            except Exception as cleanup:
                raise Pruefhalt(f"Unterbrochener Ersatz. Arbeitsdateien prüfen. {cleanup}") from exc
            if isinstance(exc,FileExistsError):
                raise Fehler("Ziel zwischenzeitlich belegt.") from exc
            raise
