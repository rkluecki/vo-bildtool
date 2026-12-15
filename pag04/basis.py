import ctypes as c
from pathlib import Path
import tkinter as tk
from PIL import Image, ImageDraw, ImageFont

VERSION = '2.0.0'
GRUEN = '#104B34'
CREME = '#faf6ea'
PFADE = dict(line.split('=', 1) for line in
              Path(__file__).with_name('pfade.properties').read_text().splitlines()
              if '=' in line)


def symbol(name, px, farbe=GRUEN):
    paths = ''.join(f'<path d="{d}"/>' for d in PFADE[name].split('|'))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" '
           f'viewBox="-1 -1 26 26" fill="none" stroke="{farbe}" stroke-width="2" '
           f'stroke-linecap="round" stroke-linejoin="round">{paths}</svg>')
    return tk.PhotoImage(data=svg, format="svg")


def fenster():
    u = c.windll.user32
    u.SetProcessDpiAwarenessContext(c.c_void_p(-4))
    r = tk.Tk()
    r.title(f'Pagina    ·    Bildarbeitsplatz     /     {VERSION}')
    r.update_idletasks()
    hwnd = u.GetParent(r.winfo_id())
    dpi = u.GetDpiForWindow(hwnd)
    for attr, rgb in [(35, 0x344B10), (36, 0xEAF6FA)]:
        hr = c.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, c.byref(c.c_uint(rgb)), 4)
        print('DWM', attr, hr, 'dpi', dpi)
    return r, dpi / 96


def muster(p, i, gross=False):
    w = 6000 if gross else 900
    h = w*2//3
    im = Image.new("RGB", (w,h), '#f3e7cb')
    d = ImageDraw.Draw(im)
    k = w/900
    def box(*a):
        return tuple(round(x*k) for x in a)
    def schrift(x,y,text,n,color=GRUEN):
        d.text(box(x,y),text,color,ImageFont.truetype("georgia.ttf",round(n*k)))
    for x in range(0,w,w//30):
        d.line((x,0,x,h),'#e3d6b8',round(k))
    for y in range(0,h,w//30):
        d.line((0,y,w,y),'#e3d6b8',round(k))
    for j,(x,y) in enumerate([(0,0),(870,0),(0,570),(870,570)]):
        d.rectangle(box(x,y,x+29,y+29),[GRUEN,'#b45635','#45638a','#bc983c'][j])
    d.rectangle(box(60,60,840,540),'#fff7e2',GRUEN,round(2*k))
    schrift(90,85,'P O S T A R C H I V     /     M U S T E R B L A T T',15)
    schrift(90,130,['Briefpost','Landpost','Bahnpost'][i%3],66)
    schrift(90,240,'Verzeichnis der Sendungen',26)
    for a in range(5):
        y = 310+40*a
        d.line(box(90,y,800,y),'#958765',round(k))
        schrift(100,y+7,f'{a+1:02}       Station  {chr(65+a)}              {8+a}.30 Uhr                Nr.  {i*5+a:04}',17)
    rot = '#a6442e'
    for b in (0,7):
        d.ellipse(box(630+b,95+b,790-b,255-b),outline=rot,width=round(3*k))
    schrift(672,125,'PROBE',20,rot)
    schrift(664,155,f'{i+1:04}',34,rot)
    im.save(p, dpi=(300,300), compress_level=1)
