# show.py
from .context import x, Context, Event
from . import tool, turn
from datetime import datetime, timezone, timedelta
import asyncio

# --------------------------------
# Link Render. -------------------

async def show_links(m, links, must_show=False):
    if not links:
        if must_show:
            await m.ep.reply("Link not found. Quote another msg?")
        return

    meta = max((link_kinds[k] for _, k in links), key=lambda m: m['priority'])
    label = len(links) if meta['label'] == "{len}" else meta['label']
    if not must_show and meta['priority'] in (1,2,5):
        return
    
    await m.ep.reply(
        f'<details style="margin:4px 0;">\n<summary style="color:{meta["color"]};font-weight:500;">发现链接'
        f'<span style="{summary_style.format(c= meta["color"])}">{label}</span></summary>'
        f'<ol style="margin:6px 0 6px 24px;padding:0;">{"".join(_show_item(l, k) for l, k in links)}'
        '</ol></details>', "Html"
    )

def _show_item(link, kind):
    meta = link_kinds[kind]
    text, badge = link, meta["symbol"]
    for marker in ("post-detail?id=", "www.yhchat.com/c/p/"):
        if marker in link:
            text, badge = "云湖文章", link.split(marker, 1)[1]
            break

    return f'<li>{text}<a href="{link}" style="{link_style.format(c= meta["color"])}">{badge}</a></li>'

link_kinds = {
    "default":     {"priority": 1, "color": "#0099cc", "label": "{len}", "symbol": "➔"},
    "share_alley": {"priority": 2, "color": "#0099cc", "label": "社区分享", "symbol": "➔"},
    "share_group": {"priority": 3, "color": "#0099cc", "label": "群聊分享", "symbol": "➔"},
    "sdk_ad":      {"priority": 4, "color": "#cc77cc", "label": "变现广告", "symbol": "➔"},
    "outer":       {"priority": 5, "color": "#cc7777", "label": "外部链接", "symbol": "➔"},
    "unknown":     {"priority": 6, "color": "#ddaa77", "label": "外部未知链接", "symbol": "➔"},
    "warn":        {"priority": 7, "color": "#cc2222", "label": "危险链接", "symbol": "❌️"},
}
link_style = "color: {c};text-decoration: none;margin-left: 6px;"
summary_style = "background:{c};color:#fff;border-radius:99px;padding:2px 6px;margin:0 4px;"


# --------------------------------
# Param Responser. ---------------

async def dlt_lot(uids, gids):
    tasks = []
    ids = await turn.semsg(gids, uids, before= 100, page=3, style= "id")
    x.logger.info(f"{gids}, {uids}, {ids}")
    for i, id in enumerate(ids, start=1):
        tasks.append(x.yh.Api.call("yunhu.recall", msg_id= id[0], chat_id= id[1], chat_type= "group"))
        if i%5==0:
            await asyncio.gather(*tasks, return_exceptions= True)
            tasks = []
            await asyncio.sleep(0.4)
    if tasks:
        await asyncio.gather(*tasks, return_exceptions= True)

    return ids


async def yh_board(board, ttype, chat_id, chat_type= "group"):
    await x.yh.Send.To(chat_type, chat_id).Board(board, content_type= ttype.lower())

async def group_boards(m, boards):
    if len(boards)<=1:
        return
    
    history = x.pick(x.Temp, ('history', m.gid))
    if not history or any(s[0] =="board" for s in history):
        return
    
    history.append(("board", m.sid, m.gid, m.time, m.msgid))
    
    reply, kind = x.random.choice(boards)
    await yh_board(reply, kind, m.gid)


async def member_movement(gid, uid, ep:Event, messages, killed=False):
    raw = ep.get_raw()["event"]
    if not messages:
        return

    reply, kind = x.random.choice(messages)
    at = "@{uid}" in reply
    reply = tool.replaces(reply, {
        'name': x.escape(raw["nickname"],  (kind=="Html")),
        'uid':  x.escape(uid,              (kind=="Html")),
        'url':  raw['avatarUrl'],
        'count': await x.sdk.module.get("YunhuMsgCounter").get_enter("yunhu", uid= uid, gid= gid),
        'time.date':  x.datetime.now().strftime("%Y/%m/%d"),
        'time.time':  x.datetime.now().strftime("%H:%M:%S"),
    })
    if killed:
        reply = reply + "※ 此进群用户被云湖核心统一隔离，请谨慎甄别"

    await ep.reply(reply.strip(), kind, at_users= [uid] if at else None)


async def build_group_rank_html(m, day, top_n=10):
    counter = x.sdk.module.get('YunhuMsgCounter')
    group_data = await counter.rank_groups('yunhu', days= day)
    sayer_data = await counter.rank_group_members('yunhu', gid= m.gid, days= day)

    group_this = next((i for i in group_data if i.get('gid') ==m.gid), None)
    if not group_data:
        await m.ep.reply("No msg founded.")
        return

    group_msg  = group_this['count']
    group_rank = group_this['rank']
    above_data = next((x for x in group_data if x['rank'] ==group_rank -1), None)
    gap = above_data['count'] -group_msg if above_data else 0

    speaker = sorted(sayer_data, key=lambda x: x.get('rank', float('inf')))[:top_n]
    if speaker:
        speaker_items = "".join(
            f'<li>第 {s.get('rank')} 名 · {s.get('uid')} · 发言 <b>{s.get('count')}</b> 条</li>'
            for s in speaker
        )
    else:
        speaker_items = "<li>No one speak ...</li>"

    await m.ep.reply(
        '<details style="margin:4px 0;"><summary style="color:#0099cc;font-weight:500;">'
        f'Msg {group_msg} · People {len(sayer_data)} · Top #{group_rank}</summary>'
        f'<ol style="margin:6px 0 6px 24px;padding:0;"><li>距上一名还差 <b>{gap}</b> 条消息</li>'
        f'<li>TOP 10<ol style="margin:4px 0 4px 20px;padding:0;">{speaker_items}</ol></li>'
        '</ol></details>', "Html"
    )

async def build_defender_records_html(m, records):
    if not records:
        m.ep.reply("No dlt history.")

    rows_html = []
    for rec in records:
        sid = rec.get('sid', "")
        t = rec.get('time', 0)
        time_str = datetime.fromtimestamp(t, tz=timezone(timedelta(hours=8))).strftime('%m/%d %H:%M')
        reason = x.html.escape(rec.get('reason', ""))
        rows_html.append(
            '<tr style="border-bottom: 2px solid #ccc;">\n'
            f'<td style="padding: 12px 8px; border: 1px solid #ccc;">{sid}<br>{time_str}</td>\n'
            f'<td style="padding: 12px 8px; border: 1px solid #ccc;">{reason}</td>\n</tr>'
        )
    
    await m.ep.reply(
        '<details><summary style="color:#0099cc; font-weight:500;">撤回记录</summary><div style="overflow'
        '-x: auto; -webkit-overflow-scrolling: touch;"><table style="border-collapse:collapse; width:100%;'
        'margin:12px 0;table-layout:fixed;"><thead><tr style="background-color:#e0f7ff; font-weight:500;">'
        '<th style="padding:12px 8px;border:1px solid #ccc;text-align:left;">撤回者ID<br>撤回时间</th><th '
        'style="padding:12px 8px;border:1px solid #ccc;text-align:left;">撤回原因</th></tr></thead><tbody>'
        f'{chr(10).join(rows_html)}</tbody></table></div></details>', "Html"
    )