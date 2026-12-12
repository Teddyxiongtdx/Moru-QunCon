# show.py
from .context import x, Context, r, Event

# --------------------------------
# Link Render. -------------------

async def show_links(m, links, must_show=False):
    if not links:
        if must_show:
            await m.ep.reply("Link not found. Quote another msg?")
        return

    meta = max((link_kinds[k] for _, k in links), key=lambda m: m['priority'])
    label = len(links) if meta['label'] == "{len}" else meta['label']
    if not must_show and meta['priority'] <3:
        return
    
    await m.ep.reply(
        '<details style="margin:4px 0;">\n<summary style="color:#0099cc;font-weight:500;">发现链接'
        f'<span style="{summary_style.format(c= meta["color"])}">{label}</span></summary>'
        f'<ol style="margin:6px 0 6px 24px;padding:0;">{"".join(_show_item(l, k) for l, k in links)}'
        '</ol></details>'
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
link_style = "display:inline-flex;padding:2px 8px;border-radius:99px;background:{c};color:#fff;text-decoration:none;margin-left:6px;"
summary_style = "background:{c};color:#fff;border-radius:99px;padding:2px 6px;margin:0 4px;"