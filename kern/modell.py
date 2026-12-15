"""Unveränderliche Aufträge und Ergebnisse. Keine Oberfläche."""
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class Fehler(Exception):
    """Eindeutig lokaler Vorprüfungsfehler."""


class Pruefhalt(Fehler):
    """Kein weiterer Auftrag bis zur Klärung."""


class Status(StrEnum):
    ERFOLG = "gespeichert"
    FEHLER = "fehlgeschlagen"
    HALT = "Prüfhalt"
    OFFEN = "ausstehend"


@dataclass(frozen=True)
class Fassung:
    pfad: Path
    volume: int
    datei: int
    laenge: int
    zeit_ns: int
    sha256: str
    zone_hash: str | None = None


@dataclass(frozen=True)
class Plan:
    winkel: int = 0
    box: tuple[int, int, int, int] | None = None


@dataclass(frozen=True)
class Stand:
    quelle: Fassung
    groesse: tuple[int, int]
    revision: int = 0
    plan: Plan = Plan()
    vorher: tuple[Plan, ...] = ()
    nachher: tuple[Plan, ...] = ()
    exportiert: bool = False

    @property
    def geaendert(self):
        return self.plan != Plan()


@dataclass(frozen=True)
class Auftrag:
    stand: Stand
    kopie: Path | None  # None nur nach ausdrücklicher Wahl "Ersetzen"
    qualitaet: int = 100

    @classmethod
    def ersatz(cls, stand, qualitaet=100):
        return cls(stand, None, qualitaet)

    @property
    def ziel(self):
        return self.stand.quelle.pfad if self.kopie is None else self.kopie


@dataclass(frozen=True)
class Ergebnis:
    auftrag: Auftrag
    status: Status
    meldung: str
    fassung: Fassung | None = None
    groesse: tuple[int, int] | None = None
