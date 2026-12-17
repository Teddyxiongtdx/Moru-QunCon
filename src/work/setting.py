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
            gs = x.GS.get(gid)
            if gs is None:
                gs = gs_default(settings= detail)
                x.GS[gid] = gs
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
        if gid in x.GS_CACHE:
            gs = x.GS_CACHE[gid]
        else:
            gs = await x.db.aget(f'GS_{gid}')
            if gs:
                x.GS_CACHE[gid] = gs

    if gs is not None and gs.get('version') in x.env.VERSIONS:
        return gs
    
    return gs_default()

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
    if x.random.randint(1,2,3) ==1:
        await us_write(us, m.sid)

# --------------------------------
# Cloud Setting. -----------------

async def unify_forever():
    try:
        while True:
            await to_unify()

            x.logger.warning("Reconnect after 5s ...")
            await asyncio.sleep(5)

    except Exception:
        x.logger.critical("[setting.py/unify] Unexpected exit from unify! Restart to continue.")

async def to_unify():
    try:
        x.logger.info("Connecting to Yunhu-Core Server...")
        ws = await x.sdk.client.ws_connect(x.env.SKYURL)
        x.logger.warning("WebSocket to Yunhu-Core succeed.")

        async for msg in ws.iter_text():
            await _on_unify(msg)

    except Exception:
        x.logger.error("[setting.py/unify] Unexpected error.", exc_info=True)

async def _on_unify(raw):
    try:
        data = x.json.loads(raw)
        x.logger.info(f"[setting.py/unify] Message: {data}")
    except Exception:
        x.logger.error(f"[setting.py/unify] Unable to read: {raw}")
        return

    event = data.get('event')
    data = data.get('data', {})

    if event == "connected":
        x.logger.info(f"Successfully connected {data.get('yourid')}")
    # elif event == "new_blacklist":
    #     await AddBlack(data.get('userId'))
    # elif event == "del_blacklist":
    #     DelBlack(data.get('userId'))
    # elif event == "auto_clean_blacklist":
    #     pass
        # for uid in data.get('userIds', []):
        #     try:
        #         c.sdk.storage.delete(f"B20_{uid}")
        #         c.B20.pop(uid, None)
        #     except:
        #         pass
        # await c.to.sends(reply, admingroup, "html")

# async def AddBlack(c, uid):
#     uid_b20 = c.B20.get(uid,0)
#     if uid_b20==-20:
#         return c.replies.admin["√(already)"].format(uid=uid)
#         # 已经是黑名单，就不要再鞭尸了

#     elif uid_b20>20:
#         c.B20[uid] = 18
#         return c.replies.admin["test_warning"].format(uid=uid)
#         # 你测试你大爷，测试还用公用指令，滚！

#     try:
#         c.sdk.storage.set(f"B20_{uid}", -20)
#         c.B20[uid] = -20
#     except:
#         return c.replies.admin["√(fail)"].format(uid=uid)

#     ourgroups = c.env.get("ourgroups", ["911529425"])
#     ids = await c.to.semsg(ourgroups, uid, amount=100, page=3, style="id")

#     recall_tasks = []
#     for i, id in enumerate(ids, start=1):
#         recall_tasks.append(c.to.drop(id[0], id[1]))
#         if i%5==0:
#             await asyncio.gather(*recall_tasks, return_exceptions=True)
#             recall_tasks = []
#             await asyncio.sleep(0.4)
#     if recall_tasks:
#         await asyncio.gather(*recall_tasks, return_exceptions=True)

#     return c.replies.admin["√"].format(uid=uid, len=len(ids))

# # 公用指令: 解除
# def DelBlack(c, msg):
#     uid = msg.split()[0]
#     uid_b20 = c.B20.get(uid,0)
#     if uid_b20<10:
#         try:
#             c.sdk.storage.set(f"B20_{uid}", 10)
#             c.B20[uid] = 10
#         except:
#             return c.replies.admin["x(fail)"].format(uid=uid)
#     return c.replies.admin["x"].format(uid=uid)

# --------------------------------
# Item processor. ----------------
