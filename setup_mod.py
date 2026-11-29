"""Installer for the RainLove mod.

Copies the client-side mod into the World of Warships build folder, starts the
background audio watcher and registers it for the current user's logon.

    python setup_mod.py install
    python setup_mod.py uninstall
"""
import configparser
import hashlib
import json
import msvcrt
import os
import re
import shutil
import subprocess
import sys
import time
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / 'installed.json'
CONFIG = ROOT / 'config.ini'
EXAMPLE = ROOT / 'config.example.ini'
PLAYER = ROOT / 'watcher' / 'player.py'
PYTHONW = Path(sys.executable).with_name('pythonw.exe')
COMMAND = subprocess.list2cmdline([str(PYTHONW), '-B', str(PLAYER)])

RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'
NAME = 'WoWSRainLove'
GAME = 'World of Warships'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_value(key):
    try:
        return winreg.QueryValueEx(key, NAME)[0]
    except FileNotFoundError:
        return None


def candidate_roots():
    """Game roots to try, best guess first."""
    found = []
    if CONFIG.is_file():
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read(CONFIG, encoding='utf-8-sig')
        explicit = cfg.get('game', 'dir', fallback='').strip().strip('"')
        if explicit:
            found.append(Path(explicit))
    env = os.environ.get('WOWS_DIR', '').strip().strip('"')
    if env:
        found.append(Path(env))

    program_files = [os.environ.get('PROGRAMFILES(X86)') or r'C:\Program Files (x86)',
                     os.environ.get('PROGRAMFILES') or r'C:\Program Files']
    vdf_files = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
            vdf_files.append(Path(winreg.QueryValueEx(key, 'SteamPath')[0]) / 'steamapps' / 'libraryfolders.vdf')
    except OSError:
        pass
    for base in program_files:
        vdf_files.append(Path(base) / 'Steam' / 'steamapps' / 'libraryfolders.vdf')
    for vdf in vdf_files:
        try:
            text = vdf.read_text('utf8', 'ignore')
        except OSError:
            continue
        for raw in re.findall(r'"path"\s+"([^"]+)"', text):
            # VDF escapes backslashes
            found.append(Path(raw.replace('\\\\', '\\')) / 'steamapps' / 'common' / GAME)
    for base in program_files:
        found.append(Path(base) / 'Steam' / 'steamapps' / 'common' / GAME)
    return found


def build_mods_dir():
    """Return (game root, <build>/res_mods) for the installed client."""
    for root in candidate_roots():
        bin_dir = Path(root) / 'bin'
        if not bin_dir.is_dir():
            continue
        builds = [p for p in bin_dir.iterdir()
                  if p.name.isdigit() and (p / 'bin64').is_dir() and (p / 'res').is_dir()]
        if builds:
            return Path(root), max(builds, key=lambda p: int(p.name)) / 'res_mods'
    raise RuntimeError('World of Warships not found. Fill [game] dir in config.ini with the '
                       'game root (the folder that contains bin\\), then run install again.')


def install(key):
    if MANIFEST.exists():
        raise RuntimeError('Already installed. Run uninstall first.')
    if not CONFIG.exists():
        if not EXAMPLE.exists():
            raise RuntimeError('config.ini is missing.')
        shutil.copyfile(EXAMPLE, CONFIG)
        raise RuntimeError('config.ini was created. Set [audio] track to your own audio file, '
                           'then run install again.')
    if not PYTHONW.is_file():
        raise RuntimeError('pythonw.exe not found next to this interpreter. Use a full CPython 3 install.')

    root, mods = build_mods_dir()
    parent = mods / 'PnFMods'
    dst = parent / 'RainLove'
    loader = mods / 'PnFModsLoader.py'
    if dst.exists() or run_value(key) is not None:
        raise RuntimeError('Name collision: %s or startup entry %s already exists. '
                           'Nothing was changed.' % (dst, NAME))

    manifest = dict(root=str(root), mods=str(mods), signal=str(dst / 'signal.txt'),
                    parent=not parent.exists(), loader=not loader.exists(),
                    created=not mods.exists(), command=COMMAND,
                    sha=digest(ROOT / 'mod' / 'Main.py'))
    mods.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST.with_suffix('.tmp')
    tmp.write_text(json.dumps(manifest, indent=2), 'utf8')
    tmp.replace(MANIFEST)
    try:
        dst.mkdir(parents=True)
        shutil.copyfile(ROOT / 'mod' / 'Main.py', dst / 'Main.py')
        if manifest['loader']:
            loader.touch(exist_ok=False)
        (ROOT / 'stop.flag').unlink(missing_ok=True)
        (ROOT / 'force.flag').unlink(missing_ok=True)
        winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, COMMAND)
        proc = subprocess.Popen([str(PYTHONW), '-B', str(PLAYER)], cwd=ROOT)
        for _ in range(40):
            if proc.poll() is not None:
                raise RuntimeError('Watcher exited with code %s.' % proc.returncode)
            if watcher_running():
                break
            time.sleep(.1)
        else:
            raise RuntimeError('Watcher did not start.')
    except BaseException:
        uninstall(key)
        raise
    print('Installed %s' % dst)
    print('Game root: %s' % root)
    print('Watcher pid %s' % proc.pid)


def watcher_running():
    with (ROOT / 'running.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return True
        return False


def uninstall(key):
    if not MANIFEST.exists():
        print('Nothing installed.')
        return
    data = json.loads(MANIFEST.read_text('utf8'))
    mods = Path(data['mods']).resolve()
    expected = Path(data['root']).resolve() / 'bin'
    if mods.name != 'res_mods' or not mods.parent.name.isdigit() or mods.parent.parent != expected:
        raise ValueError('Refusing to touch an unexpected path: %s' % mods)

    dst = mods / 'PnFMods' / 'RainLove'
    (ROOT / 'stop.flag').touch()
    for _ in range(50):
        if not watcher_running():
            break
        time.sleep(.1)
    else:
        raise RuntimeError('Watcher is still running.')

    if run_value(key) == data['command']:
        winreg.DeleteValue(key, NAME)

    main = dst / 'Main.py'
    if main.exists() and digest(main) != data['sha']:
        shutil.copy2(main, ROOT / ('Main.backup-%d.py' % time.time_ns()))
    for file in (main, dst / 'signal.txt', dst / 'error.txt'):
        file.unlink(missing_ok=True)
    if dst.exists() and not any(dst.iterdir()):
        dst.rmdir()

    loader = mods / 'PnFModsLoader.py'
    if data['loader'] and loader.exists() and loader.stat().st_size == 0 and not any(dst.parent.glob('*/Main.py')):
        loader.unlink()
    if data['parent'] and dst.parent.exists() and not any(dst.parent.iterdir()):
        dst.parent.rmdir()
    if data.get('created') and mods.exists() and not any(mods.iterdir()):
        mods.rmdir()

    MANIFEST.unlink()
    for name in ('force.flag', 'stop.flag', 'running.lock'):
        (ROOT / name).unlink(missing_ok=True)
    print('Uninstalled %s' % dst)


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else 'install'
    if action not in ('install', 'uninstall'):
        raise SystemExit('usage: python setup_mod.py [install|uninstall]')
    with (ROOT / 'setup.lock').open('a+b') as mutex:
        mutex.seek(0)
        try:
            msvcrt.locking(mutex.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SystemExit('Another install/uninstall is running.')
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            install(key) if action == 'install' else uninstall(key)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, ValueError, OSError) as error:
        raise SystemExit('error: %s' % error)