"""Synthetic format probes in memory. No input images."""
from io import BytesIO
from pathlib import Path
import math, sys, traceback
import PIL
from PIL import Image,ImageCms,ImageDraw,ImageFont,ImageOps,PngImagePlugin,features

def encode(im,fmt,**opts):
    b=BytesIO()
    im.save(b,format=fmt,**opts)
    return b.getvalue()

def decode(blob):
    with Image.open(BytesIO(blob)) as v:
        v.verify()
    im=Image.open(BytesIO(blob))
    im.load()
    return im

def allowed(im,blob):
    if im.format=="PNG" and blob[24]!=8:  # IHDR sample depth, validated test input
        return False
    if getattr(im,"n_frames",1)!=1 or getattr(im,"is_animated",False):
        return False
    return im.mode in {"PNG":{"RGB","RGBA","L"},"BMP":{"RGB"},
                       "TIFF":{"RGB","L"},"JPEG":{"RGB","L"}}.get(im.format,set())

def raster(mode):
    im=Image.new("RGBA",(43,29))
    im.putdata([((x*13)%256,(y*11)%256,(x+7*y)%256,(x*9+y)%256)
                for y in range(29) for x in range(43)])
    return im.convert(mode)

def same(im,ref):
    assert im.size==ref.size and im.mode==ref.mode and im.tobytes()==ref.tobytes()

def edit(im):
    return im.transpose(Image.Transpose.ROTATE_90).crop((2,3,25,38))

def checkdpi(im,dpi):
    assert all(abs(a-b)<0.03 for a,b in zip(im.info["dpi"],dpi,strict=True)),im.info.get("dpi")

icc=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
def lossless(fmt,mode):
    options={"dpi":(300,200)}
    if fmt in ("PNG","TIFF") and mode!="L":
        options["icc_profile"]=icc
    if fmt=="PNG":
        meta=PngImagePlugin.PngInfo()
        meta.add_text("Quelle","Postamt 1871")
        options["pnginfo"]=meta
    if fmt=="TIFF":
        options["tiffinfo"]={270:"Test 1871",315:"Pagina"}
        options["compression"]="raw"
    original=raster(mode)
    source=encode(original,fmt,**options)
    im=decode(source)
    assert allowed(im,source)
    same(im,original)
    checkdpi(im,(300,200))
    options["dpi"]=im.info["dpi"][::-1]
    if "icc_profile" in options:
        assert im.info["icc_profile"]==icc
        options["icc_profile"]=im.info["icc_profile"]
    if fmt=="PNG":
        meta=PngImagePlugin.PngInfo()
        meta.add_text("Quelle",im.info["Quelle"])
        options["pnginfo"]=meta
    if fmt=="TIFF":
        options["tiffinfo"]={i:im.tag_v2[i] for i in (270,315)}
    out=decode(encode(edit(im),fmt,**options))
    assert out.format==fmt
    ref=Image.new(mode,(23,35))
    for y in range(35):
        for x in range(23):
            ref.putpixel((x,y),original.getpixel((42-y-3,x+2)))
    same(out,ref)
    checkdpi(out,(200,300))
    if "icc_profile" in options:
        assert out.info["icc_profile"]==icc
    if fmt=="PNG":
        assert out.info["Quelle"]=="Postamt 1871"
    if fmt=="TIFF":
        assert (out.tag_v2[270],out.tag_v2[315])==("Test 1871","Pagina")
        assert set(out.tag_v2[258])=={8}

def orient(n):
    ex=Image.Exif()
    ex[274]=n
    ex[315]="Pagina"
    ex[306]="1871:06:01 10:00:00"
    im=decode(encode(raster("RGB"),"JPEG",quality=95,exif=ex,icc_profile=icc,dpi=(300,200)))
    assert im.getexif()[274]==n and im.info["icc_profile"]==icc
    corrected=ImageOps.exif_transpose(im)
    w,h=im.size
    assert corrected.size==((w,h) if n<5 else (h,w))
    for y in range(h):
        for x in range(w):
            a,b=w-1-x,h-1-y
            uv=[(x,y),(a,y),(a,b),(x,b),(y,x),(b,x),(b,a),(y,a)][n-1]
            assert corrected.getpixel(uv)==im.getpixel((x,y))
    ex2=corrected.getexif()
    ex2[274]=1
    dpi=im.info["dpi"] if n<5 else im.info["dpi"][::-1]
    out=decode(encode(corrected,"JPEG",quality=95,exif=ex2,icc_profile=im.info["icc_profile"],dpi=dpi))
    assert out.info["icc_profile"]==icc and out.getexif()[274]==1
    assert out.getexif()[315]=="Pagina" and out.getexif()[306]==ex[306]
    assert out.size==corrected.size
    checkdpi(out,dpi)
    same(ImageOps.exif_transpose(out),out)

def script(q):
    im=Image.new("RGB",(900,360),(241,231,203))
    d=ImageDraw.Draw(im)
    for i,sz in enumerate((12,15,19,24,32)):
        font=ImageFont.truetype("times.ttf",sz)
        d.text((24,16+i*49),"Kgl. Post-Amt.  1/2 Sgr.  Berlin, den 12. Mai 1871.  No. 387",font=font,fill=(48,33,23))
    for x in range(30,850,6):
        d.line((x,275,x+3,325),fill=(83,39,20))
    d.ellipse((697,35,855,192),outline=(139,39,29),width=2)
    source=encode(im,"JPEG",quality=95,subsampling=0,dpi=(300,300),icc_profile=icc)
    src=decode(source)
    assert allowed(src,source)
    ref=src.crop((10,10,890,350)).transpose(Image.Transpose.ROTATE_270)
    data=encode(ref,"JPEG",quality=q,subsampling=0,icc_profile=src.info["icc_profile"],dpi=src.info["dpi"])
    out=decode(data)
    assert out.size==ref.size and out.info["icc_profile"]==icc
    checkdpi(out,(300,300))
    dif=[abs(a-b) for a,b in zip(ref.tobytes(),out.tobytes(),strict=True)]
    mse=sum(v*v for v in dif)/len(dif)
    assert mse>0
    switches=sum((a<128)!=(b<128) for a,b in zip(ref.convert("L").tobytes(),out.convert("L").tobytes()))
    print("JPEG",q,len(data),"MSE %.5f PSNR %.2f max %d threshold %d"%
          (mse,10*math.log10(255**2/mse),max(dif),switches))

def blocked(kind):
    if kind in ("GIF","TIFF"):
        blob=encode(raster("RGB"),kind,save_all=True,append_images=[Image.new("RGB",(43,29),"red")])
    elif kind=="16bit":
        blob=encode(Image.new("I;16",(43,29),4096),"PNG")
    else:
        blob=encode(raster("RGB").convert("P"),"PNG")
    im=decode(blob)
    if kind in ("GIF","TIFF"):
        assert im.n_frames==2
    assert not allowed(im,blob)

def rgb16():
    import struct,zlib
    def chunk(tag,body):
        return struct.pack(">I",len(body))+tag+body+struct.pack(">I",zlib.crc32(tag+body))
    header=struct.pack(">IIBBBBB",2,1,16,2,0,0,0)
    row=b"\0"+struct.pack(">6H",256,512,768,257,513,769)
    blob=(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+
          chunk(b"IDAT",zlib.compress(row))+chunk(b"IEND",b""))
    im=decode(blob)
    print("PNG16",im.mode,im.getpixel((0,0)),im.getpixel((1,0)))
    assert not allowed(im,blob)

def damaged():
    try:
        decode(encode(raster("RGB"),"PNG")[:45])
    except (OSError,SyntaxError,ValueError):
        return
    raise AssertionError("truncation missed")

def implicit():
    ex=Image.Exif()
    ex[315]="Pagina"
    inp=decode(encode(raster("RGB"),"JPEG",exif=ex,icc_profile=icc,dpi=(300,200)))
    plain=decode(encode(edit(inp),"JPEG"))
    assert not plain.getexif().get(315) and not plain.info.get("icc_profile")

if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    print(sys.version.split()[0],PIL.__version__,[(x,features.version(x)) for x in ("jpg","libjpeg_turbo","libtiff","littlecms2")])
    cases=[(lossless,f,m) for f,modes in (("PNG",("RGB","RGBA","L")),("BMP",("RGB",)),("TIFF",("RGB","L"))) for m in modes]
    cases += [(orient,n) for n in range(1,9)]+[(script,q) for q in (80,95,100)]
    cases += [(blocked,f) for f in ("GIF","TIFF","16bit","palette")]+[(damaged,),(implicit,),(rgb16,)]
    errors=0
    for func,*args in cases:
        try:
            func(*args)
            print("PASS",func.__name__,*args)
        except Exception:
            errors+=1
            traceback.print_exc()
            print("FAIL",func.__name__,*args)
    sys.exit(bool(errors))
