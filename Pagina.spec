from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import sys
from PyInstaller.utils.win32.versioninfo import (
    VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct
)

root = Path(SPECPATH)
if sys.version_info[:3] != (3,15,2) or Path(sys.prefix) != root/'.venv-pagina-build':
    raise RuntimeError('Gebundene Buildumgebung erforderlich.')
for line in (root/'pag04/build.lock').read_text().splitlines():
    spec, digest = line.split(' --hash=sha256:')
    name, v = spec.split('==')
    wheels = (Path(sys.prefix)/'wheels').glob(f'{name}-{v}-*.whl')
    if version(name) != v or not any(sha256(w.read_bytes()).hexdigest()==digest for w in wheels):
        raise RuntimeError('Abweichung vom Build-Lock: ' + name)

data = [('pag04/'+name, 'pag04') for name in ('pfade.properties','LICENSE.txt','FEATHER-MIT.txt')]
data += [('assets/'+name, 'assets') for name in ('pagina_icon.ico','pagina_splash.png')]
data += [(str(root.parents[1]/'wissen'/name), 'wissen') for name in
         ('Pagina_Benutzerhandbuch.pdf','Pagina_Technisches_Handbuch.pdf')]
info = VSVersionInfo(ffi=FixedFileInfo(filevers=(2,0,0,0),prodvers=(2,0,0,0),flags=0,OS=0x40004,fileType=1),
    kids=[StringFileInfo([StringTable('040704B0',[
        StringStruct('ProductName','Pagina'),StringStruct('FileDescription','Pagina Bildarbeitsplatz'),
        StringStruct('OriginalFilename','Pagina.exe'),StringStruct('FileVersion','2.0.0'),
        StringStruct('ProductVersion','2.0.0')])]),
        VarFileInfo([VarStruct('Translation',[1031,1200])])])
a = Analysis(['start_vo_tool.py'],pathex=[str(root)],datas=data)
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='Pagina',console=False,
          upx=False,icon='assets/pagina_icon.ico',version=info)
