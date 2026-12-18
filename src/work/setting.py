# setting.py
from .context import x, Context, Event
from . import tool, show
import asyncio

# --------------------------------
# Param loader. ------------------

def load_this(thing, alter= None):
    if alter:
        if thing ==alter[0]:
            return alter[1]
    return thing

def load_line(text:str, default= None, column:int= 2):
    if not text.strip():
        return default or []

    def one_line(text):
        if column <=2:
            return (text, tool.check_type(text))
        else:
            pieces = text.split("\n", maxsplit=column -2)
            while len(pieces) <column -1:
                pieces.append("")
            return (*pieces, tool.check_type(text))

    parts  = x.REM['setting_sep'].split(text)
    result = [one_line(p.rstrip("\n")) for p in parts if p]

    return result if result else [one_line(text)]

def load_zzwd(text):
    zz = []
    wd = []
    if text:
        chars = text.split()
        for w in chars:
            if any(c in w for c in "[.$({+^*?"):
                zz.append(w)
            else:
                wd.append(w)
    return {'zz': zz, 'wd': wd}

# --------------------------------
# Setting. -----------------------

async def fundo_notice_setting(ep:Event, x:Context= x):
    gid = ep.get_group_id()
    raw = ep.get('yunhu_setting', '{}')
    data = x.json.loads(raw)

    # First, Version.
    version = tool.version_checker(data)
    if version is None:
        await ep.reply("Version is not supported. \nCall Bot Developer for help.")
        return

    # Second, Setting.
    detail = _setting(data, version= version)

    try:
        # Third, Data.
        async with x.lock(gid):
            gs = await _unsafe_get_gs(gid)
            if gs is None:
                gs = gs_default(settings= detail)
                x.GS_CACHE[gid] = gs
            else:
                gs['setting'] = detail
                gs['version'] = x.env.VERSION

            await x.db.aset(f'GS_{gid}', gs)

        # Fourth, Reply.
        await ep.reply("settings.changed")
        x.logger.info(gs)

    except Exception: 
        await ep.reply("Some error happened. \nCall Bot Developer for help.")
        x.logger.error("[main.py/setting] Unexpected error.", exc_info=True)
        return

    # Fifth, Boards.
    boards = gs['setting']['information']['boards']
    if boards:
        await show.yh_board(boards[0][0], boards[0][1], gid)
    else:
        await show.yh_board("", "", gid)


def _setting(s= None, version= "", x:Context= x):
    s = s or {}

    return {
        'version': version,
        'information': {
            'boards':   load_line(x.pick(s,('11','value'),"")),
            'welcomes': load_line(x.pick(s,('12','value'),"欢迎{uid}进群")),
            'leaves':   load_line(x.pick(s,('13','value'),"送行{uid}退群")),
            'judges':   load_this(x.pick(s,('14','selectStatus'),[False,False,False])),
            'deal': {
                're_group': load_this(
                    load_line(
                        x.pick(s,('51','value'),""), 
                        default= [("由于违反群规/群配置，此消息已经被拦截。{why}", "text")]
                    ),
                    alter= ([("/无提示", "text")], [])
                ), 
                're_user': load_line(x.pick(s,('52','value'),""), default= [], column= 3),
                'dlt_warn': load_this(x.pick(s,('s1','value'),0) in (-1,0,1)),
                'dlt_hard': load_this(x.pick(s,('s1','value'),0) in (-1,0,2)),
            },
        },
        'defender': {
            'userV':    load_this(x.pick(s,('21.1','value'),"")),
            'userS':    load_this(x.pick(s,('21.2','value'),"")),
            'userF':    load_this(x.pick(s,('21.3','value'),"")),
            'cloudS':   load_this(x.pick(s,('s2','selectIndex'),0) in (-1,0,2)),
            'cloudF':   load_this(x.pick(s,('s2','selectIndex'),0) in (-1,0,1)),
            'Mad':      load_this(x.pick(s,('22.1','selectStatus'),(True,False,False))[0]),
            'Gad':      load_this(x.pick(s,('22.1','selectStatus'),(True,False,False))[1]),
            'Sad':      load_this(x.pick(s,('22.1','selectStatus'),(True,False,False))[2]),
            'scam':     load_this(x.pick(s,('22.2','selectStatus'),(True,False,False))[0]),
            'spam':     load_this(x.pick(s,('22.2','selectStatus'),(True,False,False))[1]),
            'pron':     load_this(x.pick(s,('22.2','selectStatus'),(True,False,False))[2]),
            'abuse':    load_this(x.pick(s,('22.4','selectStatus'),(True,True,True))[0]),
            'sense':    load_this(x.pick(s,('22.4','selectStatus'),(True,True,True))[1]),
            'troll':    load_this(x.pick(s,('22.4','selectStatus'),(True,True,True))[2]),
            'wordV':    load_zzwd(x.pick(s,('23.1','value'),"")),
            'wordF':    load_zzwd(x.pick(s,('23.2','value'),"")),
            'aiprompt': load_this(x.pick(s,('23.3','value'),"")),
        },
        'switch': {},
        'about': {
            'timestamp': x.time.time(),
            'count': 1,
        }
    }

def _setting_default(settings= None):
    if settings:
        return settings
    else:
        return _setting(version= x.env.VERSION)

# --------------------------------
# Get Data. ----------------------

# 1. Group Data Structure.
async def get_gs(gid, default=None):
    async with x.lock(gid):
        gs = await _unsafe_get_gs(gid)

    if gs is not None and gs.get('version') in x.env.VERSIONS:
        return gs
    
    return gs_default()

async def _unsafe_get_gs(gid):
    if gid in x.GS_CACHE:
        gs = x.GS_CACHE[gid]
    else:
        gs = await x.db.aget(f'GS_{gid}')
        if gs:
            x.GS_CACHE[gid] = gs

    return gs


async def gs_write(gs, gid):
    async with x.lock(gid):
        await x.db.aset(f'GS_{gid}', gs)
        x.US_CACHE[gid] = gs

def gs_default(settings= None):
    return {
        'version': x.env.VERSION,
        'setting': _setting_default(settings),
        'records': [],
        'lead': "",
    }

# 2. User Data Structure.
async def get_us(uid, default=None):
    async with x.lock(uid):
        if uid in x.US_CACHE:
            us = x.US_CACHE[uid]
        else:
            us = await x.db.aget(f'US_{uid}')
            if us:
                x.US_CACHE[uid] = us

    if us is not None:
        return us
    
    return us_default()

async def us_write(us, uid):
    async with x.lock(uid):
        await x.db.aset(f'US_{uid}', us)
        x.US_CACHE[uid] = us

def us_default():
    return {
        'version': x.env.VERSION,
        'G': {},
        'credit': 0,
    }

async def us_update(us, m):
    x.put(us['G'], m.gid, m.super)
    us['credit'] += (us['credit'] >=0)
    if x.random.randint(1,3) ==1:
        await us_write(us, m.sid)

# --------------------------------
# Item processor. ----------------
