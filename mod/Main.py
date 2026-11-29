# RainLove - World of Warships mod
# When every teammate of yours is dead, ask the external watcher to loop your
# own audio track until the battle ends.
#
# Client side runs Python 2.7 (the interpreter bundled with the game), so this
# file must stay 2.7 compatible. It never touches audio directly: it only
# writes a small state file that watcher/player.py polls.
#
# MIT License - see LICENSE.
API_VERSION = 'API_v1.0'

# Python 2.7 ModsAPI entry point. Unknown or incomplete data never means sunk.
active = False
generation = 0
armed = False
triggered = False
known = set()
warned = False


def field(row, name):
    if isinstance(row, dict):
        return row.get(name)
    return getattr(row, name, None)


def report(error):
    global warned
    if not warned:
        warned = True
        message = '[RainLove] ' + str(error)[:512]
        utils.logInfo(message)
        try:
            with open(utils.getModDir() + '/error.txt', 'w') as out:
                out.write(message)
        except Exception:
            pass


def signal(state):
    try:
        with open(utils.getModDir() + '/signal.txt', 'w') as out:
            out.write('%s %s END\n' % (generation, state))
    except Exception as error:
        report(error)


def count_allies():
    me = battle.getSelfPlayerInfo()
    own = field(me, 'id')
    team = field(me, 'teamId')
    rows = battle.getPlayersInfo()
    if own is None or team is None or not rows or own not in rows:
        return None
    allies = set()
    alive = 0
    for pid, row in rows.items():
        if field(row, 'teamId') is None:
            return None
        if pid == own or field(row, 'teamId') != team:
            continue
        allies.add(pid)
        value = field(row, 'isAlive')
        if value is None:
            value = field(battle.getPlayerShipInfo(pid), 'isAlive')
        if callable(value):
            value = value()
        if value not in (True, False):
            return None
        alive += int(value)
    known.update(allies)
    if not allies or allies != known:
        return None
    return alive


def sample(token):
    global armed, triggered
    if not active or generation != token:
        return
    try:
        if not triggered and battle.isBattleStarted():
            count = count_allies()
            if count is not None:
                if count > 0:
                    armed = True
                elif armed:
                    triggered = True
        signal('play' if triggered else ('armed' if armed else 'waiting'))
    except Exception as error:
        report(error)
    callbacks.callback(1.0, sample, token)


def start(*args):
    global active, generation, armed, triggered, warned
    generation += 1
    active = True
    armed = triggered = warned = False
    known.clear()
    sample(generation)


def end(*args):
    global active, armed, triggered
    active = armed = triggered = False
    known.clear()
    signal('ended')


try:
    events.onBattleStart(start)
    events.onBattleEnd(end)
    events.onBattleQuit(end)
    signal('loaded')
    utils.logInfo('[RainLove] loaded')
except Exception as error:
    report(error)

