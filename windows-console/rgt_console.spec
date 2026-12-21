# PyInstaller spec — Windows par single-file exe banata hai
# Chalane ka tareeka: python -m PyInstaller --noconfirm --clean rgt_console.spec

block_cipher = None

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('static/index.html', 'static'),
        ('static/logo.png', 'static'),
        ('static/icon.ico', 'static'),
    ],
    hiddenimports=[
        'uvicorn.logging', 'uvicorn.loops.auto', 'uvicorn.loops.asyncio',
        'uvicorn.protocols.http.auto', 'uvicorn.protocols.http.h11_impl',
        'uvicorn.protocols.websockets.auto', 'uvicorn.lifespan.on',
        'multipart', 'tkinter', 'tkinter.filedialog',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=['pytest', 'numpy', 'pandas'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='RGT-Call-Manager-Console',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # koi black window nahi
    icon='static/icon.ico',
)
