from .context import x, Context, Event

async def msglist(gid, msgid=None, before=None, after=None, chat="group"):
    try:
        payload = {
            'chat_id': gid,
            'chat_type': chat,
        }
        if msgid:
            payload['message_id'] = msgid
        if before:
            payload['before'] = before
        elif after:
            payload['after'] = after
        raw = await x.yh.Api.call("yunhu.get_messages", **payload)
        return raw['yunhu_raw']['data']['list']
    except Exception:
        return []

async def semsg(
        gids, uids= None, msgid= None, 
        before= None, after= None, page= 1,
        style= "id", 
        filt= None, stop= None
    ):
    """
    Fetch messages from one or more groups, optionally filtered by sender IDs.
    
    Args:
        gids: Group ID(s) to fetch messages from (str or list of str)
        uids: Sender ID(s) to filter by (str or list of str, optional)
        msgid: Message ID to start fetching from (cursor for pagination, optional)
        before: Number of messages to fetch per request (max 100)
        after: Number of messages to fetch per request (max 100)
        page: Number of pagination rounds to fetch (default 1)
        style: Return format - "id" returns (msgId, gid) tuples, otherwise full message dicts
        filt: Custom filter function (msg, gid) -> bool, defaults to filtering by sender IDs
        stop: Custom stop condition (msg, gid, cursor) -> bool, defaults to stopping at msgid
    """
    if isinstance(gids, str):
        gids = (gids,)
    if isinstance(uids, str) or uids is None:
        uids = (uids,) if uids else []

    # lambda
    if filt is None:
        filt = lambda msg, gid: (not uids) or (msg.get('senderId') in uids)
    if stop is None:
        stop = lambda msg, gid, cursor: msg.get('msgId') ==cursor

    # for results
    remsgs, remsgids = [], []

    # Iterate over each group
    for gid in gids:
        cursor = msgid
        # Perform up to `page` paginated fetches
        for _ in range(page):
            try:
                msgs = await msglist(gid, cursor, before, after, chat="group")
            except Exception:
                break

            # No more messages available
            if not msgs:
                break

            should_stop = False
            for msg in msgs:
                if stop(msg, gid, cursor):
                    should_stop = True
                    break

                if filt(msg, gid):
                    if style =="id":
                        remsgids.append((msg.get('msgId'), gid))
                    else:
                        remsgs.append(msg)

            # Advance the cursor to the oldest message in this batch
            cursor = msgs[-1]['msgId']
            if should_stop:
                break

    # Return either IDs only or full message objects based on style
    return remsgids if style =="id" else remsgs