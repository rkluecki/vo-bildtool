"""python -B -m pag04.messung · ausschließlich temporäre Testdaten."""
import ctypes as c
from time import perf_counter as clock, sleep
from pathlib import Path
from PIL import ImageGrab
from .app import start
from kern import bearbeitung as b
from .basis import PFADE,symbol


def capture(hwnd):
    """PrintWindow zeichnet nur das eigene Fenster inklusive Systemrahmen."""
    from PIL import Image
    from ctypes.wintypes import RECT
    u,g = c.windll.user32,c.windll.gdi32
    rect = RECT()
    assert u.GetWindowRect(hwnd,c.byref(rect))
    w,h = rect.right-rect.left,rect.bottom-rect.top
    dc = u.GetWindowDC(hwnd)
    mem = g.CreateCompatibleDC(dc)
    bitmap = g.CreateCompatibleBitmap(dc,w,h)
    old = g.SelectObject(mem,bitmap)
    try:
        assert u.PrintWindow(hwnd,mem,2)
        info = (c.c_int*10)(40,w,-h,0x200001)
        data = c.create_string_buffer(4*w*h)
        g.SelectObject(mem,old)
        assert g.GetDIBits(mem,bitmap,0,h,data,info,0)==h
        return Image.frombytes('RGB',(w,h),data.raw,'raw','BGRX')
    except AssertionError:
        return ImageGrab.grab(window=hwnd)
    finally:
        g.SelectObject(mem,old)
        g.DeleteObject(bitmap)
        g.DeleteDC(mem)
        u.ReleaseDC(hwnd,dc)


def rss():
    mem = (c.c_size_t*10)()
    assert c.windll.kernel32.K32GetProcessMemoryInfo(c.c_void_p(-1),c.byref(mem),c.sizeof(mem)), c.windll.kernel32.GetLastError()
    return mem[2]/2**20


def report(label,data):
    print(label,len(data),'ms p50/p95/max',*(round(sorted(data)[i],2) for i in
          (len(data)//2,int(.95*len(data))-1,-1)),flush=True)


def run(a,kurz=False):
    r = a.r
    r.state('normal')
    r.geometry('1260x840+24+24')
    def wait(ok=lambda:a.s is not None):
        end = clock()+12
        while True:
            r.update()
            if ok():
                break
            assert clock()<end,a.note.get()
            sleep(.001)
        r.update_idletasks()
    wait()
    wait(lambda:not a.job)
    n = a.px
    from PIL import ImageTk
    for name in PFADE:
        for color in ('#104B34','#747c77','#006b45'):
            icon = symbol(name,n,color)
            pts = [(x,y) for x in range(n) for y in range(n) if not icon.transparency_get(x,y)]
            assert pts and icon.width()==icon.height()==n
            if any(min(x,y)==0 or max(x,y)==n-1 for x,y in pts):
                print('Rand',n,name,color)
            # Teiltransparente Kanten werden von Tk mit ganzzahligen Farbkanälen gerundet.
        rgba = max(ImageTk.getimage(icon).get_flattened_data(),key=lambda pixel:pixel[3])
        assert rgba[3]>0
        limit = 0 if rgba[3]==255 else 1
        assert max(abs(v-w) for v,w in zip(rgba,bytes.fromhex(color[1:])))<=limit,(name,color,rgba)
    print('M01',len(PFADE)*3,'Varianten',r.winfo_reqwidth(),r.winfo_reqheight(),flush=True)
    a.zoom(1/a.z)
    def drag(x,y,u,v,key=1):
        for event,i,j in [('Button-',x,y),('B',u,v),('ButtonRelease-',u,v)]:
            a.cv.event_generate('<'+event+str(key)+('-Motion' if event=='B' else '')+'>',x=i,y=j)
    x,y = 3000+a.x,2000+a.y
    drag(x,y,x+1,y+1)
    assert a.s.plan.box==(3000,2000,3001,2001),a.s
    for u,v in [(0,0),(5999,0),(5999,3999),(0,3999)]:
        drag(100,100,150-a.x-u,150-a.y-v,3)
        assert (u+a.x,v+a.y)==(50,50) and a.s.plan.box==(3000,2000,3001,2001)
    a.fit()
    box = (281,237,5719,3763)
    a.edit(b.zuschnitt,box)
    assert len(a.handles)==8
    for hit,(x,y) in list(a.handles.items()):
        drag(x,y,x+2,y+2)
        assert a.s.plan.box!=box
        a.edit(b.zuschnitt,box)
    wait()
    sleep(.35)
    r.update()
    hwnd = c.windll.user32.GetParent(r.winfo_id())
    shot = capture(hwnd)

    print('Screenshot',shot.size,shot.getpixel((90,17)),flush=True)
    times = []
    for i in range(20):
        for j in range(5):
            t = clock()
            if j==0:
                a.zoom(1/a.z)
            if j==1:
                a.zoom(2/a.z)
            if j==2:
                drag(310,290,360,340,3)
            if j==3:
                r.geometry(f'{1250+i%2*10}x840')
            if j==4:
                a.edit(b.drehen,270)
            wait()
            times.append(1000*(clock()-t))
            assert a.s.plan.box==box
    report('M02',times)
    print('M02 <=100',sum(t<=100 for t in times))
    if kurz:
        import sys
        assert set(PFADE)==set(a.icons)
        if getattr(sys,'frozen',False):
            resources = Path(sys._MEIPASS)/'pag04'
            assert Path(__file__).parent==resources
            assert all((resources/p).stat().st_size for p in ('pfade.properties','LICENSE.txt','FEATHER-MIT.txt'))
        assert shot.getpixel((90,17))==(16,75,52)
        a.cv.focus_force()
        wait()
        r.event_generate('<Right>')
        wait()
        assert a.s.quelle.pfad==a.files[1]
        a.entry.focus_force()
        wait()
        a.entry.delete(0,'end')
        a.entry.insert(0,'9')
        a.entry.event_generate('<Return>')
        wait()
        assert a.s.quelle.pfad==a.files[8]
        a.go(0,'Vorschau')
        wait()
        assert a.im.size==(5438,3526)
        print('Paketprobe OK',Path.cwd(),flush=True)
        return
    a.go(1)
    wait()
    for i in range(10):
        a.toggle()
        r.update()
        a.toggle()
        for pages in (range(0,1000,5),range(995,-1,-5)):
            for p in pages:
                a.strip(p)
                r.update()
            wait(lambda:not a.job)
            assert all(k in a.thumbs for k in range(p,p+5))
        cache = a.core.cache_bytes+sum(4*x.width()*x.height() for x in a.thumbs.values())+4*(a.im.width*a.im.height+a.photo.width()*a.photo.height())
        print('M03',i+1,round(cache/2**20,2),round(rss(),2),flush=True)
    gaps = []
    def beat():
        gaps.append(clock())
        r.after(10,beat)
    beat()
    a.cv.focus_force()
    wait()
    for label in ('kalt','warm'):
        if label=='warm':
            a.go(a.i+1)
            wait()
            a.go(a.i-1)
            wait()
        times = []
        for j in range(100):
            step = 1 if label=='kalt' or j%2==0 else -1
            target = a.i+step
            t = clock()
            r.event_generate('<Right>' if step==1 else '<Left>')
            wait()
            times.append(1000*(clock()-t))
            assert a.s.quelle.pfad==a.files[target]
        report(label,times)
        if label=='kalt':
            print('6000x4000 ms',times[48],times[98])
    old = a.load
    from threading import Event
    order = []
    first_started, burst, last_ready = Event(), Event(), Event()
    def delayed(i,m,*args):
        if i==200:
            first_started.set()
            assert last_ready.wait(8)
        elif i!=219:
            assert burst.wait(8)
        result = old(i,m,*args)
        order.append(i)
        if i==219:
            last_ready.set()
        return result
    a.load = delayed
    a.entry.focus_force()
    wait()
    for i in range(200,220):
        t = clock()
        a.entry.delete(0,'end')
        a.entry.insert(0,str(i+1))
        a.entry.event_generate('<Return>')
        a.entry.focus_force()
        wait(first_started.is_set if i==200 else lambda:True)
        assert a.i==i,(a.i,i)
    burst.set()
    wait()
    final = clock()
    wait(lambda:a.rejected==19)
    print('M04',order,'abgewiesen',a.rejected,'Lücke ms',round(max(y-x for x,y in zip(gaps,gaps[1:]))*1000,2),'letztes ms',round((final-t)*1000,2))
    assert 200 in order and order!=sorted(order) and a.s.quelle.pfad==a.files[219]
    a.load = old
    a.go(0,'Vorschau')
    wait()
    assert a.im.size==(5438,3526)
    a.go(0,'Original')
    wait()
    assert a.im.size==(6000,4000)
    print('Cache mit Original MiB',(a.core.cache_bytes+4*6000*4000+4*a.photo.width()*a.photo.height()+sum(4*x.width()*x.height() for x in a.thumbs.values()))/2**20)
    a.speichern(set(a.marks),'kopie')
    wait(lambda:not a.busy)
    print('Export',a.s.exportiert,a.note.get())
    assert a.s.exportiert and a.s.geaendert
    from PIL import Image,ImageChops
    with Image.open(next(a.files[0].parent.glob('Kopie-*.png'))) as copy:
        assert not ImageChops.difference(copy,a.im.crop(box)).getbbox()


    import gc
    def handles():
        n = c.c_ulong()
        assert c.windll.kernel32.GetProcessHandleCount(c.c_void_p(-1),c.byref(n))
        return n.value
    wait(lambda:not a.job)
    gc.collect()
    print('Last Start',handles(),rss())
    samples = []
    first = len(gaps)
    for cycle in range(3):
        for i in range(0,1000,50):
            a.go(i,'Rahmen')
            wait()
            assert a.s.quelle.pfad==a.files[i]
            assert a.core.cache_bytes<=112*2**20 and len(a.thumbs)<=40
            samples.append(rss())
        for j in range(100):
            a.go(j%20*50)
            r.update()
        wait(lambda:a.s and not a.pending_loads and not a.job)
        assert a.s.quelle.pfad==a.files[950]
        gc.collect()
        print('Last',cycle+1,'Handles',handles(),'RSS',round(rss(),2),'abgewiesen',a.rejected)
    print('Last RSS Stichprobe max',max(samples),'Lücke',1000*max(y-x for x,y in zip(gaps[first:],gaps[first+1:])))


def arbeitsplatz(a):
    r = a.r
    errors = []
    r.report_callback_exception = lambda typ,value,tb:errors.append(value)
    def wait(ok):
        end = clock()+10
        while True:
            r.update()
            assert not errors,errors
            if ok():
                break
            assert clock()<end,a.note.get()
            sleep(.005)
    wait(lambda:a.s and not a.job)
    assert r.state()=='zoomed' and set(a.icons)==set(PFADE)
    a.edit(b.zuschnitt,(281,237,5719,3763))
    assert len(a.handles)==8
    wait(lambda:True)
    sleep(.25)
    r.update()
    shot = capture(c.windll.user32.GetParent(r.winfo_id()))
    print('Fenster',shot.size,'Bildbereich',a.cv.winfo_width(),a.cv.winfo_height())
    a.toggle()
    r.update()
    assert not a.side.winfo_ismapped()
    a.toggle()
    a.go(1)
    wait(lambda:a.s and not a.job)
    a.edit(b.drehen,90)
    a.go(0,'Vorschau')
    wait(lambda:a.s)
    assert a.im.size==(5438,3526)
    a.speichern(set(a.marks),'kopie')
    assert a.timer and a.busy
    start_angle = a.ring.itemcget(a.arc,'start')
    wait(lambda:not a.busy)
    assert not a.timer and a.progress['value']==2 and a.s.exportiert
    assert a.ring.itemcget(a.arc,'start')!=start_angle
    print('Navigation, Zuschnitt, Vorschau, Ladering und Testexport OK')


def tastatur(a):
    """Echte Windows-Eingabe nur bei aktivem eigenem Testfenster."""
    r = a.r
    u = c.windll.user32
    hwnd = u.GetParent(r.winfo_id())
    # INPUT für die freigegebene Windows-x64-Laufzeit (inklusive Union-Ausrichtung).
    assert c.sizeof(c.c_void_p)==8
    class Input(c.Structure):
        _fields_ = [('kind',c.c_uint),('padding',c.c_uint),('vk',c.c_ushort),
                    ('scan',c.c_ushort),('flags',c.c_uint),('rest',c.c_byte*24)]
    def wait():
        end = clock()+8
        while True:
            r.update()
            if a.s and not a.pending_loads:
                return
            assert clock()<end,a.note.get()
            sleep(.005)
    def send(key,ctrl=False):
        wait()
        assert hwnd and u.GetForegroundWindow()==hwnd and r.focus_get(), 'Testfenster nicht aktiv'
        assert not any(u.GetAsyncKeyState(k)&32768 for k in (16,17,18,91,92))
        def event(vk,up):
            flags = (1 if 33<=vk<=40 else 0) | (2 if up else 0)
            return Input(1,0,vk,u.MapVirtualKeyW(vk,0),flags)
        codes = [17,key] if ctrl else [key]
        events = [event(k,False) for k in codes]+[event(k,True) for k in reversed(codes)]
        n = len(events)
        assert u.SendInput(n,(Input*n)(*events),c.sizeof(Input))==n
        sleep(.05)
        wait()
    wait()
    r.lift()
    r.focus_force()
    end = clock()+3
    while u.GetForegroundWindow()!=hwnd and clock()<end:
        r.update()
        sleep(.025)
    wait()
    def check(vk,index,ctrl=False,unchanged=False):
        seq = a.seq
        send(vk,ctrl)
        assert a.i==index and a.seq==seq+(0 if unchanged else 1),(vk,ctrl,a.i,a.seq-seq)
    print('Windows SendInput, Num-Lock',u.GetKeyState(144)&1)
    for widget in (r,a.cv,a.rows[1],a.workspace):
        widget.focus_set()
        wait()
        assert r.focus_get()==widget
        check(39,1)
        check(40,2)
        check(38,1)
        check(37,0)
        check(40,10,True)
        check(38,0,True)
        check(35,14)
        check(36,0)
        print('OK',widget)
    check(39,1)
    for ctrl in (False,True):
        for vk in (33,34):
            check(vk,1,ctrl,True)
    a.entry.focus_set()
    a.entry.delete(0,'end')
    wait()
    send(49)
    send(48)
    assert a.entry.get()=='10'
    for vk in (35,36,37,38,39,40):
        check(vk,1,unchanged=True)
    for vk in (38,40,83):
        check(vk,1,True,True)
    assert not a.panel
    check(13,9)
    assert r.focus_get()==a.cv
    a.edit(b.drehen,90)
    send(83,True)
    assert a.panel and a.panel.indices()=={9}
    for vk in (35,36,37,38,39,40):
        check(vk,9,unchanged=True)
    check(40,9,True,True)
    send(27)
    assert not a.panel
    check(38,8)
    print('Bild auf/ab ohne Sprung, Eingabefeld, Direktsprung und Dialog OK')


def speicherprobe(a):
    """T003 und Tastaturführung im echten Fenster mit fünf privaten Mustern."""
    from unittest.mock import patch
    from kern.modell import Status, Fehler
    from kern import dateizugriff as dz
    from PIL import Image
    r = a.r
    errors = []
    r.report_callback_exception = lambda t,v,tb:errors.append(v)
    def wait():
        end = clock()+12
        while True:
            r.update()
            assert not errors,errors
            if a.s and not a.busy and not a.job and not a.pending_loads:
                return
            assert clock()<end,a.note.get()
            sleep(.005)
    def key(k):
        r.focus_get().event_generate('<'+k+'>')
        wait()
    def choose(mode='kopie'):
        panel = a.panel
        panel.ziel.set(mode)
        panel.refresh()
        panel.start.invoke()
        wait()
        assert panel.ergebnis,panel.hinweis.get()
        return [e.status for e in panel.results]
    wait()
    a.cv.focus_force()
    wait()
    for k,i in [('Down',1),('Up',0),('End',4),('Home',0),('Right',1),('Left',0),
                ('Control-Down',4),('Control-Up',0)]:
        key(k)
        assert a.i==i,(k,a.i)
    a.entry.focus_force()
    a.entry.delete(0,'end')
    a.entry.insert(0,'3')
    wait()
    seq = a.seq
    for k in ('Home','Left','Right','Prior','Next','End','Control-s'):
        key(k)
    assert a.seq==seq and not a.panel and a.entry.get()=='3'
    key('Return')
    assert a.i==2 and a.seq==seq+1
    for k,angle in [('r',270),('l',0),('u',180),('0',0)]:
        key(k)
        assert a.s.plan.winkel==angle
    print('Navigation, Fokus, Drehtasten OK')
    originals = [p.read_bytes() for p in a.files]
    for i in (1,2,3,0):
        a.go(i)
        wait()
        if i in (1,3):
            a.edit(b.drehen,90)
        if i in (0,2,3):
            a.edit(b.zuschnitt,(281,237,5719,3763) if i==0 else (50,90,541,515))
    wait()
    assert len(a.marks)==4 and sum('•' in row.cget('text') for row in a.rows)==4
    assert a.offen.get().startswith('4')
    a.cv.focus_force()
    wait()
    key('Control-s')
    assert a.panel.indices()==set(a.marks) and a.panel.start.instate(['disabled'])
    a.panel.cancel.invoke()
    wait()
    assert [p.read_bytes() for p in a.files]==originals
    a.workspace.invoke()
    a.panel.umfang.set('Aktuell')
    a.panel.refresh()
    assert a.panel.indices()=={0}
    wait()
    assert choose()==[Status.ERFOLG] and len(a.marks)==4
    a.panel.close()
    a.workspace.invoke()
    wait()
    p = a.panel
    assert len(p.table.get_children())==4
    for row in ('1','3'):
        x,y,w,h = p.table.bbox(row)
        p.table.event_generate('<Button-1>',x=x+8,y=y+h//2)
    assert p.indices()=={1,3}
    p.ziel.set('kopie')
    p.refresh()
    wait()
    sleep(.2)
    r.update()

    assert choose()==[Status.ERFOLG]*2
    assert len(list(a.files[0].parent.glob('Kopie-*.png')))==3
    assert [p.read_bytes() for p in a.files]==originals
    a.panel.close()
    a.workspace.invoke()
    wait()
    original_save = dz.speichern
    from threading import Event
    started = Event()
    def abort(*args,**kw):
        started.set()
        if not a.stop.wait(4):
            raise AssertionError('Kein UI-Abbruch')
        return original_save(*args,**kw)
    def click_abort():
        if not started.is_set():
            r.after(5,click_abort)
            return
        assert a.busy
        a.panel.cancel.invoke()
    r.after(5,click_abort)
    with patch.object(dz,'speichern',side_effect=abort):
        assert choose()==[Status.ERFOLG]+[Status.OFFEN]*3
    assert a.progress['value']==1 and len(list(a.files[0].parent.glob('Kopie-*.png')))==4
    a.panel.close()
    a.workspace.invoke()
    wait()
    def fail(source,*args,**kw):
        if source.pfad==a.files[1]:
            raise Fehler('Lokaler Testfehler')
        return original_save(source,*args,**kw)
    with patch.object(dz,'speichern',side_effect=fail):
        assert choose().count(Status.FEHLER)==1
    assert len(list(a.files[0].parent.glob('Kopie-*.png')))==7
    a.panel.close()
    a.workspace.invoke()
    wait()
    with patch('tkinter.messagebox.askyesno',return_value=False):
        a.panel.ziel.set('original')
        a.panel.refresh()
        a.panel.start.invoke()
        assert not a.busy and [p.read_bytes() for p in a.files]==originals
    with patch('tkinter.messagebox.askyesno',return_value=True):
        assert choose('original')==[Status.ERFOLG]*4
    assert len(a.panel.table.get_children())==4
    assert not a.marks and a.offen.get()=='Keine Änderungen'
    assert [i for i,p in enumerate(a.files) if p.read_bytes()!=originals[i]]==[0,1,2,3]
    assert a.im.size==(5438,3526) and not a.s.vorher
    assert not any('•' in row.cget('text') for row in a.rows)
    a.panel.close()
    print('T003: 1/2/4, Kopien, Abbruch, Teilfehler, Überschreiben, Bereinigung OK')


def einstellungen(a,uebernehmen):
    from .einstellungen import Einstellungen
    def bedienen():
        dialog = next(w for w in a.r.winfo_children() if isinstance(w,Einstellungen))
        dialog.quality.set(87 if uebernehmen else 54)
        dialog.order.current(1 if uebernehmen else 0)
        dialog.pages.invoke()
        dialog.tips.invoke()
        if uebernehmen:
            dialog.ok()
        else:
            dialog.cancel()
    a.r.after(100,bedienen)
    a.settings()


def funktionen(a):
    from tkinter import messagebox
    from unittest.mock import patch
    from PIL import Image,ImageChops
    import json
    r = a.r
    errors = []
    r.report_callback_exception = lambda t,v,tb:errors.append(v)
    def wait():
        end = clock()+10
        while True:
            r.update()
            assert not errors,errors
            if a.s and not a.pending_loads and not a.job:
                return
            assert clock()<end,a.note.get()
            sleep(.004)
    wait()
    assert r.state()=='zoomed'
    assert a.values['Auflösung'].get()=='300 dpi'
    assert a.values['Dateigröße'].get().replace('.','')==f'{a.files[0].stat().st_size} B'
    assert a.values['Format'].get()=='PNG'
    # Blatt 10 liegt außerhalb der ersten fünf sichtbaren Miniaturen.
    with Image.open(a.files[9]) as im:
        clean = im.copy()
    clean.info.clear()
    clean.save(a.files[9])
    a.go(1)
    wait()
    path = a.files[1]
    source = path.read_bytes()
    assert [p.stem for p in a.files[:3]]==['Blatt-1','Blatt-2','Blatt-3']
    a.edit(b.drehen,90)
    a.zoom(1/a.z)
    def drag(x,y,u,v):
        for event,i,j in [('<Button-1>',x,y),('<B1-Motion>',u,v),('<ButtonRelease-1>',u,v)]:
            a.cv.event_generate(event,x=a.x+i,y=a.y+j)
        wait()
    drag(100,200,400,500)
    assert b.transformiere(a.s.plan,a.s.groesse)[1]==(100,200,400,500)
    drag(200,300,230,340)
    assert b.transformiere(a.s.plan,a.s.groesse)[1]==(130,240,430,540)
    active = a.s
    for _ in range(3):
        a.undo.invoke()
        wait()
    assert not a.s.geaendert and not a.marks
    for _ in range(3):
        a.redo.invoke()
        wait()
    assert a.s.plan==active.plan
    assert a.values['Bildgröße'].get()=='600 × 900 px'
    current = a.s
    with Image.open(path) as im:
        expected = im.transpose(Image.Transpose.ROTATE_90).crop((130,240,430,540))
        for mode in ('Original','Vorschau')*5:
            a.modes[mode].invoke()
            wait()
            ref = im if mode=='Original' else expected
            assert a.s==current and ref.size==a.im.size
            assert not ImageChops.difference(a.im,ref).getbbox()
            assert a.values['Drehung'].get()==('0°' if mode=='Original' else '90°')
    a.modes['Rahmen'].invoke()
    wait()
    a.reset.invoke()
    wait()
    assert a.s.plan.box==active.plan.box and a.s.plan.winkel==0
    a.clear.invoke()
    wait()
    assert not a.s.geaendert
    a.cv.focus_force()
    for key in ('z','y','z'):
        wait()
        r.event_generate('<Control-'+key+'>')
        wait()
        assert bool(a.s.plan.box)==(key=='z')
    assert path.read_bytes()==source
    print('T007/T009/T014/T019: Drehung, Innenzug, Verlauf, Reset und 10 Ansichtswechsel OK')
    einstellungen(a,True)
    wait()
    assert a.quality==87 and not a.natural and not a.tips and not a.side.winfo_manager()
    assert [p.stem for p in a.files[:3]]==['Blatt-1','Blatt-10','Blatt-2']
    assert a.files[a.i]==path and set(a.marks)=={2}
    saved = a.config.read_bytes()
    einstellungen(a,False)
    wait()
    assert a.config.read_bytes()==saved and a.quality==87 and not a.natural
    assert not json.loads(saved)['pages']
    a.toggle()
    wait()
    assert '•' in a.rows[2].cget('text')
    before = a.s
    with patch.object(messagebox,'askyesnocancel',side_effect=[None,None,True,True]):
        a.close()
        a.switch()
        assert a.s==before and a.files[a.i]==path
        for action in (a.close,a.switch):
            action()
            assert a.panel and a.panel.indices()=={2}
            a.panel.close()
            assert a.s==before
    print('T008/T017/T028: Sortierung, Markierung, Schutz und Einstellungsdialog OK')
    # Unberührtes synthetisches Blatt ohne Auflösungsmetadaten.
    a.go(1)
    wait()
    assert a.values['Auflösung'].get()=='Keine Angabe'
    assert a.values['Bildgröße'].get()=='900 × 600 px'
    assert a.values['Format'].get()=='PNG'
    print('T018: Quelldaten, Abmessungen, Dateigröße und fehlende Auflösung OK')
    a.zoom(1/a.z)
    for x,y,u,v in [(80,90,420,360),(420,360,80,90),(420,90,80,360),(80,360,420,90)]:
        drag(x,y,u,v)
        assert a.s.plan.box==(80,90,420,360)
        drag(240,190,-10,-15)
        assert a.s.plan.box==(0,0,340,270)
        a.clear.invoke()
    a.edit(b.zuschnitt,(80,90,420,360))
    for angle in (90,180,270):
        a.edit(b.drehen,angle)
        a.reset.invoke()
        wait()
        assert a.s.plan==b.Plan(0,(80,90,420,360))
    print('T014/T007: vier Zugrichtungen, Randbegrenzung und drei Reset-Winkel OK')


def rest():
    from .app import Platz, monitors, muster, fenster, messagebox
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    import json
    with TemporaryDirectory(prefix='pag053-') as tmp:
        base = Path(tmp)
        cfg = base/'test.json'
        other = base/'Serie-B'
        other.mkdir()
        files = [base/f'Blatt-{i}.png' for i in range(5)]
        for i,p in enumerate(files):
            muster(p,i)
            muster(other/p.name,i+5)
        for phase in range(4):
            r,k = fenster()
            a = Platz(r,k,files,cfg)
            def wait():
                end = clock()+5
                while a.job or not a.s:
                    r.update()
                    sleep(.003)
                    assert clock()<end,a.note.get()
                r.update()
            try:
                wait()
                print('Start',k,a.normal,r.state(),a.quality,monitors())
                assert r.state()=='zoomed'
                if phase:
                    assert a.quality==87 and not a.marks and not a.natural and not a.tips and not a.side.winfo_manager()
                    if phase<3:
                        assert (r.winfo_rootx()<0)==(normal[2]<0)
                    r.state('normal')
                    r.update()
                    print('Wiederhergestellt',a.normal)
                    if phase==3:
                        assert r.winfo_rootx()>=0 and a.normal[:2]==normal[:2]
                        return
                    assert a.normal==normal,(a.normal,normal)
                    r.state('zoomed')
                    r.update()
                    a.persist()
                    if phase==2:
                        data = json.loads(cfg.read_text())
                        data.update(normal=[960,730,-99000,40],monitor=[-98000,40],maximized=False)
                        cfg.write_text(json.dumps(data))
                    continue
                r.state('normal')
                r.update()
                a.edit(b.zuschnitt,(2,4,816,569))
                for size in ('640x420','1024x768','1260x840'):
                    r.geometry(size+'+10+10')
                    r.update()
                    cut = []
                    def check(w):
                        for child in w.winfo_children():
                            if child==a.cv or not child.winfo_manager():
                                continue
                            if not child.winfo_ismapped() or child.winfo_width()<child.winfo_reqwidth()-2 or child.winfo_height()<child.winfo_reqheight()-2:
                                if not child.winfo_children():
                                    cut.append((str(child),child.winfo_width(),child.winfo_reqwidth(),child.winfo_height(),child.winfo_reqheight()))
                            check(child)
                    wait()
                    check(r)
                    print('Layout',k,size,r.geometry(),a.cv.winfo_height(),'cut',cut[:4])
                    assert not cut and a.s.plan.box==(2,4,816,569)
                for l,t,right,bottom in reversed(monitors()):
                    r.geometry(f'960x730+{l+50}+{t+40}')
                    r.update()
                    print('Monitor',a.normal)
                    assert l<=r.winfo_rootx()<right
                with patch.object(Path,'iterdir',return_value=iter(())):
                    a.switch()
                    assert a.folder==0 and 'Keine Musterbilder' in a.note.get()
                with patch.object(Path,'iterdir',side_effect=PermissionError('Zugriff gesperrt')):
                    a.switch()
                    assert a.folder==0 and 'gesperrt' in a.note.get()
                a.go(1)
                wait()
                a.edit(b.drehen,270)
                history = [a.s.plan]
                for box in ((10,20,500,700),(20,30,510,710)):
                    a.edit(b.zuschnitt,box)
                    history.append(a.s.plan)
                for expected in [history[1],history[0],b.Plan()]:
                    a.edit(b.zurueck)
                    wait()
                    assert a.s.plan==expected
                for expected in history:
                    a.edit(b.wiederholen)
                    wait()
                    assert a.s.plan==expected
                old = a.s
                with patch.object(messagebox,'askyesnocancel',side_effect=[None,False]):
                    a.switch()
                    assert a.s==old and len(a.marks)==2
                    a.switch()
                    wait()
                    assert a.s.quelle.pfad.parent==other and not a.marks
                (other/files[1].name).write_bytes(b'defekt')
                a.go(1)
                end = clock()+5
                while a.pending_loads:
                    r.update()
                    assert clock()<end
                assert not a.s and files[1].name in a.note.get()
                a.switch()
                wait()
                assert not a.s.geaendert and not a.s.vorher
                einstellungen(a,True)
                einstellungen(a,False)
                assert a.quality==87
                normal = a.normal
                r.iconify()
                r.update()
                a.persist()
                print('Q11',cfg.read_text())
            finally:
                a.pool.shutdown(cancel_futures=True)
                r.destroy()
        raise AssertionError('Maximierung fehlt')


def paket(build=False, nur_test=False):
    """Zwei unabh?ngige Arbeits- und Cacheverzeichnisse, nur zweites Paket bleibt."""
    import sys
    import subprocess
    import os
    import hashlib
    import shutil
    from tempfile import TemporaryDirectory
    from importlib.metadata import version
    here = Path(__file__).resolve().parent
    target = here.parent/'build'/'PAG-05.3'
    entry = """import sys
from pag04.app import start
from pag04.messung import run
if '--probe' in sys.argv:
    start(lambda a:run(a,kurz=True),anzahl=25)
else:
    start()
"""
    if not build:
        subprocess.run([sys.executable,'-B','-c',entry,'--probe'],check=True)
        return
    if Path(sys.prefix).resolve()!=here.parent/'.venv-pagina-build' or sys.version_info[:3]!=(3,15,2):
        raise RuntimeError('Separate Buildumgebung Python 3.15.2 erforderlich')
    if not nur_test and target.exists():
        raise FileExistsError(target)
    def digest(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    wheels = Path(sys.prefix)/'wheels'
    for line in (here/'build.lock').read_text().splitlines():
        spec,h = line.split(' --hash=sha256:')
        name,v = spec.split('==')
        if version(name)!=v or not any(digest(p)==h for p in wheels.glob(f'{name}-{v}-*.whl')):
            raise RuntimeError(name)
    env = dict(os.environ,PYTHONHASHSEED='0',SOURCE_DATE_EPOCH='1797292800')
    first = None
    for i in (1,2):
        with TemporaryDirectory(prefix='pag054-') as tmp:
            base = Path(tmp)
            stub = base/'probe.py'
            stub.write_text(entry,encoding='utf8')
            env['PYINSTALLER_CONFIG_DIR'] = str(base/'cache')
            cmd = [sys.executable,'-B','-m','PyInstaller','--onedir','--noupx','--log-level','ERROR',
                   '--name','Pagina','--paths',str(here.parent)]
            for name in ('pfade.properties','LICENSE.txt','FEATHER-MIT.txt'):
                cmd.extend(['--add-data',f'{here/name}:pag04'])
            from .hilfe import BUECHER
            for titel in BUECHER:
                pdf = here.parents[2]/'wissen'/('Pagina_'+titel.replace(' ', '_')+'.pdf')
                cmd.extend(['--add-data',str(pdf)+':wissen'])
            for asset in ('pagina_icon.ico','pagina_splash.png'):
                cmd.extend(['--add-data',str(here.parent/'assets'/asset)+':assets'])
            subprocess.run(cmd+[str(stub)],cwd=tmp,env=env,check=True)
            out = base/'dist'/'Pagina'
            exe = out/'Pagina.exe'
            bat = out/'Test-Launcher.bat'
            bat.write_text('@echo off\ncd /d "%~dp0" || exit /b 1\n'
                           'if not exist "Pagina.exe" exit /b 2\n'
                           'start "" /b /wait ".\\Pagina.exe" --probe\nexit /b %errorlevel%\n',encoding='ascii')
            manifest = {p.relative_to(out):digest(p) for p in out.rglob('*') if p.is_file()}
            print('Build',i,len(manifest),digest(exe),flush=True)
            if first is not None:
                print('Differenzen',[str(k) for k in first.keys()|manifest.keys()
                                     if first.get(k)!=manifest.get(k)][:10])
                assert manifest==first, 'Paketabweichung'
            first = manifest
            foreign = base/'Fremder Ordner'
            foreign.mkdir()
            for invocation in ([str(exe),'--probe'],['cmd.exe','/d','/c',str(bat),'--probe']):
                subprocess.run(invocation,cwd=foreign,check=True,timeout=100)
                assert not list(foreign.iterdir())
            if i==2 and not nur_test:
                shutil.copytree(out,target)
                assert all(digest(target/p)==h for p,h in manifest.items())
                subprocess.run([str(target/'Pagina.exe'),'--probe'],cwd=foreign,check=True,timeout=100)


if __name__=='__main__':
    import sys
    if '--pakettest' in sys.argv:
        paket(build=True,nur_test=True)
    elif '--vorprobe' in sys.argv or '--paket' in sys.argv:
        paket('--paket' in sys.argv)
    elif '--arbeitsplatz' in sys.argv:
        start(arbeitsplatz,anzahl=25)
    elif '--tastatur' in sys.argv:
        start(tastatur,anzahl=15)
    elif '--speichern' in sys.argv:
        start(speicherprobe,anzahl=5)
    elif '--funktionen' in sys.argv:
        start(funktionen,anzahl=10)
    elif '--rest' in sys.argv:
        rest()
    elif '--last' in sys.argv or len(sys.argv)==1:
        start(run)
    else:
        raise SystemExit('Unbekannter Prüfaufruf')
