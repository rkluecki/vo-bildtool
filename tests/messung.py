"""B05 – Paarvergleich derselben Ansichtsoperationen, ohne produktive Daten."""
from pathlib import Path
import sys
import tempfile
from time import perf_counter
from statistics import median
from unittest.mock import patch
from PIL import Image
testordner = Path(__file__).resolve().parent
sys.path[:0] = [str(testordner.parent), str(testordner)]
from kern import speicherlauf as sl, dateizugriff as dz, bildformat as bf, bearbeitung as b


def messung(p,budget):
    s=sl.Sitzung(budget)
    stand=s.bearbeiten(s.laden(p),b.drehen,90)
    zeiten=[]
    with patch.object(dz,"lesen",wraps=dz.lesen) as lesen, \
         patch.object(bf,"lesen",wraps=bf.lesen) as dekodieren, \
         patch.object(dz,"sha256",wraps=dz.sha256) as hashfunktion:
        for i in range(12):
            start=perf_counter()
            _,ansicht=s.vorschau(stand,(370+20*(i%3),500))
            zeiten.append((perf_counter()-start)*1000)
            ansicht.close()
        zahlen=lesen.call_count,dekodieren.call_count,hashfunktion.call_count
    print(budget,s.cache_bytes,*(zahlen),round(median(zeiten),2),round(sum(zeiten),2))
    if zahlen!=((0,0,0) if budget else (12,12,12)):
        raise AssertionError("unerwartete Zahl von Vollzugriffen")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as d:
        p=Path(d)/"raster.png"
        Image.linear_gradient("L").resize((2000,1500)).convert("RGB").save(p)
        print("Budget Cachekosten Lesen Dekodieren SHA256 Median_ms Gesamt_ms")
        for budget in (0,64*1024**2,64*1024**2,0):
            messung(p,budget)
