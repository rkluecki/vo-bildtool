"""F06 – ausschließlich im Speicher erzeugte Schriftbilder."""
from io import BytesIO
from pathlib import Path
import math
import sys
from PIL import Image, ImageDraw, ImageFont, JpegImagePlugin

testordner = Path(__file__).resolve().parent
sys.path[:0] = [str(testordner.parent), str(testordner)]
from kern.bildformat import jpeg_probe


def muster(fontname,farbe,grund,breite):
    bild=Image.new("RGB",(900,360),grund)
    draw=ImageDraw.Draw(bild)
    for i,grad in enumerate([10,12,16,20,24,28]):
        font=ImageFont.truetype(fontname,grad)
        draw.text((23,13+i*46),"Königl. Post-Expedition.  1/2 Sgr.  No. 387.  12. Mai 1871",
                  fill=farbe,font=font)
    for x in range(20,875,5):
        draw.line((x,300,x+3,343),fill=farbe,width=breite)
    draw.ellipse((709,14,867,172),outline=(151,43,33),width=2)
    return bild


def messen():
    for name,args in [
        ("Feinsatz",("times.ttf",(25,21,17),(249,248,241),1)),
        ("Verblasst",("georgia.ttf",(119,98,79),(224,214,178),1)),
        ("Farbdruck",("timesbd.ttf",(26,49,121),(242,224,182),2))]:
        orig=muster(*args)
        # Bereits JPEG-kodierte Vorlage einmal drehen und beschneiden.
        with Image.open(BytesIO(jpeg_probe(orig,95))) as eingang:
            ref=eingang.crop((10,10,890,350)).transpose(Image.Transpose.ROTATE_270)
        for q in (80,95,100):
            blob=jpeg_probe(ref,q)
            if q==100 and blob!=jpeg_probe(ref):
                raise AssertionError("Standard stimmt nicht")
            with Image.open(BytesIO(blob)) as out:
                if JpegImagePlugin.get_sampling(out)!=0 or out.size!=ref.size:
                    raise AssertionError("Kein 4:4:4 oder falsche Größe")
                diff=[abs(a-b) for a,b in zip(ref.tobytes(),out.tobytes(),strict=True)]
                mse=sum(x*x for x in diff)/len(diff)
                wechsel=sum((a<128)!=(b<128) for a,b in zip(
                    ref.convert("L").tobytes(),out.convert("L").tobytes(),strict=True))
                yield name,q,len(blob),round(mse,5),round(10*math.log10(65025/mse),2),max(diff),wechsel


if __name__=="__main__":
    print("Probe Q Bytes MSE PSNR Max Wechsel")
    for row in messen():
        print(*row)
