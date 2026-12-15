# web.py
import asyncio
from .context import x, Context, r, Event, HttpRequest
from . import setting, tool, show
import functools
from types import SimpleNamespace

# --------------------------------
# 1. Basic. ----------------------

def _ok(**kw):  return {"code": 200, **kw}
def _err(code, msg): return {"code": code, "msg": msg}, code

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
            x.logger.error(f"[web.py/{handler.__name__}] Unexpected error.", exc_info=True)
            return _err(500, "Internal error. ")
    return wrapper

def get_params(request: HttpRequest, *, need=(), must=()):
    extra = set(must) - set(need)
    if extra:
        raise AssertionError(f"Must fields not in need: {extra}. ")

    q = request.query_params
    data = {}
    for k in need:
        v = q.get(k, "")
        if k in must and not v:
            raise ValueError(f"Missing {k}. ")
        data[k] = v
    return SimpleNamespace(**data)

# --------------------------------
# 2. OS. -------------------------

@x.router.get("os", "/")
async def fundo_web(request: HttpRequest):
    async with x.aiofiles.open("../web/os.html", "r", encoding="utf-8") as f:
        content = await f.read()
    return content

# --------------------------------
# 3. Admin. ----------------------

def _check_admin(request: HttpRequest):
    token = request.query_params.get('token')
    if not tool.token_check(token):
        raise PermissionError("Authentication error. ")


@x.router.get("os", "/admin-login")
async def fundo_admin_login(request: HttpRequest):
    async with x.aiofiles.open("../web/admin_login.html", "r", encoding="utf-8") as f:
        content = await f.read()
    return content


@x.router.get("os", "/admin")
async def fundo_admin(request: HttpRequest):
    token = request.query_params.get('token')
    if not tool.token_check(token):
        async with x.aiofiles.open("../web/admin_login_fail.html", "r", encoding="utf-8") as f:
            content = await f.read()
        return content

    async with x.aiofiles.open("../web/os.html", "r", encoding="utf-8") as f:
        content = await f.read()
    return content


@x.router.get("os", "/admin/query")
@api_wrapper
async def admin_query_credit(request: HttpRequest):
    _check_admin(request)
    params = get_params(request, need=("uid",), must=("uid",))

    ss = await x.pick_dm(x.US, params.uid, check=False)
    if not ss:
        return _err(404, f"not found {params.uid}")

    return _ok(credit=ss.get('credit', 0))


@x.router.get("os", "/admin/rewrite")
@api_wrapper
async def admin_rewrite_credit(request: HttpRequest):
    _check_admin(request)
    params = get_params(request, need=("uid", "value"), must=("uid", "value"))

    try:
        v = int(params.value)
    except ValueError:
        raise ValueError("invalid value")

    ss = await x.pick_dm(x.US, params.uid, setting.ss_default, check=False)
    if not ss:
        return _err(404, f"not found {params.uid}")
    ss['credit'] = v
    await setting.user_setting(params.uid)

    return _ok(msg="success")
