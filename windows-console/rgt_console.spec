# PyInstaller spec — Windows single-file exe
# Chalane ka tareeka: python -m PyInstaller --noconfirm --clean rgt_console.spec
import sys
from PyInstaller.utils.hooks import collect_submodules

hidden = []
for pkg in ("uvicorn", "fastapi", "starlette", "anyio", "h11", "multipart", "click"):
    try:
        hidden += collect_submodules(pkg)
    except Exception:
        pass
hidden += ["tkinter", "tkinter.filedialog", "email.mime.multipart", "email.mime.text",
           "uvicorn.logging", "uvicorn.config", "uvicorn.server",
           "uvicorn.protocols.http.h11_impl", "uvicorn.protocols.websockets.auto",
           "uvicorn.lifespan.on", "uvicorn.loops.asyncio"]

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('static/index.html', 'static'),
        ('static/logo.png', 'static'),
        ('static/icon.ico', 'static'),
        ('static/brands', 'static/brands'),
    ],
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=['pytest', 'numpy', 'pandas', 'matplotlib'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='RGT-Call-Manager-Console',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon='static/icon.ico',
)
