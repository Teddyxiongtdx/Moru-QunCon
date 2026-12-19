# show.py
from .context import x, Context, Event
from . import tool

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
        'time.date':  x.datetime.now().strftime("%Y/%m/%d"),
        'time.time':  x.datetime.now().strftime("%H:%M:%S"),
    })
    if killed:
        reply = reply + "※ 此进群用户被云湖核心统一隔离，请谨慎甄别"

    await ep.reply(reply.strip(), kind, at_users= [uid] if at else None)

async def build_group_rank_html(m, day, top_n=10):
    counter = x.sdk.module.get('YunhuMsgCounter')
    group_rank = await counter.rank_groups('yunhu', days= day)
    sayer_rank = await counter.rank_group_members('yunhu', gid= m.gid, days= day)

    group_data = next((i for i in group_rank if i.get('gid') ==m.gid), None)
    if not group_data:
        await m.ep.reply("No msg founded.")
        return

    group_msg  = group_data['count']
    group_rank = group_data['rank']

    if group_rank == 1:
        gap_text = "已是第 1 名"
    else:
        prev_data = next((x for x in group_rank if x['rank'] ==group_rank -1), None)
        if prev_data:
            gap = prev_data['count'] - group_msg
            gap_text = f"距上一名还差 <b>{gap}</b> 条消息"
        else:
            gap_text = ""

    rank_html = (
        f'<span style="background:#0099cc;color:#fff;'
        f'border-radius:99px;padding:2px 6px;margin:0 4px;">#{group_rank}</span>'
    )

    speaker = sorted(
        sayer_rank,
        key=lambda x: x.get('rank', 10**9)
    )[:top_n]

    if speaker:
        speaker_items = "".join(
            f'<li>第 {x.html.escape(str(s.get('rank')))} 名 · '
            f'uid {x.html.escape(str(s.get('uid')))} · '
            f'发言 <b>{x.html.escape(str(s.get('count')))}</b> 条</li>'
            for s in speaker
        )
    else:
        speaker_items = "<li>暂无发言人数据</li>"

    # 5. 生成 HTML 消息
    reply = f'''<details style="margin:4px 0;">
<summary style="color:#0099cc;font-weight:500;">本群消息数 {group_msg} · 活跃人数 {len(sayer_rank)} · 排名 {rank_html}</summary>
<ol style="margin:6px 0 6px 24px;padding:0;">
<li>{gap_text}</li>
<li>前10用户发言情况<ol style="margin:4px 0 4px 20px;padding:0;">{speaker_items}</ol></li>
</ol></details>'''

    await m.ep.reply(reply, "Html")
