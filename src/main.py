# main.py
import asyncio
from work.context import x, Context, message, command, notice, Event, GroupMessage, UserMessage
from work import setting, defender, command, web, tool, show

# --------------------------------
# 1. Initialize. -----------------

@x.sdk.lifecycle.on("core.init.complete")
async def fundo_execution(ep:Event, x:Context= x):
    x.yh = x.r.adapter.get('yunhu')

    # Loading Data: GList, GS, US
    keys = await x.db.aget_all_keys()

    x.GList = await x.db.aget('GList', [])

    # gs_keys = [key for key in keys if key.startswith('GS_')]
    # gs_data = await x.db.aget_multi(gs_keys)
    # for gid, value in gs_data.items():
    #     x.GS[gid[3:]] = value
    
    # us_keys = [key for key in keys if key.startswith('US_')]
    # us_data = await x.db.aget_multi(us_keys)
    # for uid, value in us_data.items():
    #     x.US[uid[3:]] = value

    x.logger.warning("[main.py/Init] init.complete")
    await x.yh.Send.To("group", x.env.MYGROUP).Text("init.complete")

# --------------------------------
# 2. Settings. -------------------

@notice.on_notice()
async def fundo_notice_setting(ep:Event, x:Context= x):
    if ep.get('detail_type') !="yunhu_bot_setting":
        return

    await setting.fundo_notice_setting(ep)

# --------------------------------
# 3. Msg. ------------------------

@message.on_group_message()
async def fundo_normal_group_response(ep:Event, x:Context= x):
    m = GroupMessage.load(ep)
    gs = await setting.get_gs(m.gid)
    ss = await setting.get_us(m.sid)

    # Check: Sender.
    safe = await defender.root(m, "user", gs, ss)
    if safe ==False:
        return

    # Command: Group.
    if await command.group(m, gs):
        return 

    # Check: Content.
    if safe ==None:
        safe = await defender.root(m, "msg", gs, ss)
        if safe ==False:
            return

    # Command: Link.
    await command.link(m, m.msg, must_show= False)

    # Final Process.
    if gs['lead'] !=m.sid and m.super =="owner":
        gs['lead'] = m.sid
    x.logger.info(ss['credit'])
    await setting.us_update(ss, m)
    
    await show.group_boards(m, gs['setting']['information']['boards'])

@message.on_private_message()
async def fundo_private_response(ep:Event):
    await command.user(UserMessage.load(ep))

# --------------------------------
# 4. Join and Leave. -------------

@notice.on_group_increase()
async def fundo_group_join(ep: Event):# 检测到是黑名单就禁言
    gid = ep.get_group_id()
    uid = ep.get_user_id()
    gs = await setting.get_gs(gid)
    ss = await setting.get_us(uid)

    kill = ss['credit'] <0
    await show.member_movement(gid, uid, ep, gs['setting']['information']['welcomes'], kill)

    if kill:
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
# Start the program. -------------

async def main():
    await x.sdk.run(keep_running= True)

if __name__ =="__main__":
    asyncio.run(main())
