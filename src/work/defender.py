# defender.py
from .context import x, Context, Event, GroupMessage
from .ai import ai
from . import tool, turn
import asyncio
from collections import deque
from rapidfuzz import fuzz

# --------------------------------
# Root Defender. -----------------

async def root(m, method):
    gs_defender = m.gs['setting']['defender']

    if m.secure is not None:
        return m.secure

    try:
        if method =="user":
            m.secure = _quick_detect(m, gs_defender)
        else:
            m.secure = await _slow_detect(m, gs_defender)

    except Hate as e:
        m.secure = False
        info = {
            'e': e, 
            'deal': m.gs['setting']['information']['deal'], 
            'records': m.gs['records']
        }

        repeat = _repeat(info['records'], m)
        ban = len(repeat) >=4 and info['deal']['dlt_hard']
        erase = e.level ==2 or not info['deal']['dlt_warn'] or len(repeat) >=2

        if ban:
            await _ban(m)
        await _erase(m, erase= erase, **info)

        return False


class Hate(Exception):
    def __init__(self, reason= "", level= 2, detail= None, mid= None, show_plus= ""):
        self.reason = reason
        self.level = level
        self.detail = detail
        self.mid = mid
        self.show_plus = show_plus
        super().__init__(f"Defender: {reason}")


async def _erase(m:GroupMessage,  *, e, deal, records, erase= True):
    if erase:
        await x.yh.Api.call("yunhu.recall", msg_id= m.msgid, chat_id= m.gid, chat_type= "group")

    if _not_spam(m, records):             # make sure that msg would not spam
        await _show_msg(m, deal['re_group'], e.reason, erase= erase)
    await _show_msg_user(m, deal['re_user'], e.reason, e.detail)

    if erase:
        await _delete_bot(m)
        
    _recorder(m, records, e.reason)


# --------------------------------
# Risk Detection. ----------------

def _quick_detect(m:GroupMessage, gsd):
    # Group-V-user should be passed first.
    if m.trust ==10:
        return True

    # And let's detect the ad content.
    if m.textual:
        msg = m.mcomsg.replace(r"\/", "/")   # prevent escape
        if   gsd['Mad'] and tool.have_sdk_ad(msg):
            raise Hate("[AD] 发现变现广告")
        elif gsd['Gad'] and tool.have_group_link(msg):
            raise Hate("[AD] 本群不允许群宣传")
        elif gsd['Sad'] and tool.have_alley_link(msg):
            raise Hate("[AD] 本群不允许社区宣传")

    # And F-user should be blocked
    if m.trust ==0:
        raise Hate("[Isolate] 用户被本群隔离")
    if m.trust ==-1:
        raise Hate("<Yunhu-Core> 用户被云湖核心统一隔离")


async def _slow_detect(m:GroupMessage, gsd):
    # Detect Text
    if m.textual:
        if m.trust ==5 or not _detect_content(m, gsd):
            await _detect_content_by_ai(m, gsd)

    # Pass S-user.
    if m.trust ==5:
        return True

    # Detect History
    _detect_history(m, gsd)

    # Se Picture Detect

# --------------------------------
# Content Detection. -------------

async def _detect_content(m:GroupMessage, gsd, x:Context= x):
    # Pass V-word
    if  any(w in m.mcomsg            for w in gsd['wordV']['wd']) or \
        any(x.re.search(p, m.mcomsg) for p in gsd['wordV']['zz']):
        return True

    # Stop F-word    
    for w in gsd['wordF']['wd']:
        if w in m.mcomsg:
            raise Hate("<Word> 违禁词", level= 1, detail= {'word': w})
    for p in gsd['wordF']['zz']:
        if x.re.search(p, m.mcomsg):
            raise Hate("<Word> 违禁词", level= 1, detail= {'word': p})


async def _detect_content_by_ai(m:GroupMessage, gsd, x:Context= x):
    ai_cate = 0

    score_data = x.pick(x.Temp, ('ai_point', m.gid)) or {}
    if len(score_data) ==0:
        x.put(x.Temp, ('ai_point', m.gid), score_data)
    cate, score = score_data.get(m.sid, 0)

    # 1. Ai pass word
    if False:
        return

    # 2. Ai prompt alter
    strict, limit = False, 1
    if m.credit >50:
        strict, limit = False, 2   # open
    elif m.trust <=1 or score >0:
        strict, limit = True, 1  # strict

    # 3. Ai check
    ai_cate = await ai.check_content(m.mcomsg, m.parent, strict, m.msgcode)
    m.aicheck = ai_cate

    # 4. Calculate new cate and point
    if ai_cate ==0:
        if score >0:
            score_data[m.sid] = score -1   # Safe content: fall back.
    elif ai_cate == cate or cate == 0:
        score_data[m.sid] = score +1     # Unsafe content: rise up.
    else:
        score_data[m.sid] = 1        # Different category: change category.

    # 5. Raise
    if score >=limit:
        label = {
            1: "制造恐慌",
            2: "挑动对立",
            3: "人身攻击",
            6: "色情淫污",
            5: "敏感言论",
        }.get(ai_cate)
        if label and gsd.get(label):
            raise Hate(f"<Ai> {label}", level=1)

# --------------------------------
# History Detection. -------------

def _detect_history(m:GroupMessage, gsd):
    histories = _detect_frequent(m)

    if gsd['骚扰诈骗']:
        scam_g = histories['s']['sames']
        if len(scam_g) >=3 and m.trust <=1:        # >=3 within this group
            _detect_scam_content(m, scam_g)

    if gsd['刷屏炸群']:
        sames, diffs = histories['g']['sames'], histories['g']['diffs']
        if   len(sames) >=6 or len(diffs) >=6:     # >=6 within this msg
            raise Hate("[Special] 刷屏")
        elif len(sames) >=4 or len(diffs) >=4:     # >=4 within this msg
            raise Hate("[Special] 疑似刷屏", level= 1)

        if m.textual:
            _detect_spam_content(m.msg)


def _detect_frequent(m:GroupMessage):
    # Prepare data.
    histories = {
        'g': {'sames': set(), 'diffs': set()}, # g-spam(so much msg)
        's': {'sames': set(), 'diffs': set()}, # s-scam(lost money)
    }

    # You can do backup works elegantly in a loop.
    for key, kind, ts, td in ((m.gid, 'g', 3, 2), (m.sid, 's', 180, 0)):
        # Get data from Temp
        history = x.pick(x.Temp, ('history', key)) or deque(maxlen=10)
        if len(history) == 0:
            x.put(x.Temp, ('history', key), history)

        # Update the backup data
        history.append((m.msgcode, m.sid, m.gid, m.time, m.msgid))

        # Prepare data for scam or spam detect
        histories[kind]['all'] = history
        for hc, hs, hg, ht, hi in reversed(history):         # Conditions
            if ht <=m.time -ts:                              # 1: time window
                break                                        
            if (hs ==m.sid) if kind =='g' else (hg !=m.gid): # 2: match id
                if hc ==m.msgcode:                             # 3: same msg
                    histories[kind]['sames'].add(hi if kind =='g' else m.gid)
                if ht >m.time -td:                           # 3: not same msg & tight time window
                    histories[kind]['diffs'].add(hi)

    return histories


def _detect_scam_content(m:GroupMessage, groups, x:Context= x):
    # To judge on different diversity, you can use the warning score.
    warn = 0

    # Diversity 1: User Credit
    warn += 14 if m.trust ==-1 else 0
    warn += 3 if m.same ==f"用户{m.sid}" else 0
    warn += 3 if "defalut-avatars" in m.sava else 0 

    # Diversity 2: Content
    if m.type in "text":
        if x.REM['defender_drive_search'].search(m.mcomsg):
            warn += 17
        if tool.has_external_link(m.mcomsg):
            warn += 14
        if m.aicheck ==0:
            warn -= 5

    # Diversity 3: Image
    # elif msgx["mode"] in 'image':
    #     pic_bytes = await c.tool.get_yunhu_picture(msgx['msgco'].get('imageUrl'))
    #     if pic_bytes:
    #         pic = Image.open(c.io.BytesIO(pic_bytes))
    #         warn += 17 if pyrxing.read_barcode(pic) else 0 # QRCode Inclueded

    # Final Grade settlement.
    if warn >=15:
        raise Hate("[Special] 诈骗", level= 2 if warn >=20 else 1)

    buttons = [[
        {'text': "uid",  'actionType': 2, 'value': m.sid},
        {'text': "gids", 'actionType': 2, 'value': f"{groups}"},
    ]]
    x.yh.Send.To("group", x.env.SAFEGROUPS).Html(
        "<detail><summary>不熟人员之群发，请管理员审核</summary>"
        f"发送人：{m.same}({m.sid})<br>涉及群：{groups}<br>内容：{m.mcomsg}<br>系统打分：{warn}<br><br>"
        "（暂未自动拉黑；打分大于15则很可疑；可在控制台撤回其消息（指令：/key））</detail>"
    ).Buttons(buttons)


def _detect_spam_content(msg):
    msglen = len(msg)
    if msglen <=20:
        return

    # Algorithm: Divide msg in half and detect similarity
    mid = msglen // 2
    score = fuzz.ratio(msg[:mid], msg[mid:])
    for (scorelv, msglenmed, msglenmin) in [(95,0,0),(89,100,0),(84,200,100)]:
        level = sorted([msglenmin, msglenmed, msglen]).index(msglen)
        if score >=scorelv and level >0:
            raise Hate("[Special] 刷屏", level= 1)

    # Prevent enter
    if "\n" in msg:
        counts = [len(line) for line in msg.split("\n")]
        med = sorted(counts)[len(counts)//2]
        if med<=5:
            return 2

    return 0

def _repeat(records, m):
    return [r for r in records if r['time'] >m.time -15 and r['sid'] ==m.sid]

# --------------------------------
# Erase and Punish. --------------

async def _ban(m):
    resp = await x.yh.Api.call("yunhu.ban", group_id= m.gid, user_id= m.sid, duration= 21600)
    if resp['retcode'] == 0:
        await m.ep.reply("15s + 4disobey -> banned.")


def _not_spam(m:GroupMessage, records):
    if len(records) <1:
        return True

    # Condition: Same people, time interval < 10s: spam
    if m.time - records[-1]['time'] <10 and m.sid == records[-1]['sid']:
        return False
    else:
        return True


async def _show_msg(m:GroupMessage, res, why, erase= True, x:Context= x):
    if not res:
        return

    try:
        reply, kind = x.random.choice(res)
        reply = tool.replaces(reply, {
            'name': x.escape(m.same, (kind=="Html")),
            'uid':  x.escape(m.sid,  (kind=="Html")),
            'why':  x.escape(why,    (kind=="Html")),
        })

        if not erase:
            reply = reply + "\n※ 测试中，未撤回消息" # 正式版：本次从宽处理，未撤回消息，请勿再次违规

        if True:   # Will write in the future.
            buttons = [[{'text': "误报反馈", 'actionType': 1, 'url': _url(m, why)}]]
        else:
            buttons = [[]]

        await m.ep.reply(reply.strip(), kind, via=[('Buttons', buttons)])

    except Exception:
        x.logger.error("[defender.py/_show_msg] Unexpected error.", exc_info=True)

def _url(m:GroupMessage, why):
    reason = tool.encode64(why)
    msg = tool.encode64(m.mcomsg)
    uid = tool.encode64(m.sid)
    gid = tool.encode64(m.gid)
    return f"{x.env.SERVICEURL}/os/false-alarm?w={msg}&x={reason}&y={uid}&z={gid}"


async def _show_msg_user(m:GroupMessage, res, why, detail, x:Context= x):
    if not res:
        return
    detail = detail or  {}
    
    try:
        send_tasks = []
        for i, (reto, reply, kind) in enumerate(res, start=1):

            why = f"{why}{detail.get('word', '')}"
            reply = tool.replaces(reply, {
                'name': x.escape(m.same, (kind=="Html")),
                'uid':  x.escape(m.sid,  (kind=="Html")),
                'why':  x.escape(why,    (kind=="Html")),
                'say':  x.escape(m.msg,  (kind=="Html")),
            })
            reto = m.sid if reto =="{uid}" else reto

            send_tasks.append(getattr(x.yh.Send.To(reto), kind)(reply))

            if i%5==0:
                await asyncio.gather(*send_tasks, return_exceptions=True)
                send_tasks = []
                await asyncio.sleep(1)

        if send_tasks:
            await asyncio.gather(*send_tasks, return_exceptions=True)

    except Exception:
        x.logger.error("[defender.py/_show_msg_user] Unexpected error.", exc_info=True)


async def _delete_bot(m:GroupMessage, x:Context= x):
    tasks = []
    await asyncio.sleep(2)

    try:
        msgids = await turn.semsg(
            m.gid, msgid= m.msgid, after= 5, 
            style= "id", 
            filt= lambda msg, g: (
                msg.get("senderType") == "bot"
                and msg.get("senderId") not in x.env.SAFEBOTS
            )
        )

        for msgid, group in msgids:
            tasks.append(x.yh.Api.call(
                "yunhu.recall", msg_id= msgid, 
                chat_id= group, chat_type= "group"
            ))

        await asyncio.gather(*tasks, return_exceptions=True)

    except Exception:
        x.logger.error("[defender.py/_delete_bot] Unexpected error.", exc_info=True)


def _recorder(m:GroupMessage, records, why, x:Context= x):
    try:
        records.append({
            'time'  : m.time,
            'msgid' : m.msgid,
            'sid'   : m.sid,
            'reason': why
        })

        if len(records) > 20:
            del records[:-20]

    except Exception:
        x.logger.error("[defender.py/_recorder] Unexpected error.", exc_info=True)

        
# --------------------------------
# Other Detections. --------------

async def newman(judges, gid, uid, ep):
    people, online, every = judges['avator'], judges['date'], judges['answer']

    if every:
        await x.yh.Api.call("yunhu.ban", group_id= gid, user_id= uid, duration= 43200)
        
    if people:
        name = ep.get_raw()['event']['nickname']
        url = ep.get_raw()['event']['avatarUrl']
        if name==f"用户{uid}" and "defalut-avatars" in url: # As you see, the offical had misspelled 'default'. So silly!
            resp = await x.yh.Api.call("yunhu.kick", group_id= gid, user_id= uid)
            if resp.get('retcode', -1) !=0:
                await x.yh.Api.call("yunhu.ban", group_id= gid, user_id= uid, duration= -1)
            await ep.reply("※ 此进群用户为默认昵称、默认头像，请谨慎甄别")

    if online:
        resp = await x.yh.Api.get_user_info(uid)
        if resp['yunhu_raw']['data']['user'].get('onLineDay', 0) <5:
            await x.yh.Api.call("yunhu.ban", group_id= gid, user_id= uid, duration= -1)
            await ep.reply("※ 此进群用户在线天数不足，请谨慎甄别")
