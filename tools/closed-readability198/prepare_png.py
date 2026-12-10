"""Prepare the one pinned controller-only Pillow wheel outside all Chrome roots."""
import hashlib
from io import BytesIO
import os
from pathlib import Path, PurePosixPath
import platform
import stat
import subprocess
import sys
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler
import venv
import zipfile

NAME='pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl'
URL='https://files.pythonhosted.org/packages/e6/99/fdf65cc539e266ab93546c261bdf98411fe165c6e4e13f9dbf597097192b/'+NAME
SIZE=7144542
SHA='42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca'
DIRECTORY='pagebench-closed198-png-cp312'
ROUNDTRIP="""from io import BytesIO
from pathlib import Path
import sys
import PIL
from PIL import Image, ImageDraw
assert sys.version_info[:2]==(3,12) and PIL.__version__=='13.0.0'
assert Path(PIL.__file__).is_relative_to(Path(sys.prefix))
buf=BytesIO()
image=Image.new('RGB',(2,1),'white')
ImageDraw.Draw(image).point((0,0),fill=(4,8,12))
image.save(buf,format='PNG')
buf.seek(0)
with Image.open(buf) as im:
    assert im.format=='PNG' and im.size==(2,1)
    assert im.convert('RGB').tobytes()==bytes((4,8,12,255,255,255))
"""
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):raise ValueError('DEPENDENCY_REDIRECT')

def verify_bytes(data):
    if len(data)!=SIZE or hashlib.sha256(data).hexdigest()!=SHA:
        raise ValueError('WHEEL_DIGEST')

def fetch_wheel():
    http=build_opener(ProxyHandler({}),NoRedirect())
    with http.open(URL,timeout=50) as response:
        if response.status!=200 or response.geturl()!=URL:raise ValueError('WHEEL_RESPONSE')
        return response.read(SIZE+1)

def install(root,data):
    if (sys.implementation.name!='cpython' or sys.version_info[:2]!=(3,12)
            or sys.platform!='linux' or platform.machine()!='x86_64'):
        raise ValueError('CONTROLLER_ABI')
    verify_bytes(data)
    root.mkdir(mode=0o700)
    venv.EnvBuilder(with_pip=False,symlinks=True).create(root)
    interpreter=root/'bin/python'
    dest=root/'lib/python3.12/site-packages'
    with zipfile.ZipFile(BytesIO(data)) as wheel:
        # This pinned platform wheel already uses the wheel platlib layout.
        # No installer, index lookup, package hooks or additional dependency.
        for item in wheel.infolist():
            path=PurePosixPath(item.filename)
            if (path.is_absolute() or '..' in path.parts or not path.parts or
                path.parts[0] not in ('PIL','pillow.libs','pillow-13.0.0.dist-info') or
                stat.S_ISLNK(item.external_attr>>16)):
                raise ValueError('WHEEL_LAYOUT')
        wheel.extractall(dest)
    subprocess.run([interpreter,'-IB','-c',ROUNDTRIP],check=True)
    print('PNG_CONTROLLER_READY CP312 PILLOW_13_0_0 '+SHA,flush=True)

if __name__=='__main__':
    install(Path(os.environ['RUNNER_TEMP'])/DIRECTORY,fetch_wheel())
