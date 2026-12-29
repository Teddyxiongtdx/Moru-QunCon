# context.py
import asyncio
from ErisPulse import sdk
from ErisPulse.Core import client, HttpRequest, StorageManager, Logger, BaseAdapter
from ErisPulse.Core.Event import message, command, notice, Event
configs = sdk.config.getConfig('QunCon', {})

import io
import re
import csv
import time
import json
import html
import random
import secrets
import base64
import xxhash
import aiofiles
from pathlib import Path
from datetime import datetime, timedelta
from cachetools import LRUCache
from dataclasses import dataclass, field

# --------------------------------
# Env. ---------------------------

DIR = Path(__file__).resolve().parent.parent

class Env:
    def __init__(self, **kwargs):
        self.env = configs
        self.DIR = DIR                   # src/
        self.WEB_DIR = DIR / "web"       # src/web/
        self.PRO_DIR = DIR / "prompts"   # src/prompts/
        self.VERSION    = "0.0.1"
        self.VERSIONS   = ["0.0.1"]
        self.MY         = "7384288"
        self.MYGROUP    = "911529425"
        self.SAFEGROUPS = configs.get("bot_admingroup", ["934215405","867108240"])
        self.WHITGROUPS = configs.get("white_groups", ["911529425"])
        self.SAFEBOTS   = configs.get("safe_bots", ["68081662","30858771","70471147"])
        self.SKYURL     = sdk.config.getConfig("QunCon.safe_sky", {}).get('url')
        self.SERVICEURL = configs.get("service_url", "")
        self.AI         = sdk.config.getConfig("QunCon.ai", {})

env = Env()

# --------------------------------
# Tools. -------------------------

LOCKDATA = {}

def lock(iid):
    if iid not in LOCKDATA:
        LOCKDATA[iid] = asyncio.Lock()
    return LOCKDATA[iid]
    
# return default() if callable(default) else default


def _need_tabulate(keys):
    return isinstance(keys, (str, bytes)) or not hasattr(keys, "__iter__")

def _tabulate(keys):
    return (keys,) if _need_tabulate(keys) else keys


def pick(data, keys, default= None):
    keys = _tabulate(keys)
    current = data

    for key in keys:
        try:
            current = current[key]
        except (KeyError, IndexError, TypeError):
            return default
        
    return current


def put(data, keys, value):
    *path, last = _tabulate(keys)
    root = data

    for k in path:
        data = data.setdefault(k, {})
    data[last] = value

    return root


def escape(values, do_escape=True):
    if not do_escape:
        return values
    
    if _need_tabulate(values):
        return html.escape(str(values))
    
    return [html.escape(str(v)) for v in values]


REM = {
    'setting_sep': re.compile(r'\n(?:={3,10}|﹦{3,10}|\+{3,10}|%{3,10})\s?\n'),
    'defender_drive_search': re.compile(r'^(?!.*(?:诈骗|防诈|被骗|反诈)).*?(?:(?<![隐自无窃公])私(?![有自人事心密])|加我|加q|日进|处对象|贷款|低资费|接.*活|滴滴|挣米|赚米|兼职|(?<!\d)(?:\d+\.\d+|\d+)\s*[元米块])'),
    'link_match': re.compile(r'(?:(?:https?|ftp|yunhu)://)?(?:www\.)?(?:[a-zA-Z0-9_-]+\.)+[a-zA-Z0-9_-]{2,}(?::\d{1,5})?(?:[/?#][\w\-./?%&=+#:@~!\'*;,$]*)?'),
    'mention': re.compile(r"@[^\u200b]*\u200b"),
    'md_link': re.compile(r'(?<!!)\[(?!\.)[^\]]*\]\s*\(([^)]*)\)'),
    'html_link': re.compile(r'(?:href|data-url)\s*=\s*["\']([^"\']*)["\']'),
    'check_type': {
        "Html": re.compile(
            r'''</[^>]+>                      # Closing tag: </div>
            | <[a-z]\w*(?:\s+[^>]*|[^>.:]*)>  # Other tag
            ''',
            re.I | re.X | re.ASCII, # re.I [a-z = a-zA-Z] re.X [edit easier]
        ),
        "Markdown": re.compile(
            r'''^\s*[#]{1,6}\s+\S      # Title
            | ^\s*[-*+]\s+\S           # List
            | ^\s*>\s?\S               # Quote
            | ^\s*```                  # Code
            | \*[^*\n]+\*              # B I
            | _[^_\n]+_                # B I
            | ~~[^~\n]+~~              # Delete
            | \[[^\]\n]*\]\([^)\n]*\)  # Link [text](url)
            | `[^`\n]+`                # Inline Code
            | <(?:[a-z:/]+)?\w*(?:\.|-)[^\s>"]*>
            ''',
            re.M | re.X | re.ASCII, # re.M [alter usage of ^$] re.X [edit easier]
        ),
        # "Json": re.compile(r'\{[\s\S]*"[\s\S]*\}')
    }
}

# --------------------------------
# Context. -----------------------

class Context:
    def __init__(self, **kwargs):
        self.r = sdk
        self.sdk = sdk
        self.message = message
        self.command = command
        self.notice  = notice
        self.router  = sdk.router
        self.logger:Logger = sdk.logger
        self.db:StorageManager = sdk.storage

        self.yh:BaseAdapter = None
        self.env = env
        self.io = io
        self.re = re
        self.csv = csv
        self.time = time
        self.html = html
        self.json = json
        self.random = random
        self.base64 = base64
        self.secrets = secrets
        self.aiofiles = aiofiles
        self.datetime = datetime

        self.lock = lock
        self.pick = pick
        self.put  = put
        self.escape = escape

        self.GList = []
        self.GS_CACHE = LRUCache(maxsize= 128)
        self.US_CACHE = LRUCache(maxsize= 128)
        self.Temp = {}

        self.REM = REM

x = Context()

# --------------------------------
# Message. -----------------------

@dataclass
class GroupMessage:
    ep:       Event
    gs:       dict
    ss:       dict
    gid:      str
    sid:      str
    same:     str
    super:    str
    sava:     str
    mco:      str
    msg:      str
    mcomsg:   str
    msgid:    str
    type:     str
    time:     float
    cmdid:    int
    parent:   str
    parentid: str
    textual:  bool
    trust:    int
    credit:   int
    msgcode:  int
    aicheck:  int = 0
    secure:   bool = None

    @classmethod
    async def load(cls, ep:Event, get_gs, get_us):
        raw = ep.get_raw()['event']
        gid = ep.get_group_id()
        sid = ep.get_user_id()
        gs = await get_gs(gid)
        ss = await get_us(sid)

        ttype = raw['message']['contentType']
        mco = raw['message'].get('content', {})
        if ttype=="post":
            msg = mco.get('postContent', "")
        else:
            msg = mco.get('text', "")

        credit, gsd = ss['credit'], gs['setting']['defender']
        rules = [
            (sid in gsd['userV'] or (credit > 20 and gsd['cloudV']),  10),
            (sid in gsd['userF'],                                     0),
            (credit < 0 and gsd['cloudF'],                           -1),
            (sid in gsd['userS'] or (credit > 20 and gsd['cloudS']),   5),
        ]

        mcomsg = msg or str(mco)
        msgcode = xxhash.xxh3_64_intdigest(mcomsg[:50].encode())

        return cls(
            ep=       ep,
            gs=       gs,
            ss=       ss,
            gid=      gid,
            sid=      sid,
            same=     ep.get_user_nickname() or "无名用户",
            super=    raw['sender'].get('senderUserLevel', ""),
            sava=     raw['sender'].get('senderAvatarUrl', ""),
            mco=      mco,
            msg=      msg,
            mcomsg=   mcomsg,
            msgid=    raw['message']['msgId'],
            type=     ttype,
            time=     raw['message']['sendTime']/1000,
            cmdid=    raw['message'].get('parentId', ""),
            parent=   mco.get('parent', ""),
            parentid= raw['message'].get('commandId', 0),
            textual=  ttype in ('text', 'markdown', 'html', 'post', 'form'),
            trust=    next((v for cond, v in rules if cond), 1),
            credit=   credit,
            msgcode=  msgcode
        )

@dataclass
class UserMessage:
    ep:       Event
    uid:      str
    uame:     str
    uava:     str
    mco:      str
    msg:      str
    msgid:    str
    type:     str
    time:     float
    cmdid:    int
    parent:   str
    parentid: str

    @classmethod
    def load(cls, ep:Event):
        raw = ep.get_raw()['event']

        ttype = raw['message']['contentType']
        mco = raw['message'].get('content', {})
        if ttype=="post":
            msg = mco.get('postContent', "")
        else:
            msg = mco.get('text', "")

        return cls(
            ep=       ep,
            uid=      ep.get_user_id(),
            uame=     ep.get_user_nickname() or "无名用户",
            uava=     raw['sender'].get('senderAvatarUrl', ""),
            mco=      mco,
            msg=      msg,
            msgid=    raw['message']['msgId'],
            type=     ttype,
            time=     raw['message']['sendTime']/1000,
            cmdid=    raw['message'].get('parentId', ""),
            parent=   mco.get('parent', ""),
            parentid= raw['message'].get('commandId', 0),
        )