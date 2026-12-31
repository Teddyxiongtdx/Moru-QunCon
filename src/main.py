# main.py
import asyncio
from work.context import x, Context, message, command, notice, Event, GroupMessage, UserMessage
from work.ai import ai
from work import setting, defender, command, web, tool, show
from types import SimpleNamespace

# --------------------------------
# 1. Initialize. -----------------

@x.sdk.lifecycle.on("core.init.complete")
async def fundo_execution(ep:Event):
    x.yh = x.r.adapter.get('yunhu')
    x.GList = await x.db.aget('GList', [])

    ai.load(**x.env.AI)
    await ai.start_s()

    x.logger.warning("[main.py/Init] init.complete")
    await x.yh.Send.To("group", x.env.MYGROUP).Text("init.complete")

# --------------------------------
# 2. Settings. -------------------

@notice.on_notice()
async def fundo_notice_setting(ep:Event):
    if ep.get('detail_type') !="yunhu_bot_setting":
        return

    await setting.fundo_notice_setting(ep)

# --------------------------------
# 3. Msg. ------------------------

@message.on_group_message()
async def fundo_normal_group_response(ep:Event):
    m = await GroupMessage.load(ep, setting.get_gs, setting.get_us)

    # Check: Sender.
    if await defender.root(m, "user") ==False:
        return

    # Command: Group.
    if await command.group(m, m.gs):
        return 

    # Check: Content.
    if await defender.root(m, "msg") ==False:
        return

    # Command: Link.
    await command.link(m, m.msg, must_show= False)

    # Final Process.
    if m.gs['lead'] !=m.sid and m.super =="owner":
        m.gs['lead'] = m.sid
    x.logger.info(f"{m.sid}.credit: {m.ss['credit']}")
    await setting.us_update(m.ss, m)
    
    await show.group_boards(m, m.gs['setting']['information']['boards'])

@message.on_private_message()
async def fundo_private_response(ep:Event):
    await command.user(UserMessage.load(ep))

# --------------------------------
# 4. Join and Leave. -------------

@notice.on_group_increase()
async def fundo_group_join(ep: Event):
    gid = ep.get_group_id()
    uid = ep.get_user_id()
    gs = await setting.get_gs(gid)
    ss = await setting.get_us(uid)

    kill = ss['credit'] <0
    await show.member_movement(gid, uid, ep, gs['setting']['information']['welcomes'], kill)

    if kill and gs['setting']['information']['judges']['black']:
        await x.yh.Api.call("yunhu.kick", group_id= gid, user_id= uid)
    else:
        await defender.newman(gs['setting']['information']['judges'], gid, uid, ep)

@notice.on_group_decrease()
async def fundo_group_leave(ep: Event):
    gid = ep.get_group_id()
    uid = ep.get_user_id()
    gs = await setting.get_gs(gid)
    
    await show.member_movement(gid, uid, ep, gs['setting']['information']['leaves'])

# --------------------------------
# 5. Other Notices ---------------

@notice.on_notice()
async def fundo_buttons(ep: Event):
    if ep.get('detail_type')!="yunhu_button_click":
        return

@notice.on_friend_add()
async def fundo_introduce_botself(ep: Event):
    await command.help(SimpleNamespace(ep=ep))


# --------------------------------
# 6. Black -----------------------

async def fundo_ub(ep, *, action, op, work, info=""):
    uid = ep['data']['userId']
    us = await setting.get_us(uid)
    new_credit = work(us['credit'])
    if new_credit != us['credit']:
        us['credit'] = new_credit
        await setting.us_write(us, uid)

    await x.yh.Send.To("group", x.env.SAFEGROUP).Html(
        f'<details><summary style="color:#0066cc;">{uid} {action}</summary>'
        f'<div style="padding:10px;border-left:2px solid #0066cc;">处理操作：{op}黑名单<br>'
        f'处理人员：{uid}{info}</div></details>'
    )

@x.sdk.lifecycle.on("unified_blacklist.new")
async def on_new(ep):
    ids = await show.dlt_lot(ep['data']['userId'], x.env.WHITGROUPS)
    await fundo_ub(ep, action="fall -20", op="判为", work=lambda c: -20, info=f"<br>撤回：{len(ids)}条")

@x.sdk.lifecycle.on("unified_blacklist.del")
async def on_del(ep):
    await fundo_ub(ep, action="rise 10+", op="不再", work=lambda c: 10 if c <10 else c)

# --------------------------------
# Start the program. -------------

async def main():
    await x.sdk.run(keep_running= True)

if __name__ =="__main__":
    asyncio.run(main())
