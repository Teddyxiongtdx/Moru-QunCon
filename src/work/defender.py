# defender.py
from .context import x, Context, Event, GroupMessage
from .ai import ai
from . import tool, turn
import asyncio
import zlib
from collections import deque
from rapidfuzz import fuzz
import base64

# --------------------------------
# Root Defender. -----------------

async def root(m, method, gs, ss):
    gs_defender = gs['setting']['defender']
    ss_credit = ss['credit']

    try:
        if method =="user":
            return _detect_user_risk(m, gs_defender, ss_credit)
        else:
            return await _detect_content_risk(m, gs_defender, ss_credit)

    except Hate as e:
        info = {
            'e': e, 
            'deal': gs['setting']['information']['deal'], 
            'records': gs['records']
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

def _detect_user_risk(m:GroupMessage, gs, credit, x:Context= x):
    # Group-V-user should be passed first.
    if m.sid in gs['userV']:
        return True

    # And let's detect the ad content.
    if m.textual:
        msg = m.mcomsg.replace(r"\/", "/")   # prevent escape

        if   gs['Mad'] and tool.have_sdk_ad(msg):
            raise Hate("[AD] 发现变现广告")
        
        elif gs['Gad'] and tool.have_group_link(msg):
            raise Hate("[AD] 本群不允许群宣传")
        
        elif gs['Sad'] and tool.have_alley_link(msg):
            raise Hate("[AD] 本群不允许社区宣传")

    # Then S-user can be passed.
    if m.sid in gs['userS']:
        return True
    if credit >20 and gs['cloudS']:
        return True

    # And F-user should be blocked
    if m.sid in gs['userF']:
        raise Hate("[Isolate] 用户被本群隔离")
    if credit <0 and gs['cloudF']:
        raise Hate("<Yunhu-Core> 用户被云湖核心统一隔离")


async def _detect_content_risk(m:GroupMessage, gs, credit, x:Context= x):
    # First, let's check content.
    if m.textual:
        # word detect
        if  any(w in m.mcomsg            for w in gs['wordV']['wd']) or \
            any(x.re.search(p, m.mcomsg) for p in gs['wordV']['zz']):
            pass
        else:
            for w in gs['wordF']['wd']:
                if w in m.mcomsg:
                    raise Hate("<Word> 违禁词", level= 1, detail= {'word': w})
            for p in gs['wordF']['zz']:
                if x.re.search(p, m.mcomsg):
                    raise Hate("<Word> 违禁词", level= 1, detail= {'word': p})
            # In reality, showing the banned word directly may let user escape it too easily.
            # And when user asks for help, admin can tell him the word by using setting permission.
            ap = await _detect_ai(m, gs)
    
    # Second, let's check frequent.
    histories = _detect_frequent(m)

    if gs['scam']:   # s-scam(lost money)
        scam_g = histories['s']['sames']
        if len(scam_g)>=3 and credit<20:         # >=3 within this group
            _detect_scam_content(m, credit, scam_g, ap)

    if gs['spam']:   # g-spam(so much msg)
        sames, diffs = histories['g']['sames'], histories['g']['diffs']
        if   len(sames) >=6 or len(diffs) >=6:   # >=6 within this msg
            raise Hate("[Special] 刷屏")
        elif len(sames) >=4 or len(diffs) >=4:   # >=4 within this msg
            raise Hate("[Special] 疑似刷屏", level= 1)

        if m.textual:
            _detect_spam_content(m.msg)


# --------------------------------
# Related Detect Function. -------

async def _detect_ai(m:GroupMessage, gs):
    ai_points = x.pick(x.Temp, ('ai_point', m.gid), {})
    if len(ai_points) ==0:
        x.put(x.Temp, ('ai_point', m.gid), ai_points)

    # Get detail.
    result = await ai.check_content(m.mcomsg, m.parent)

    # Testing code, remove in formal version.
    if result !=0:
        x.yh.Send.To("user", x.env.MY).Text(f"{m.gid}: {m.mcomsg} -> {result}")
    
    cate, point = ai_points.get(m.sid, [0, 0])

    # Calculate new cate and point
    if result ==0:
        if point >0:
            ai_points[m.sid] = [cate, point -1]  # Safe content: fall back.
    elif result == cate or cate == 0:
        ai_points[m.sid] = [result, point +1]  # Unsafe content: rise up.
    else:
        ai_points[m.sid] = [result, 1]     # Different category: change category.

    if point >=3:
        safe, label = {
            2: ("pron", "色情"),
            3: ("abuse", "骂人"),
            4: ("sense", "敏感"),
        }.get(cate, ("safe", ""))
        if safe !="safe" and gs.get(safe):
            raise Hate(f"<Ai> {label}", level=1)

    return result


def _detect_frequent(m:GroupMessage):
    # Prepare data.
    msgcode = zlib.adler32(m.mcomsg.encode())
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
        history.append((msgcode, m.sid, m.gid, m.time, m.msgid))

        # Prepare data for scam or spam detect
        histories[kind]['all'] = history
        for hc, hs, hg, ht, hi in reversed(history):         # Conditions
            if ht <= m.time -ts:                             # 1: time window
                break                                        
            if (hs ==m.sid) if kind =='g' else (hg !=m.gid): # 2: match id
                if hc ==msgcode:                             # 3: same msg
                    histories[kind]['sames'].add(hi if kind =='g' else m.gid)
                if ht >m.time -td:                           # 3: not same msg & tight time window
                    histories[kind]['diffs'].add(hi)

    return histories


def _detect_scam_content(m:GroupMessage, credit, groups, ap, x:Context= x):
    # To judge on different diversity, you can use the warning score.
    warn = 0

    # Diversity 1: User Credit
    warn += 14 if credit<0 else 0
    warn += 3 if m.same ==f"用户{m.sid}" else 0
    warn += 3 if "defalut-avatars" in m.sava else 0 

    # Diversity 2: Content
    if m.type in "text":
        if x.REM['defender_drive_search'].search(m.mcomsg):
            warn += 17
        if tool.has_external_link(m.mcomsg):
            warn += 14
        if ap ==1:
            warn += 9

    # Diversity 3: Image
    # elif msgx["mode"] in 'image':
    #     pic_bytes = await c.tool.get_yunhu_picture(msgx['msgco'].get('imageUrl'))
    #     if pic_bytes:
    #         pic = Image.open(c.io.BytesIO(pic_bytes))
    #         warn += 17 if pyrxing.read_barcode(pic) else 0 # QRCode Inclueded

    # Final Grade settlement.
    if warn >15:
        raise Hate("[Special] 诈骗", level= 2 if warn >20 else 1)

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
    people, online, every = judges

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
