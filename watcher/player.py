"""RainLove audio watcher (Python 3, Windows only).

The game side mod writes a three field state file and touches it once per
second; this process plays your audio track while that file asks for it.

    playing   0|N play END      <- loop the track until this changes
    0|N armed END               <- seen a live teammate, waiting
    0|N waiting END             <- battle running, no usable roster yet
    0|N ended END               <- battle over, stay quiet

A file that stops being updated is treated as "expired", so a crashed client
can never leave the music running.
"""
import configparser
import ctypes
import json
import logging
from logging.handlers import RotatingFileHandler
import msvcrt
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRESH = 3          # seconds a state file stays trusted
LISTEN_WINDOW = 150  # seconds the "listen now" flag stays armed


def mci(command):
    result = ctypes.create_unicode_buffer(512)
    winmm = ctypes.windll.winmm
    code = winmm.mciSendStringW(command, result, len(result), None)
    if code:
        winmm.mciGetErrorStringW(code, result, len(result))
        raise OSError(code, result.value)
    return result.value


class Player:
    playing = False

    def start(self, track, volume):
        mci('open "%s" type mpegvideo alias rainlove' % track)
        try:
            mci('setaudio rainlove volume to %d' % volume)
            mci('play rainlove repeat')
            if mci('status rainlove mode') != 'playing':
                raise RuntimeError('MCI did not enter playing mode')
            self.playing = True
        except Exception:
            mci('close rainlove')
            raise

    def stop(self):
        if self.playing:
            mci('close rainlove')
            self.playing = False


def read_state(signal):
    try:
        if not 0 <= time.time() - signal.stat().st_mtime < FRESH:
            return 'expired'
        fields = signal.read_text(encoding='ascii').strip().split()
        if len(fields) == 3 and fields[0].isdigit() and fields[2] == 'END':
            return fields[1]
    except (OSError, UnicodeError):
        pass
    return 'unknown'


def read_config(root, logger):
    config = configparser.ConfigParser(interpolation=None)
    try:
        config.read(root / 'config.ini', encoding='utf-8-sig')
    except OSError:
        pass
    track = config.get('audio', 'track', fallback='').strip().strip('"')
    volume = config.getint('audio', 'volume', fallback=550)
    if not track:
        logger.error('no [audio] track in config.ini, staying silent')
    return track, max(0, min(1000, volume))


def run(root, signal):
    root.mkdir(exist_ok=True)
    logger = logging.getLogger('watcher')
    logger.setLevel(logging.INFO)
    log = RotatingFileHandler(root / 'watcher.log', maxBytes=131072, backupCount=2, encoding='utf8')
    log.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
    logger.addHandler(log)

    with (root / 'running.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return  # another watcher is already alive

        track, volume = read_config(root, logger)
        player = Player()
        last_valid = time.monotonic()
        retry_after = 0
        logger.info('ready signal=%s', signal)
        try:
            while not (root / 'stop.flag').exists():
                state = read_state(signal)
                force = root / 'force.flag'
                try:
                    forced = 0 <= time.time() - force.stat().st_mtime < LISTEN_WINDOW
                except FileNotFoundError:
                    forced = False
                if state == 'play':
                    last_valid = time.monotonic()
                wanted = forced or state == 'play' or (
                    state == 'unknown' and player.playing and time.monotonic() - last_valid < 1)
                if wanted and not player.playing and track and time.monotonic() >= retry_after:
                    try:
                        player.start(track, volume)
                        logger.info('PLAY mode=playing repeat=on source=%s',
                                    'force' if forced else 'battle')
                    except (OSError, RuntimeError) as error:
                        logger.error('MCI %s', error)
                        retry_after = time.monotonic() + 5
                if not wanted and player.playing:
                    player.stop()
                    logger.info('STOP state=%s', state)
                time.sleep(.4)
        finally:
            player.stop()
            logger.info('exit')


def daemon_alive(root):
    try:
        with (root / 'running.lock').open('a+b') as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            return False
    except OSError:
        return True


def ensure_daemon(root):
    """Start a detached, windowless copy of this watcher unless one is alive."""
    if daemon_alive(root):
        return
    exe = Path(sys.executable).with_name('pythonw.exe')
    command = [str(exe if exe.is_file() else sys.executable), '-B', str(Path(__file__).resolve())]
    import subprocess
    subprocess.Popen(command, cwd=str(root),
                     creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['run', 'force', 'off'], default='run', nargs='?')
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--signal', type=Path)
    args = parser.parse_args()
    if args.action == 'force':
        (args.root / 'force.flag').touch()
        ensure_daemon(args.root)
    elif args.action == 'off':
        (args.root / 'force.flag').unlink(missing_ok=True)
    else:
        signal = args.signal or Path(json.loads((args.root / 'installed.json').read_text('utf8'))['signal'])
        run(args.root, signal)