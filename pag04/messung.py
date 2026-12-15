"""python -B -m pag04.messung · ausschließlich temporäre Testdaten."""
import ctypes as c
from time import perf_counter as clock, sleep
from pathlib import Path
from PIL import ImageGrab
from .app import start,b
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
    for n in (20,30,40):
        for name in PFADE:
            for color in ('#104B34','#747c77','#006b45'):
                icon = symbol(name,n,color)
                pts = [(x,y) for x in range(n) for y in range(n) if not icon.transparency_get(x,y)]
                assert pts and icon.width()==icon.height()==n
                if any(min(x,y)==0 or max(x,y)==n-1 for x,y in pts):
                    print('Rand',n,name,color)
                assert any(icon.get(x,y)==tuple(bytes.fromhex(color[1:])) for x,y in pts)
    print('M01 54 Varianten',r.winfo_reqwidth(),r.winfo_reqheight(),flush=True)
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
    if not kurz:
        shot.save(Path(__file__).with_name('Arbeitsplatz.png'))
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
        assert len(PFADE)==len(a.icons)==6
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
        print('PAG043 OK',Path.cwd(),flush=True)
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
    order = []
    def delayed(i,m,*args):
        if i==200:
            sleep(.4)
        result = old(i,m,*args)
        order.append(i)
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
        wait(lambda:True)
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
    a.export()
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


def rest():
    from .app import Platz, monitors, muster, fenster, messagebox, simpledialog
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    import json
    with TemporaryDirectory(prefix='pag042-') as tmp:
        base = Path(tmp)
        cfg = base/'test.json'
        other = base/'Serie-B'
        other.mkdir()
        files = [base/f'Blatt-{i}.png' for i in range(5)]
        for i,p in enumerate(files):
            muster(p,i)
            muster(other/p.name,i+5)
        for k in (1.5,2,1,1,1):
            r,_ = fenster()
            r.tk.call('tk','scaling',k*96/72)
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
                if cfg.exists():
                    assert a.quality==87 and not a.marks
                    if r.state()=='zoomed':
                        r.state('normal')
                        r.update()
                        print('Wiederhergestellt',a.normal)
                        assert a.normal==normal
                        data = json.loads(cfg.read_text())
                        data.update(normal=[960,730,-1870,40],maximized=False)
                        cfg.write_text(json.dumps(data))
                        with patch('pag04.app.monitors',return_value=[(0,0,1920,1032)]):
                            a.restore()
                            r.update()
                            assert 0<=r.winfo_rootx()<960
                            print('Monitorverlust simuliert',a.normal)
                        return
                    assert a.normal==normal
                    r.state('zoomed')
                    r.update()
                    a.persist()
                    continue
                a.edit(b.zuschnitt,(2,4,816,569))
                for size in ('640x420','1024x768','1260x840'):
                    r.geometry(size+'+10+10')
                    r.update()
                    cut = []
                    def check(w):
                        for child in w.winfo_children():
                            if child==a.cv:
                                continue
                            if not child.winfo_ismapped() or child.winfo_width()<child.winfo_reqwidth()-2 or child.winfo_height()<child.winfo_reqheight()-2:
                                if not child.winfo_children():
                                    cut.append((str(child),child.winfo_width(),child.winfo_reqwidth(),child.winfo_height(),child.winfo_reqheight()))
                            check(child)
                    check(r)
                    print('Layout',k,size,r.geometry(),a.cv.winfo_height(),'cut',cut[:4])
                    assert not cut and a.s.plan.box==(2,4,816,569)
                if k!=1:
                    continue
                for l,t,right,bottom in monitors():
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
                with patch.object(messagebox,'askyesno',side_effect=[False,True]):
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
                with patch.object(simpledialog,'askinteger',side_effect=[87,None]):
                    a.settings()
                    a.settings()
                assert a.quality==87
                normal = a.normal
                a.persist()
                print('Q11',cfg.read_text())
            finally:
                a.pool.shutdown(cancel_futures=True)
                r.destroy()
        raise AssertionError('Maximierung fehlt')


def paket(build=False):
    """Zwei unabh?ngige Arbeits- und Cacheverzeichnisse, nur zweites Paket bleibt."""
    import sys
    import subprocess
    import os
    import hashlib
    import shutil
    from tempfile import TemporaryDirectory
    from importlib.metadata import version
    here = Path(__file__).resolve().parent
    target = here.parent/'build'/'PAG-04.3'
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
    if target.exists():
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
        with TemporaryDirectory(prefix='pag043-') as tmp:
            base = Path(tmp)
            stub = base/'probe.py'
            stub.write_text(entry,encoding='utf8')
            env['PYINSTALLER_CONFIG_DIR'] = str(base/'cache')
            cmd = [sys.executable,'-B','-m','PyInstaller','--onedir','--noupx','--log-level','ERROR',
                   '--name','Pagina','--paths',str(here.parent)]
            for name in ('pfade.properties','LICENSE.txt','FEATHER-MIT.txt'):
                cmd.extend(['--add-data',f'{here/name}:pag04'])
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
            first = manifest
            foreign = base/'Fremder Ordner'
            foreign.mkdir()
            for invocation in ([str(exe),'--probe'],['cmd.exe','/d','/c',str(bat),'--probe']):
                subprocess.run(invocation,cwd=foreign,check=True,timeout=100)
                assert not list(foreign.iterdir())
            if i==2:
                shutil.copytree(out,target)
                assert all(digest(target/p)==h for p,h in manifest.items())
                subprocess.run([str(target/'Pagina.exe'),'--probe'],cwd=foreign,check=True,timeout=100)


if __name__=='__main__':
    import sys
    if '--vorprobe' in sys.argv or '--paket' in sys.argv:
        paket('--paket' in sys.argv)
    elif '--rest' in sys.argv:
        rest()
    else:
        start(run)
