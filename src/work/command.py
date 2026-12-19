# command.py
from .context import x, Context, Event, GroupMessage, UserMessage
from .ai import ai
from . import tool, show
import asyncio
from functools import partial

# --------------------------------
# 1. Entrance to the cmds. -------

async def group(m:GroupMessage, gs):
    try:
        if m.super in ["administrator","owner"]:
            commands = {
                '/drop':  partial(_drop, gs=gs),
                '/test':  partial(_test, gs=gs),
                '/ban':   partial(_punish, api_name="yunhu.ban", timese=True),
                '/kick':  partial(_punish, api_name="yunhu.kick"),
                '/unban': partial(_punish, api_name="yunhu.unban"),
                '/link':  partial(link, msg= m.parent),
                '/ad':    partial(link, msg= m.parent),
                '/token': _token,
                '/hot':   _hot,
                '/!':     _no_command,
                '/！':    _no_command,
            }
            fun = commands.get(m.msg.split(" ", maxsplit= 1)[0])
            if fun:
                await fun(m)
                return True

        # Caution: if command add in the future, make sure that it cannot contain wg partten.
        if await help_reply(m):
            return True
        
    except Exception:
        x.logger.error("[command.py/group] Unexpected error.", exc_info=True)


async def user(m:UserMessage):
    try:
        if m.msg =="/ai" and m.uid ==x.env.MY:
            await _ai(m)

        if await help_reply(m):
            return True

        if m.msg.count("www.yhchat.com/c/p/")==1:
            await m.ep.reply(f"<yunhu://post-detail?id={m.msg.split('/c/p/')[1]}>", "Markdown")
            return True
        
    except Exception:
        x.logger.error("[command.py/user] Unexpected error.", exc_info=True)


# --------------------------------
# Basic Tools. -------------------

async def _token(m):
    # # When Accident happens, use this. 
    # if m.sid != x.env.MY:
    #     return
    if m.gid not in x.env.SAFEGROUPS:
        return
    await m.ep.reply(f"{tool.token_generate()}\n Pls use in 15 min. \n Page: ")

async def _hot(m):
    await m.ep.reply("hot.")
    # counts = sdk.MsgCounter.get_summary("yunhu", gid=gid, reply="details")
    # logger.debug(f"{counts}")
    # await send("报告生成中", gid)
    # report = await asyncio.to_thread(tool_hotreport.report, gid, counts)
    # await sdk.adapter.get("yunhu").Send.To("user", sid).File(report.encode("utf-8"),filename="report.html") # type: ignore
    # await send("报告已发送到私信", gid)

async def _drop(m, gs):
    reply = tool.kill_records_html(gs['records'])
    await m.ep.reply(reply, "Html")

async def _test(m: GroupMessage, gs):
    if m.sid != x.env.MY:
        return
    
    counter = x.sdk.module.get("YunhuMsgCounter")

    # 排行
    results = []
    results.append(await counter.rank_groups("yunhu", days=7, limit=10))
    results.append(await counter.rank_group_members("yunhu", gid=m.gid, days=1, limit=10))
    results.append(await counter.rank_platform_members("yunhu", days=30, limit=20))
    results.append(await counter.ranking("members", "yunhu", days=7, limit=10, gid=m.gid))

    # 进退群
    results.append(await counter.get_enter("yunhu", uid=m.sid, gid=m.gid))   # -> 3
    results.append(await counter.get_leave("yunhu", uid=m.sid, gid=m.gid))   # -> 1
    results.append(await counter.member_changes("yunhu", gid=m.gid))
    results.append(await counter.group_changes("yunhu"))

    for r in results:
        await m.ep.reply(r)
        asyncio.sleep(1)

async def _no_command(m):
    await m.ep.reply("Use Murexide Instead. 第三方云湖过于强大，所以本指令已删除，感谢理解。")

async def link(m, msg, must_show= True):
    links = await tool.pick_links(msg)
    if must_show and (not links): 
        links = await tool.pick_links(await _all_content(m))
    await show.show_links(m, links, must_show)

async def _all_content(m):
    resp = await x.yh.Api.call(
        "yunhu.get_messages", 
        chat_id= m.gid, chat_type= "group", 
        message= m.parentid, before= 1
    )
    history = resp['yunhu_raw']['data']['list']

    if history:
        return history[0].get('content', {}).get('text', 'safe')
    else:
        return ""
    

# --------------------------------
# Punish. ------------------------

async def _punish(m, api_name, timese=False):
    words = x.REM['mention'].sub("@ ", m.msg).split()
    ats = list(m.mco.get('at', []))
    amount, extra = None, {}

    for w in words:
        try:
            n = int(w)
            if n > 999999:
                ats.append(w)
            else:
                amount = n
        except ValueError:
            continue
    if not ats:
        return
    
    if timese:
        if amount not in [600, 3600, 21600, 43200, -1]:
            await m.ep.reply("600:10min 3600:1h 21600:6h 43200:12h -1:ever\nUse/unban to unban.")
            return
        extra = {'duration': amount}

    for i in range(0, len(ats), 3):
        batch = ats[i:i+3]
        tasks = [
            x.yh.Api.call(api_name, group_id=m.gid, user_id=str(at), **extra)
            for at in batch
        ]
        resps = await asyncio.gather(*tasks)
        for resp in resps:
            x.logger.warning(resp)
            if resp.get('retcode') !=0:
                await m.ep.reply("Failed, maybe beacuse of permission?")
                return
        await asyncio.sleep(1)

    await m.ep.reply(f"To {ats}")

# --------------------------------
# Help and Reply. ----------------

async def help_reply(m:GroupMessage|UserMessage):
    helps = {
        '/qg': help,
        '/QunCon': help,
        '/群规': help,
        '/law': _law,
        '/ping': _ping,
        '/ver': _ver,
    }
    fun = helps.get(m.msg.rstrip())
    if fun:
        await fun(m)
        return True

async def help(m):
    await m.ep.reply(
        '<a href="https://www.yhchat.com/c/p/47275"><img src="https://chat-img.jwznb.com/'
        '9fcc42a0aec266cd2a563c975f3c7204.png" style="max-width:200px;"></a>', "Html"
    )

async def _law(m):
    await m.ep.reply(
        '<a href="https://www.yhchat.com/c/p/47292"><img src="https://chat-img.jwznb.com/' 
        '6b075c9ca55a503c6131e4eb7c725a65.png" style="max-width:200px;"></a>', "Html"
    )

async def _ping(m):
    if m.ep.is_group_message():
        return
    await m.ep.reply("/pong")

async def _ver(m):
    await m.ep.reply(f"Bot version: {x.env.VERSION}")


# --------------------------------
# Ai. ----------------------------

async def _ai(m:UserMessage):
    msgs = await m.ep.collect([
        {'key': "name", 'prompt': "请输入转述名称，参考值：default"},
        {'key': "url", 'prompt': "请输入OpenAi格式的base_url"},
        {'key': "key", 'prompt': "请输入apikey"},
        {'key': "model", 'prompt': "请输入模型名称（如：mimo-v2.5）"},
        {'key': "timeout", 'prompt': "请输入超时，参考值：3.0"},
    ])
    if not msgs:
        return
    
    url = msgs.get('url')
    key = msgs.get('key')
    model = msgs.get('model')
    name = msgs.get('name')
    timeout = msgs.get('timeout')
    if not (url and key and model and name and timeout):
        return

    ai.load(name, model, url, key, timeout= float(timeout))
    await m.ep.reply('Success.')


# async def reply2467(c, msg, yhid, chat="group", ginfo=None, info=None, ep=None) -> int:
#     # if cmdid in [2467,2585]:
#     if ep is None:
#         return 0

#     # —— 1. 命令分类 ——
#     to_change = msg.startswith("/修改群设置")
#     to_view = msg == "/查看群设置"
#     to_set = msg in ("/群设置", "/设置")
#     if not (to_change or to_view or to_set):
#         return 0

#     # —— 2. 数据准备（三命令公共）——
#     permission = {("member", "group"): 2, ("member", "user"): 0, ("admin", "user"): 2}
#     if chat == "group" and ginfo:
#         gid = yhid
#         mask = permission.get((ginfo["slv"], chat), 3)
#         groupset = ginfo["groupset"]
#     else:
#         data = await ep.collect([{"key": "gid", "prompt": "请输入群号"}])
#         if not data:
#             return 0
#         gid = data.get("gid")
#         mask = permission.get((c.GS.get(gid, {}).get(yhid, "user"), chat), 3)
#         groupset = (await c.getset(gid))[0]
#     setitems = c.setting.SETITEMS
#     can_view = bool(mask & 2)
#     can_change = bool(mask & 1)

#     # —— 3. 查看阶段（/查看群设置 与 /群设置、/设置 共用）——
#     if to_view or to_set:
#         if can_view:
#             await c.send(c.setting.setting_html(groupset), yhid, chat=chat, kind="html")
#         else:
#             await c.send("无权限，请在群内查看群设置", yhid, chat=chat, kind="text")
#             return 1

#     # —— 4. 修改阶段（/修改群设置 与 /群设置、/设置 共用）——
#     if to_change or to_set:
#         if not can_change:
#             return 1

#         # 4.1 解析命令行里可能自带的 key / value
#         key, value = None, None
#         if to_change:
#             parts = msg.split()
#             if len(parts) > 1 and parts[1] in setitems:
#                 key = parts[1]
#                 if len(parts) >= 3:
#                     value = parts[2]

#         # 4.2 /群设置、/设置 多一步询问
#         if to_set:
#             if not await ep.confirm("是否需要调整群设置？(是/否)"):
#                 await c.send("收到", yhid, chat=chat, kind="text")
#                 return 1

#         # 4.3 命令行已带全参数 → 直接改；否则按需 collect
#         if key is not None and value is not None:
#             reply = await c.setting.change(c, key, value, groupset, gid)
#         else:
#             fields = []
#             if key is None:
#                 fields.append({
#                     "key":"setting",
#                     "prompt":"请输入你要调整的设置项",
#                     "validator": lambda e: e.get_text() in setitems
#                 })
#             fields.append({"key": "change", "prompt": "此项调整为？"})
#             data = await ep.collect(fields)
#             if not data:
#                 return 0
#             setting = key or data.get("setting", "")
#             reply = await c.setting.change(c, setting, data.get("change", ""), groupset, gid)
#         await c.send(reply, yhid, chat=chat, kind="text")

#     return 1