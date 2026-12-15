"""PAG-05 – python -B -m pag04.abschluss. Nur private Musterdaten."""
import ctypes as c
from ctypes.wintypes import RECT
from hashlib import sha256
from pathlib import Path
import runpy
import shutil
import tempfile
from time import perf_counter, sleep
from tkinter import ttk, filedialog, messagebox
from unittest.mock import patch

from PIL import Image
from .app import Platz
from .basis import fenster, muster
from .messung import capture


def inventar(folder):
    return {p.name:(p.stat().st_mtime_ns,sha256(p.read_bytes()).digest())
            for p in folder.iterdir() if p.is_file()}


def widgets(parent):
    for w in parent.winfo_children():
        yield w
        yield from widgets(w)


def ablauf(root, app, folder, alt):
    """Eingaben zählen, native Systemdialoge durch definierte Antworten ersetzen."""
    errors = []
    root.report_callback_exception = lambda t,v,tb:errors.append(v)
    def wait():
        end = perf_counter()+10
        while True:
            root.update()
            assert not errors,errors
            if alt or (app.s and not app.pending_loads and not app.job):
                return
            assert perf_counter()<end
            sleep(.002)

    def index():
        return app.current_index if alt else app.i

    def stand():
        if alt:
            p = app.image_files[index()]
            return app.rotation_map.get(p), app.crop_map.get(p)
        return app.s.plan.winkel, app.s.plan.box

    def button(hint):
        return next(w for w in widgets(root) if getattr(w,'tipp','').startswith(hint))

    actions = []
    def click(w):
        actions.append('Klick')
        w.invoke()
        wait()

    def drag(x,y,u,v):
        actions.append('Zug')
        for ev,i,j in [('Button-1',x,y),('B1-Motion',u,v),('ButtonRelease-1',u,v)]:
            canvas.event_generate('<'+ev+'>',x=i,y=j)
        wait()

    wait()
    canvas = app.canvas if alt else app.cv
    entry = app.entry_goto if alt else app.entry
    right = app.btn_next if alt else button('Nächstes Bild')
    left = app.btn_prev if alt else button('Vorheriges Bild')
    rotate = app.btn_rotate_left if alt else button('90° nach links')
    save = app.btn_save if alt else app.workspace
    initial = inventar(folder)
    if alt:
        with patch.object(filedialog,'askdirectory',return_value=''):
            click(app.btn_open_folder)
            assert not app.image_files
        with patch.object(filedialog,'askdirectory',return_value=str(folder)):
            click(app.btn_open_folder)
        files = list(map(Path,app.image_files))
    else:
        click(button('Zwischen den beiden'))
        files = app.files
    assert len(files)==10 and index()==0
    print('Ordnerbefehle',len(actions),'Dialogantworten',2 if alt else 0)
    actions.clear()
    begin = perf_counter()
    for _ in range(5):
        click(right)
    assert index()==5
    entry.focus_force()
    wait()
    actions.append('Fokus')
    for key in ('Home','Shift-End','KeyPress-9','Return'):
        actions.append('Taste')
        if key=='Return':
            assert entry.get()=='9',entry.get()
        entry.event_generate('<'+key+'>')
        wait()
    assert index()==8 and files[8].name=='Blatt-09.png'
    click(rotate)
    x,y = canvas.winfo_width()//2,canvas.winfo_height()//2
    drag(x-120,y-100,x+120,y+100)
    start = stand()
    drag(x,y,x+25,y+30)
    moved = stand()
    assert start[0]==moved[0]==90 and moved[1] and moved[1]!=start[1],(start,moved)
    click(left)
    assert index()==7
    click(right)
    assert index()==8 and stand()==moved
    with patch.object(messagebox,'askyesno',return_value=False) as confirm:
        click(save)
        if alt:
            confirm.assert_called_once()
            actions.append('Dialogantwort')
        else:
            assert app.panel.indices()=={8}
            click(app.panel.cancel)
    elapsed = (perf_counter()-begin)*1000
    assert stand()==moved and initial==inventar(folder)
    print('Alt' if alt else 'Neu',round(elapsed,1),'ms ab Blättern',
          {k:actions.count(k) for k in sorted(set(actions))},'unverändert')


def farben(root,a):
    root.state('normal')
    root.geometry('800x620+30+30')
    root.update()
    buttons = [w for w in widgets(root) if isinstance(w,ttk.Button)]
    for w in buttons+[a.entry]:
        assert w.winfo_ismapped() and w.winfo_width()>=w.winfo_reqwidth()-2,w
        x,y = w.winfo_rootx(),w.winfo_rooty()
        for dx in (2,w.winfo_width()-3):
            for dy in (2,w.winfo_height()-3):
                assert root.winfo_containing(x+dx,y+dy)==w,(w,x,y)
    print('T024 erreichbar',len(buttons),'Schaltflächen und Direktsprung')
    cv = a.cv
    hwnd = c.windll.user32.GetParent(root.winfo_id())
    rect = RECT()
    assert c.windll.user32.GetWindowRect(hwnd,c.byref(rect))
    for tone in (255,0):
        a.im = Image.new('RGB',a.s.groesse,(tone,)*3)
        a.fit()
        root.update()
        shot = capture(hwnd)
        ox,oy = cv.winfo_rootx()-rect.left,cv.winfo_rooty()-rect.top
        def pixel(x,y):
            return shot.getpixel((ox+x,oy+y))
        assert pixel(3,3)==(40,44,45),pixel(3,3)
        assert len(a.handles)==8
        for x,y in a.handles.values():
            assert pixel(x,y)==(255,220,131),pixel(x,y)
            assert pixel(x-5,y)==(20,36,30),pixel(x-5,y)
        x,y = a.handles[0,0]
        assert pixel(x+12,y)==(255,204,89),pixel(x+12,y)
        assert pixel(x+12,y+1)==(0,0,0)
        assert pixel(x+12,y+5)==(tone,)*3
        assert shot.getpixel((90,17))==(16,75,52)
        assert (250,246,234) in shot.crop((12,45,650,80)).get_flattened_data()
        print('T025',tone,'Fläche, Rahmen, Kontur, acht Griffe und Suite-Farben OK')


def navigation(root,a):
    """Ergänzende Praxisfälle T012/T016/T038 mit 23 synthetischen Seiten."""
    def settle():
        end = perf_counter()+8
        while not a.s or a.pending_loads:
            root.update()
            assert perf_counter()<end
            sleep(.002)
        root.update()

    def command(prefix):
        next(w for w in widgets(root) if getattr(w,'tipp','').startswith(prefix)).invoke()
        settle()

    a.switch()
    settle()
    assert len(a.files)==23
    steps = [a.i+1]
    for action in ('Zehn Bilder vor',)*3+('Zehn Bilder zurück',):
        command(action)
        steps.append(a.i+1)
    a.cv.focus_force()
    settle()
    for key in ('End','Home'):
        a.cv.event_generate('<'+key+'>')
        settle()
        steps.append(a.i+1)
    for value in ('0','24','17'):
        a.entry.delete(0,'end')
        a.entry.insert(0,value)
        a.entry.focus_force()
        settle()
        a.entry.event_generate('<Return>')
        settle()
        if value!='17':
            assert a.i==0 and '23' in a.note.get()
    steps.append(a.i+1)
    for key in ('Right','Left'):
        a.cv.event_generate('<'+key+'>')
        settle()
        steps.append(a.i+1)
    assert steps==[1,11,21,23,13,23,1,17,18,17],steps
    z = a.z
    command('Vergrößern')
    assert a.z>z and a.pc.get()==f'{a.z:.1%}'
    command('Verkleinern')
    assert abs(a.z-z)<1e-8
    a.cv.event_generate('<Control-MouseWheel>',delta=120,x=100,y=100)
    settle()
    assert a.z>z and a.pc.get()==f'{a.z:.1%}'
    # Kontrollfehler: Eine Antwort wird mit dem Stand einer anderen Datei geliefert.
    old = a.load
    wrong = a.s
    def vertauscht(*args):
        _,im,meta = old(*args)
        return wrong,im,meta
    with patch.object(a,'load',vertauscht):
        a.go(0)
        end = perf_counter()+6
        while a.pending_loads:
            root.update()
            assert perf_counter()<end
        assert a.s is None and 'veraltet' in a.note.get()
    a.go(0)
    settle()
    assert a.s.quelle.pfad==a.files[0]
    print('T012/T016/T038 OK',steps,'vertauschte Antwort erkannt')


def sperrprobe(r,a):
    """Erzwinge Konkurrenz direkt vor der Prüfung des eingetroffenen Stands."""
    from threading import Event
    ready = Event()
    def hold():
        with a.core._lock:
            ready.set()
            sleep(.25)
    original = a.load
    def load(*args):
        result = original(*args)
        a.pool.submit(hold)
        assert ready.wait(2)
        return result
    times = []
    def tick():
        times.append(perf_counter())
        r.after(10,tick)
    with patch.object(a,'load',load):
        a.go(1)
        tick()
        end = perf_counter()+.65
        while perf_counter()<end:
            r.update()
            sleep(.001)
        assert a.s and a.s.quelle.pfad==a.files[1]
        ms = 1000*max(y-x for x,y in zip(times,times[1:]))
        print('Sperrprobe 250 ms, größte Lücke',round(ms,1),'ms')
        assert ms<=150


def main():
    with tempfile.TemporaryDirectory(prefix='pag054-') as tmp:
        base = Path(tmp)
        folder = base/'Serie-B'
        folder.mkdir()
        for i in range(10):
            muster(folder/f'Blatt-{i+1:02}.png',i)
        (folder/'Fremd.txt').write_text('Probe')
        (folder/'Unterordner').mkdir()
        muster(folder/'Unterordner'/'Blatt-11.png',10)
        old = base/'vo_bildtool.py'
        shutil.copyfile(Path(__file__).resolve().parents[1]/old.name,old)
        legacy = runpy.run_path(str(old))
        assert legacy['APP_VERSION']=='1.0.0'
        r,_ = fenster()
        try:
            ablauf(r,legacy['VOBildTool'](r),folder,True)
        finally:
            r.destroy()
        for i in range(23):
            muster(base/f'Blatt-{i+1:02}.png',i)
        r,k = fenster()
        a = Platz(r,k,[base/'Blatt-01.png'])
        try:
            ablauf(r,a,folder,False)
            farben(r,a)
            with patch.object(messagebox,'askyesnocancel',return_value=False):
                navigation(r,a)
            sperrprobe(r,a)
        finally:
            a.pool.shutdown(cancel_futures=True)
            r.destroy()


if __name__=='__main__':
    main()
