"""Vollständiger isolierter Prüflauf, ohne Installation oder Produktivstart."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

tests = Path(__file__).resolve().parent
projekt = tests.parent
ausgabe = projekt / "ausgaben" / "tests"
ausgabe.mkdir(parents=True, exist_ok=True)

for name in ("env", "b01", "b02", "schriftprobe", "test_kern", "test_integration", "messung"):
    protokoll = ausgabe / f"{name}.log"
    with protokoll.open("wb") as stream:
        lauf = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", tests / f"{name}.py"],
            stdout=stream, stderr=subprocess.STDOUT,
        )
    if lauf.returncode:
        raise SystemExit(f"{name} fehlgeschlagen. Siehe {protokoll}")
    print(name, "OK")

with (ausgabe / "sha256.log").open("w", encoding="utf-8") as stream:
    for ordner in (projekt / "kern", tests):
        for pfad in sorted(ordner.glob("*.py")) + sorted(ordner.glob("requirements.txt")):
            print(sha256(pfad.read_bytes()).hexdigest(), pfad.relative_to(projekt), file=stream)
