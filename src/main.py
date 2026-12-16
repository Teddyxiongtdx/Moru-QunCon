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

    gs_keys = [key for key in keys if key.startswith('GS_')]
    gs_data = await x.db.aget_multi(gs_keys)
    for gid, value in gs_data.items():
        x.GS[gid[3:]] = value
    
    us_keys = [key for key in keys if key.startswith('US_')]
    us_data = await x.db.aget_multi(us_keys)
    for uid, value in us_data.items():
        x.US[uid[3:]] = value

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
    gs = await x.pick_dm(x.GS, m.gid, setting.gs_default)
    ss = await x.pick_dm(x.US, m.sid, setting.ss_default, check= False)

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
    x.put(ss['G'], m.gid, m.super)
    await setting.user_setting(m.sid, True)

    await show.group_boards(m, gs['setting']['information']['boards'])

@message.on_private_message()
async def fundo_private_response(ep:Event):
    await command.user(UserMessage.load(ep))

# --------------------------------
# Start the program. -------------

async def main():
    await x.sdk.run(keep_running= True)

if __name__ =="__main__":
    asyncio.run(main())
