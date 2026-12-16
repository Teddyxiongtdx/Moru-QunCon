# web.py
import asyncio
from .context import x, Context, Event, HttpRequest
from . import setting, tool, show, turn
import functools
from fastapi.responses import HTMLResponse, Response
from types import SimpleNamespace
r = x.sdk

# --------------------------------
# 1. Basic. ----------------------

def _ok(**kw):  return {'code': 200, 'msg': "success", **kw}
def _err(code, msg): return {'code': code, 'msg': msg}, code

def api_wrapper(handler):
    @functools.wraps(handler)
    async def wrapper(request: HttpRequest):
        try:
            return await handler(request)
        except ValueError as e:
            return _err(400, str(e))
        except PermissionError as e:
            return _err(403, str(e))
        except Exception:
            x.logger.error(f"[web.py/{handler.__name__}] Unexpected error. ", exc_info=True)
            return _err(500, "Internal error. ")
    return wrapper

def get_params(request: HttpRequest, *, params=(), omit=()):
    q = request.query_params
    data = {}
    for k in params:
        v = q.get(k, "")
        if k not in omit and not v:
            raise ValueError(f"Missing {k}. ")
        data[k] = v
    return SimpleNamespace(**data)

# --------------------------------
# 2. OS. -------------------------

@x.router.get("os", "/")
async def fundo_web(request: HttpRequest):
    async with x.aiofiles.open(x.env.WEB_DIR /"os.html", "r", encoding="utf-8") as f:
        content = await f.read()
    return HTMLResponse(content)

# --------------------------------
# 3. Admin. ----------------------

def _check_admin(request: HttpRequest):
    token = request.query_params.get('token')
    if not tool.token_check(token):
        raise PermissionError("Authentication error. ")


@x.router.get("os", "/admin-login")
async def fundo_admin_login(request: HttpRequest):
    async with x.aiofiles.open(x.env.WEB_DIR /"admin_login.html", "r", encoding="utf-8") as f:
        content = await f.read()
    return HTMLResponse(content)


@x.router.get("os", "/admin")
async def fundo_admin(request: HttpRequest):
    token = request.query_params.get('token')
    if not tool.token_check(token):
        async with x.aiofiles.open(x.env.WEB_DIR /"admin_login_fail.html", "r", encoding="utf-8") as f:
            content = await f.read()
        return HTMLResponse(content)

    async with x.aiofiles.open(x.env.WEB_DIR /"admin.html", "r", encoding="utf-8") as f:
        content = await f.read()
    return HTMLResponse(content)


@x.router.get("os", "/admin/query")
@api_wrapper
async def admin_query_credit(request: HttpRequest):
    x.logger.info("/admin/query被调用了")
    _check_admin(request)
    params = get_params(request, params=("uid",))

    x.logger.info(f"{params.uid}")
    x.logger.info(f"{x.US}")
    ss = await x.pick_dm(x.US, params.uid, check=False)
    if not ss:
        return _err(404, f"not found {params.uid}")

    return _ok(credit= ss.get('credit', 0))


@x.router.get("os", "/admin/rewrite")
@api_wrapper
async def admin_rewrite_credit(request: HttpRequest):
    x.logger.info("/admin/rewrite被调用了")
    _check_admin(request)
    params = get_params(request, params=("uid", "value"))

    try:
        v = int(params.value)
    except ValueError:
        raise ValueError("Invalid value.")

    ss = await x.pick_dm(x.US, params.uid, setting.ss_default, check=False)
    if not ss:
        return _err(404, f"Not found {params.uid}.")
    ss['credit'] = v
    await setting.user_setting(params.uid)

    return _ok()


@x.router.get("os", "/admin/inquiry")
@api_wrapper
async def admin_inquiry_credit(request: HttpRequest):
    x.logger.info("/admin/inquiry被调用了")
    _check_admin(request)

    black, normal, white = [], [], []

    for uid, us in x.US.copy().items():
        credit = us.get('credit', 0)
        if credit >20:
            white.append(uid)
        elif credit <0:
            black.append(uid)
        else:
            normal.append(uid)

    return _ok(data= {'black':  black, 'normal': normal, 'white':  white})


@x.router.post("os", "/admin/kill")
@api_wrapper
async def admin_kill(request: HttpRequest):
    x.logger.info("/admin/kill被调用了")
    _check_admin(request)

    data = await request.json()
    uids = data.get('uids')
    gids = data.get('gids')
    if not uids:
        raise ValueError("Missing uids.")
    if not gids:
        gids = x.env.WHITGROUPS
    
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
    
    return _ok(uids= uids, gids= gids, len= len(ids))
