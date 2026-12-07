# PyInstaller recipe. Build: pyinstaller VoxCAT.spec
import sys
a = Analysis(['run_voxcat.py'], datas=[('voxcat/patches/echocat-r2.json', 'voxcat/patches')])
pyz = PYZ(a.pure)
if sys.platform == 'darwin':
    exe = EXE(pyz, a.scripts, exclude_binaries=True, name='VoxCAT', console=False)
    coll = COLLECT(exe, a.binaries, a.datas, name='VoxCAT')
    app = BUNDLE(coll, name='VoxCAT.app', bundle_identifier='com.potacat.voxcat',
                 info_plist={'NSBluetoothAlwaysUsageDescription': 'VoxCAT uses Bluetooth to update your BS-50 microphone.',
                             'NSHighResolutionCapable': True})
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, name='VoxCAT', console=False)
