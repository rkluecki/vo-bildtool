"""Halboffene Pixelkanten im aufrechten Vollbild. Keine Anzeigezustände."""
from dataclasses import replace
from fractions import Fraction
from math import floor, ceil

from .modell import Fehler, Plan


def validiere(box, groesse):
    if not isinstance(box, tuple) or len(box) != 4 or any(type(v) is not int for v in box):
        raise Fehler("Vier ganzzahlige Pixelkanten erforderlich.")
    l, t, r, b = box
    w, h = groesse
    if not (0 <= l < r <= w and 0 <= t < b <= h):
        raise Fehler("Leere Auswahl oder Auswahl außerhalb des Bildes.")
    return box


def transformiere(plan, groesse):
    w, h = groesse
    if type(plan.winkel) is not int or plan.winkel not in (0, 90, 180, 270):
        raise Fehler("Ungültige Vierteldrehung.")
    l, t, r, b = validiere(plan.box if plan.box is not None else (0, 0, w, h), groesse)
    for _ in range(plan.winkel // 90):
        l, t, r, b = t, w-r, b, w-l
        w, h = h, w
    return (w, h), (l, t, r, b)


def auswahl(stand, zug, ursprung, anzeige):
    """Nur bei neuer Mausauswahl runden, nie beim Zoomen oder Neuzeichnen."""
    masse, _ = transformiere(stand.plan, stand.groesse)
    kanten = []
    for i, n in enumerate(masse):
        if anzeige[i] <= 0:
            raise Fehler("Ungültige Anzeigegröße.")
        a, b = sorted(Fraction(zug[j]-ursprung[i]) * n / anzeige[i] for j in (i, i+2))
        a, b = max(0, a), min(n, b)
        if b <= a:
            raise Fehler("Keine Auswahl im Bild.")
        kanten.append((floor(a), ceil(b)))
    return zuschnitt(stand, tuple(x for paar in zip(*kanten) for x in paar))


def _neu(s, plan):
    transformiere(plan, s.groesse)
    if plan == s.plan:
        return s
    return replace(s, plan=plan, revision=s.revision+1, vorher=s.vorher+(s.plan,),
                   nachher=(), exportiert=False)


def zuschnitt(s, box):
    masse, _ = transformiere(s.plan, s.groesse)
    kanonisch = None
    if box is not None:
        _, kanonisch = transformiere(Plan(-s.plan.winkel % 360, box), masse)
    return _neu(s, Plan(s.plan.winkel, kanonisch))


def drehen(s, grad):
    return _neu(s, Plan((s.plan.winkel+grad) % 360, s.plan.box))


def reset(s):
    return _neu(s, Plan(0, s.plan.box))


def zurueck(s):
    if not s.vorher:
        return s
    return replace(s, plan=s.vorher[-1], vorher=s.vorher[:-1], nachher=s.nachher+(s.plan,),
                   revision=s.revision+1, exportiert=False)


def wiederholen(s):
    if not s.nachher:
        return s
    return replace(s, plan=s.nachher[-1], nachher=s.nachher[:-1], vorher=s.vorher+(s.plan,),
                   revision=s.revision+1, exportiert=False)
