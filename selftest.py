"""Replay the shipped mod callbacks against a synthetic roster, then the real watcher.

No game client needed. `python selftest.py` from the repo root; it exits 0 on
success and prints one PASS line per scenario group.
"""
import configparser
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'watcher'))
from player import Player, mci  # noqa: E402


def await_log(root, needle):
    for _ in range(50):
        log = root / 'watcher.log'
        if log.exists() and needle in log.read_text('utf8'):
            return
        time.sleep(.1)
    raise AssertionError('watcher.log never showed %r' % needle)


def test(root):
    signal = root / 'signal.txt'
    roster = {1: dict(id=1, teamId=3, isAlive=False)}
    handlers = {}
    scheduled = []
    api = dict(
        events=SimpleNamespace(**{key: (lambda fn, k=key: handlers.update({k: fn}))
                                  for key in ('onBattleStart', 'onBattleEnd', 'onBattleQuit')}),
        utils=SimpleNamespace(getModDir=lambda: str(root), logInfo=print),
        battle=SimpleNamespace(getPlayersInfo=lambda: roster, getSelfPlayerInfo=lambda: roster[1],
                               isBattleStarted=lambda: True),
        callbacks=SimpleNamespace(callback=lambda delay, fn, arg: scheduled.append((fn, arg))))
    runpy.run_path(str(ROOT / 'mod' / 'Main.py'), init_globals=api)

    def tick(state):
        fn, arg = scheduled.pop()
        fn(arg)
        assert signal.read_text().split()[1] == state, signal.read_text()

    proc = subprocess.Popen([sys.executable, '-B', str(ROOT / 'watcher' / 'player.py'),
                             '--root', str(root), '--signal', str(signal)])
    try:
        # solo battle: no teammates at all, must stay quiet for the whole match
        handlers['onBattleStart']()
        tick('waiting')
        # a bot teammate joins, then the roster briefly loses it: never latch on bad data
        roster[2] = dict(teamId=3, isAlive=True, isBot=True)
        tick('armed')
        ally = roster.pop(2)
        tick('armed')
        roster[2] = ally
        # last teammate dies -> play
        roster[2]['isAlive'] = False
        tick('play')
        await_log(root, 'source=battle')
        # data comes back alive before battle end -> keep playing (latching)
        roster[2]['isAlive'] = True
        tick('play')
        handlers['onBattleEnd']()
        await_log(root, 'STOP state=ended')
        # next battle starts clean: no latched trigger from the previous match
        del roster[2]
        handlers['onBattleStart']()
        tick('waiting')
        handlers['onBattleQuit']()
        print('PASS solo, bot ally, missing snapshot, latch, result, reset')

        # a mod that dies mid battle must not leave the music running
        signal.write_text('8 play END\n')
        time.sleep(.9)
        assert (root / 'watcher.log').read_text('utf8').count('source=battle') == 2
        await_log(root, 'STOP state=expired')
        print('PASS stale heartbeat stops playback')

        (root / 'force.flag').touch()
        await_log(root, 'source=force')
        (root / 'force.flag').unlink()
        time.sleep(.9)
        assert (root / 'watcher.log').read_text('utf8').count('STOP state=expired') == 2
        print('PASS listen-now flag never sticks')
    finally:
        (root / 'stop.flag').touch()
        assert proc.wait(5) == 0


def audio_check():
    config = configparser.ConfigParser(interpolation=None)
    config.read(ROOT / 'config.ini', encoding='utf-8-sig')
    track = config.get('audio', 'track', fallback='').strip().strip('"')
    if not track:
        print('SKIP audio loop check: no [audio] track in config.ini')
        return
    player = Player()
    player.start(track, 0)
    try:
        length = int(mci('status rainlove length'))
        mci('play rainlove from %d repeat' % (length - 600))
        time.sleep(1.5)
        pos = int(mci('status rainlove position'))
        assert mci('status rainlove mode') == 'playing' and pos < 4000, pos
        print('PASS audio loop length=%dms wrapped_position=%dms' % (length, pos))
    finally:
        player.stop()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        root = Path(folder)
        shutil.copyfile(ROOT / 'config.ini', root / 'config.ini')
        test(root)
    audio_check()