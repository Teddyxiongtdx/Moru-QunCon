# tool.py
from .context import x, Context, r, Event
from .ai import ai
from functools import lru_cache

# --------------------------------
# Link Tools. --------------------

async def check_link(link):
    if not is_yunhu_link(link):
        result = await ai.check_link_safe(link)
        return {2: "outer", 1: "unknown", 0: "warn"}.get(result, "unknown")

    if have_sdk_ad(link):
        return "sdk_ad"
    if have_group_link(link):
        return "share_group"
    if have_alley_link(link):
        return "share_alley"
    
    return "default"

async def pick_links(msg):
    links = []

    async def match(mode):
        matches = x.REM[mode].findall(msg)
        for link in matches:
            if link and link.strip():
                result = await check_link(link)
                links.append((link.strip(), result))

    if "](" in msg and ")" in msg:
        await match("md_link")
    if "href" in msg or "data-url" in msg:
        await match("html_link")

    return links

async def find_links(msg):
    return [
        (link.strip(), await check_link(link)) 
        for link in _find_allink(msg)
    ]

def has_external_link(msg):
    return any(
        is_yunhu_link(link) 
        for link in _find_allink(msg)
    )


def _find_allink(msg):
    for m in x.REM['link_match'].finditer(msg):
        yield m.group()

def is_yunhu_link(link):
    yunhu_link = ("yunhu://", ".yhchat.com", ".jwznb.com", "erisdev.com", "yyyyt.com", "qianlinjiaxi.qzz.io")
    return True if any(ad in link for ad in yunhu_link) else False

def have_sdk_ad(msg):
    return True if "yunhu://ad?id=" in msg else False

def have_group_link(msg):
    group_ad = ("yunhu://chat-add?id=", "yhfx.jwznb.com/share", "yhchat.com/group/homepage")
    return True if any(ad in msg for ad in group_ad) else False

def have_alley_link(msg):
    return True if "yunhu://alley-detail" in msg else False


# --------------------------------
# Param Loader. ------------------

def csv_list(text:str, param= None):
    if param:
        load_text = f"{param}\n{text}"
    else:
        load_text = text

    try:
        return list(x.csv.DictReader(x.io.StringIO(load_text)))
    except Exception:
        return []

def version_checker(data):
    ver_keys = [k for k in data if k.startswith("Ver")]
    if len(ver_keys) != 1:
        return

    version = ver_keys[0][len("Ver"):]
    if version not in x.env.VERSIONS:
        return

    return version

def token_generate():
    if "tokens" not in x.Temp:
        x.Temp['tokens'] = {}

    token = x.secrets.token_hex(16)
    x.Temp['tokens'][token] = x.time.time()
    return token

def token_check(token):
    if "tokens" not in x.Temp:
        return False

    if token not in x.Temp['tokens']:
        return False

    if x.Temp['tokens'][token] < x.time.time() -960:
        del x.Temp['tokens'][token]
        return False

    return True


# --------------------------------
# Param Processer. ------------------

def replaces(text:str, values:dict):
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text

# --------------------------------
# Type Checker. ------------------

def check_type(text:str):
    if not text or not text.strip():
        return "Text"
    
    options = []
    for name, p in x.REM['check_type'].items():
        m = p.search(text)
        if m:
            options.append((m.start(), name))  # record start index
    if not options:
        return "Text"
    
    options.sort()                   # the earlier start index wins
    return options[0][1]