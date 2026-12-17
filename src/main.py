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

async def _send_member_movement(gid, uid, ep:Event, messages, killed=False):
    raw = ep.get_raw()["event"]
    if not messages:
        return

    reply, kind = x.random.choice(messages)
    reply = tool.replaces(reply, {
        'name': x.escape(raw["nickname"],  (kind=="Html")),
        'uid':  x.escape(uid,              (kind=="Html")),
        'url':  raw['avatarUrl'],
        'time.date':  x.datetime.now().strftime("%Y/%m/%d"),
        'time.time':  x.datetime.now().strftime("%H:%M:%S"),
    })
    if killed:
        reply = reply + "※ 此进群用户被云湖核心统一隔离，请谨慎甄别"

    await ep.reply(reply.strip(), kind)

@notice.on_group_increase()
async def fundo_group_join(ep: Event):# 检测到是黑名单就禁言
    gid = ep.get_group_id()
    uid = ep.get_user_id()

    gs = await setting.get_gs(gid)
    people, online, every = gs['setting']['information']['judges']
    ss = await setting.get_us(uid)

    kill = ss['credit'] <0
    if kill:
        await x.yh.Api.call("yunhu.kick", group_id= gid, user_id= uid)
    
    await _send_member_movement(gid, uid, ep, gs['setting']['information']['welcomes'], kill)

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

@notice.on_group_decrease()
async def fundo_group_leave(ep: Event):
    gid = ep.get_group_id()
    uid = ep.get_user_id()
    gs = await setting.get_gs(gid)
    
    await _send_member_movement(gid, uid, ep, gs['setting']['information']['leaves'])

# --------------------------------
# Start the program. -------------

async def main():
    await x.sdk.run(keep_running= True)

if __name__ =="__main__":
    asyncio.run(main())
