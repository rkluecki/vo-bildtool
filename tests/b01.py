"""PAG-03.2. Only random, private synthetic NTFS test directories."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager, ExitStack
from pathlib import Path
import hashlib, io, json, msvcrt, os, platform, subprocess, sys, tempfile, traceback
import PIL
from PIL import Image

BASE = Path(__file__).resolve().parent
K = c.WinDLL("kernel32", use_last_error=True)
K.CreateFileW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
K.CreateFileW.restype = w.HANDLE
K.SetFileInformationByHandle.argtypes = [w.HANDLE,c.c_int,c.c_void_p,w.DWORD]
K.ReplaceFileW.argtypes = [w.LPCWSTR,w.LPCWSTR,w.LPCWSTR,w.DWORD,c.c_void_p,c.c_void_p]

def ntfs():
    vol, fs = c.create_unicode_buffer(512), c.create_unicode_buffer(64)
    assert K.GetVolumePathNameW(str(BASE),vol,len(vol)) and K.GetDriveTypeW(vol.value)==3
    assert K.GetVolumeInformationW(vol.value,None,0,None,None,None,fs,len(fs))
    assert fs.value=="NTFS"
    return vol.value+fs.value

@contextmanager
def locked(p, create=False):
    h = K.CreateFileW(str(p),0x80010000 | (0x40000000 if create else 0),
                      1,None,1 if create else 3,128,None)
    if h == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    fd = msvcrt.open_osfhandle(h,os.O_BINARY | (os.O_RDWR if create else os.O_RDONLY))
    with os.fdopen(fd,"r+b" if create else "rb",buffering=0) as f:
        yield f

def info(f,kind,data):
    if not K.SetFileInformationByHandle(msvcrt.get_osfhandle(f.fileno()),kind,
                                         c.byref(data),c.sizeof(data)):
        raise c.WinError(c.get_last_error())

def move(f,p):
    name = str(p)
    class Rename(c.Structure):
        _fields_=[("replace",w.DWORD),("root",w.HANDLE),("size",w.DWORD),
                  ("name",c.c_wchar*(len(name)+1))]
    info(f,3,Rename(0,None,len(name.encode("utf-16le")),name))

def discard(f):
    info(f,4,w.BOOL(1))

def ident(f):
    s=os.fstat(f.fileno())
    f.seek(0)
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,hashlib.sha256(f.read()).hexdigest()]

def put(f,b):
    assert f.write(b)==len(b)
    os.fsync(f.fileno())

def png(color):
    data=io.BytesIO()
    Image.new("RGB",(41,27),color).save(data,"PNG")
    return data.getvalue()

OLD,NEW,OTHER=map(png,("red","green","blue"))
def paths(d):
    return [d/x for x in ("bild.png","neu.tmp","halt.tmp","info.tmp","kopie.png")]

def call(d,action):
    return subprocess.run([sys.executable,"-I","-B",__file__,d.name,action],
                          check=False,timeout=15).returncode

def point(stage,stop):
    if stage==stop:
        os._exit(73)

def valid(f):
    f.seek(0)
    try:
        with Image.open(io.BytesIO(f.read())) as im:
            im.load()
            return im.format=="PNG" and im.size==(41,27) and im.mode=="RGB" and \
                im.tobytes()==bytes((0,128,0))*1107
    except OSError:
        return False

def run(d,mode="",stop="",expected=None):
    z,n,h,m,k=paths(d)
    with ExitStack() as stack:
        o=stack.enter_context(locked(z))
        before=ident(o)
        if os.fstat(o.fileno()).st_nlink!=1:
            return "links"
        if expected and before!=expected:
            return "conflict"
        if mode=="lock":
            assert call(d,"attack")==0
        new=stack.enter_context(locked(n,True))
        put(new,NEW[:15] if mode=="bad" else OTHER if mode=="wrong" else NEW)
        point("written",stop)
        if not valid(new):
            discard(new)
            return "rejected"
        target=ident(new)
        if mode=="copy":
            try:
                move(new,k)
            except FileExistsError:
                discard(new)
                return "occupied"
            assert ident(new)==target
            return "copy"
        marker=stack.enter_context(locked(m,True))
        put(marker,json.dumps([before,target]).encode())
        marker.seek(0)
        assert json.load(marker)==[before,target]
        point("before",stop)
        move(o,h)
        point("gap",stop)
        if mode=="race":
            assert call(d,"foreign")==0
        if mode=="rollback":
            move(o,z)
            discard(new)
            discard(marker)
            return "cancelled"
        try:
            move(new,z)
        except FileExistsError:
            return "review"
        point("published",stop)
        assert ident(new)==target and valid(new) and z.stat().st_ino==target[1]
        assert ident(o)==before
        discard(o)
        o.close()
        assert not h.exists()
        point("clean",stop)
        discard(marker)
    return "done"

def inspect(d):
    z,n,h,m,k=paths(d)
    if not m.exists():
        return "unassigned" if n.exists() or h.exists() else "none"
    try:
        before,target=json.loads(m.read_bytes())
        def check(p,ref):
            if not p.exists() or p.is_symlink():
                return False
            with locked(p) as f:
                return ident(f)==ref
        if check(z,before) and check(n,target) and not h.exists():
            return "old"
        if check(h,before) and check(n,target) and not z.exists():
            return "gap"
        if check(z,target) and not n.exists() and (not h.exists() or check(h,before)):
            return "new"
    except (ValueError,OSError,TypeError):
        pass
    return "review"

def worker(d,action):
    z,n,h,m,k=paths(d)
    if action=="foreign":
        with z.open("xb") as f:
            f.write(OTHER)
    elif action=="attack":
        for op in (lambda:z.write_bytes(OTHER),lambda:z.rename(k)):
            try:
                op()
            except PermissionError:
                continue
            raise AssertionError("access not blocked")
    else:
        run(d,stop=action)

def case(d,mode):
    z,n,h,m,k=paths(d)
    z.write_bytes(OLD)
    if mode in ("os.replace","ReplaceFileW"):
        n.write_bytes(NEW)
        with locked(z) as f:
            assert ident(f)[4]==hashlib.sha256(OLD).hexdigest()
        z.unlink()
        assert call(d,"foreign")==0
        assert z.read_bytes()==OTHER
        if mode=="os.replace":
            os.replace(n,z)
        elif not K.ReplaceFileW(str(z),str(n),None,0,None,None):
            raise c.WinError(c.get_last_error())
        assert z.read_bytes()==NEW, "negative control"
        return "foreign overwritten (negative control)"
    if mode.startswith("exit-"):
        stage=mode[5:]
        assert call(d,stage)==73
        state={"written":"unassigned","before":"old","gap":"gap","published":"new","clean":"new"}[stage]
        assert inspect(d)==inspect(d)==state
        if stage=="gap":
            assert h.read_bytes()==OLD and not z.exists()
            with locked(h) as f:
                move(f,z)
            assert z.read_bytes()==OLD
        else:
            assert z.read_bytes()==(NEW if state=="new" else OLD)
        return state
    if mode=="hardlink":
        os.link(z,k)
        assert run(d)=="links" and z.read_bytes()==k.read_bytes()==OLD
        return "link refused"
    if mode=="held":
        with z.open("rb") as reader:
            try:
                run(d)
            except PermissionError:
                assert reader.read()==OLD and list(d.iterdir())==[z]
                return "sharing conflict"
        raise AssertionError("reader did not block")
    if mode=="collision":
        n.write_bytes(OTHER)
        try:
            run(d)
        except FileExistsError:
            assert n.read_bytes()==OTHER and z.read_bytes()==OLD
            return "foreign temporary name preserved"
        raise AssertionError("temporary name collision")
    if mode=="returnrace":
        assert call(d,"gap")==73 and inspect(d)=="gap"
        with locked(h) as f:
            assert call(d,"foreign")==0
            try:
                move(f,z)
            except FileExistsError:
                assert z.read_bytes()==OTHER
                return "return blocked"
        raise AssertionError("return overwrote foreign target")
    if mode=="identity":
        with locked(z) as f:
            ref=ident(f)
        z.rename(k)
        z.write_bytes(OLD)
        os.utime(z,ns=(ref[3],ref[3]))
        with locked(z) as f:
            other=ident(f)
        assert other[1]!=ref[1] and other[2:]==ref[2:]
        assert run(d,expected=ref)=="conflict" and z.read_bytes()==OLD
        return "new identity"
    if mode=="changed":
        with locked(z) as f:
            ref=ident(f)
        data=bytearray(OLD)
        data[-1]^=1
        z.write_bytes(data)
        os.utime(z,ns=(ref[3],ref[3]))
        with locked(z) as f:
            assert ident(f)[:4]==ref[:4] and ident(f)[4]!=ref[4]
        assert run(d,expected=ref)=="conflict" and z.read_bytes()==data
        return "hash conflict"
    if mode=="occupied":
        k.write_bytes(OTHER)
        assert run(d,"copy")=="occupied" and k.read_bytes()==OTHER
    elif mode=="race":
        assert run(d,mode)=="review" and z.read_bytes()==OTHER and h.read_bytes()==OLD
        assert inspect(d)=="review"
        m.write_bytes(b"{")
        assert inspect(d)=="review" and z.read_bytes()==OTHER
        return "review"
    elif mode=="triple":
        for _ in range(3):
            assert run(d)=="done" and list(d.iterdir())==[z]
    else:
        outcome=run(d,mode)
        assert outcome=={"copy":"copy","wrong":"rejected","bad":"rejected",
                         "rollback":"cancelled"}.get(mode,"done")
    assert set(d.iterdir())==({z,k} if mode in ("copy","occupied") else {z})
    assert z.read_bytes()==(NEW if mode in ("lock","triple") else OLD)
    if mode=="copy":
        assert k.read_bytes()==NEW
    return "ok"

if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    volume=ntfs()
    if len(sys.argv)>1:
        name,action=sys.argv[1:]
        folder=(BASE/name).resolve(strict=True)
        assert folder.parent==BASE and folder.name.startswith("probe-") and folder.name==name
        worker(folder,action)
    else:
        print(platform.platform(),sys.version.split()[0],PIL.__version__,volume)
        errors=0
        for mode in ("os.replace","ReplaceFileW","copy","occupied","bad","wrong","changed",
                     "rollback","triple","exit-written","exit-before","exit-gap","exit-published",
                     "exit-clean","hardlink","held","collision","identity","returnrace","lock","race"):
            count=20 if mode in ("lock","race","returnrace") else 1
            try:
                for _ in range(count):
                    with tempfile.TemporaryDirectory(dir=BASE,prefix="probe-") as root:
                        result=case(Path(root),mode)
                print("PASS",mode,count,result)
            except Exception:
                errors+=1
                print("FAIL",mode)
                traceback.print_exc()
        sys.exit(bool(errors))
