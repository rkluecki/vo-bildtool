"""Lokale Hilfe für Pagina 2.0.0."""
import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox

BUECHER = ("Benutzerhandbuch", "Technisches Handbuch")
THEMEN = {
    "Navigation": "Öffnen Sie über „Bildordner auswählen“ oder „Ordner wechseln“ einen lokalen NTFS-Ordner. Wählen Sie links eine Miniatur oder geben Sie unten die Bildnummer ein und drücken Sie Eingabe. Pfeile blättern außerhalb des Eingabefelds. Mit ±10 springen Sie weiter. Offene Bearbeitungen bleiben beim Blättern erhalten.",
    "Zuschnitt": "Im Modus Rahmen links ziehen, innen verschieben und die gelben Griffe nachstellen. Rechts ziehen verschiebt die Ansicht. Vorschau zeigt das Ergebnis. Entf löscht den Rahmen, 0 setzt die Drehung zurück. Strg+Z macht den letzten Schritt rückgängig.",
    "Original": "Hier sehen Sie die Quelle ohne vorgemerkte Änderungen. Wechseln Sie zu Rahmen, um zu bearbeiten, oder zu Vorschau, um das Ergebnis zu sehen.",
    "Vorschau": "Prüfen Sie Ausschnitt und Drehung. Zum Korrigieren zurück zu Rahmen. Strg+S öffnet die Auswahl für das aktuelle Bild. Es wird noch nichts geschrieben.",
    "Speicherarbeitsplatz": "Wählen Sie Umfang und Ziel. Bei Auswahl markieren Sie Zeilen per Klick oder Leertaste. Kopien bleiben im Quellordner und lassen die Bearbeitung offen. Überschreiben ersetzt Originale ohne Sicherung oder Rückgängig. JPEG wird verlustbehaftet mit Qualität 100 und 4:4:4 neu kodiert. Ungeprüfte Formate bleiben gesperrt.",
    "Speichervorgang": "Abbrechen wirkt an der Dateigrenze. Bereits gespeicherte Bilder bleiben gespeichert. Prüfen Sie danach jede Zeile der Ergebnisübersicht.",
    "Ergebnisübersicht": "Markieren Sie eine Zeile für Details. Ausstehende Bilder wurden noch nicht verarbeitet. Bei Prüfhalt weder wiederholen noch Arbeitsdateien löschen. Quelle und Ziel manuell zuordnen.",
    "Einstellungen": "Die natürliche Sortierung ordnet 2 vor 10. Miniaturleiste und Tooltips lassen sich einzeln wählen. JPEG ist fest auf Qualität 100 und 4:4:4 eingestellt. Jede neue Kodierung kann Details verändern. Übernehmen speichert die Einstellungen.",
}


def anzeigen(parent, thema):
    messagebox.showinfo("Pagina · " + thema, THEMEN[thema], parent=parent)
    return "break"


def handbuch(parent, titel):
    basis = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3]
    name = "Pagina_" + titel.replace(" ", "_") + ".pdf"
    datei = basis / "wissen" / name
    if not datei.is_file() and hasattr(sys, "_MEIPASS"):
        datei = Path(sys._MEIPASS) / "wissen" / name
    try:
        os.startfile(str(datei))
    except OSError as exc:
        messagebox.showerror("Pagina · Hilfe",
                             f"{titel} lässt sich nicht öffnen. Bitte Datei und PDF-Anwendung prüfen.\n{datei}\n{exc}",
                             parent=parent)


def einrichten(app, navigation):
    root = app.r

    def kontext(event=None):
        fokus = root.focus_get()
        if app.panel:
            if app.panel.ergebnis:
                thema = "Ergebnisübersicht"
            elif app.busy:
                thema = "Speichervorgang"
            else:
                thema = "Speicherarbeitsplatz"
        elif not app.files or fokus in (app.pages_button, *app.rows) or getattr(fokus, "master", None) == navigation:
            thema = "Navigation"
        elif fokus in app.modes.values() or fokus == app.cv or app.drag:
            thema = "Zuschnitt" if app.mode == "Rahmen" else app.mode
        elif fokus in (app.workspace, app.save):
            thema = "Speicherarbeitsplatz"
        else:
            thema = "Navigation" if fokus in (None, root) else "Zuschnitt"
        return anzeigen(root, thema)

    leiste = tk.Menu(root)
    hilfe = tk.Menu(leiste, tearoff=False)
    leiste.add_cascade(label="Hilfe", menu=hilfe)
    hilfe.add_command(label="Hilfe zum aktuellen Bereich", accelerator="F1", command=kontext)
    hilfe.add_separator()
    for titel in BUECHER:
        hilfe.add_command(label=titel, command=lambda t=titel: handbuch(root, t))
    root.configure(menu=leiste)
    root.bind("<F1>", kontext)
