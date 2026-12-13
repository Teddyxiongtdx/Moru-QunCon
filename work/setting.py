# setting.py
from .context import x, Context, r, Event
from . import tool

# --------------------------------
# Param loader. ------------------

def load_this(thing, alter= None):
    if alter:
        if thing ==alter[0]:
            return alter[1]
    return thing

def load_line(text:str, default= None, column:int= 2):
    if not text.strip():
        return default or []

    def one_line(text):
        if column <=2:
            return (text, tool.check_type(text))
        else:
            pieces = text.split("\n", maxsplit=column -2)
            while len(pieces) <column -1:
                pieces.append("")
            return (*pieces, tool.check_type(text))

    parts  = x.REM['setting_sep'].split(text)
    result = [one_line(p.rstrip("\n")) for p in parts if p]

    return result if result else [one_line(text)]

def load_zzwd(text):
    zz = []
    wd = []
    if text:
        chars = text.split()
        for w in chars:
            if any(c in w for c in "[.$({+^*?"):
                zz.append(w)
            else:
                wd.append(w)
    return {'zz': zz, 'wd': wd}


# --------------------------------
# Setting. -----------------------

def setting(s= None, x:Context= x):
    s = s or {}

    return {
        'version': x.VERSION,
        'information': {
            'boards':   load_line(x.pick(s,('11','value'),"")),
            'welcomes': load_line(x.pick(s,('12','value'),"欢迎{uid}进群")),
            'leaves':   load_line(x.pick(s,('13','value'),"送行{uid}退群")),
            'judges':   load_this(x.pick(s,('14','selectStatus'),[False,False,False])),
            'deal': {
                're_group': load_this(
                    load_line(
                        x.pick(s,('51','value'),""), 
                        default= [("由于违反群规/群配置，此消息已经被拦截。{why}", "text")]
                    ),
                    alter= ([("/无提示", "text")], [])
                ), 
                're_user': load_line(x.pick(s,('52','value'),""), default= [], column= 3),
                'dlt_warn': load_this(x.pick(s,('s1','value'),0) in (-1,0,1)),
                'dlt_hard': load_this(x.pick(s,('s1','value'),0) in (-1,0,2)),
            },
        },
        'defender': {
            'userV':    load_this(x.pick(s,('21.1','value'),"")),
            'userS':    load_this(x.pick(s,('21.2','value'),"")),
            'userF':    load_this(x.pick(s,('21.3','value'),"")),
            'cloudS':   load_this(x.pick(s,('s2','selectIndex'),0) in (-1,0,2)),
            'cloudF':   load_this(x.pick(s,('s2','selectIndex'),0) in (-1,0,1)),
            'Mad':      load_this(x.pick(s,('22.1','selectStatus'),(True,False,False))[0]),
            'Gad':      load_this(x.pick(s,('22.1','selectStatus'),(True,False,False))[1]),
            'Sad':      load_this(x.pick(s,('22.1','selectStatus'),(True,False,False))[2]),
            'scam':     load_this(x.pick(s,('22.2','selectStatus'),(True,False,False))[0]),
            'spam':     load_this(x.pick(s,('22.2','selectStatus'),(True,False,False))[1]),
            'pron':     load_this(x.pick(s,('22.2','selectStatus'),(True,False,False))[2]),
            'abuse':    load_this(x.pick(s,('22.3','selectStatus'),(True,True,True))[0]),
            'sense':    load_this(x.pick(s,('22.3','selectStatus'),(True,True,True))[1]),
            'troll':    load_this(x.pick(s,('22.3','selectStatus'),(True,True,True))[2]),
            'wordV':    load_zzwd(x.pick(s,('23.1','value'),"")),
            'wordF':    load_zzwd(x.pick(s,('23.2','value'),"")),
            'aiprompt': load_this(x.pick(s,('23.3','value'),"")),
        },
        'swich': {},
        'about': {
            'timestamp': x.time.time(),
            'count': 1,
        }
    }

def group_default_setting():
    return setting()

def group_default():
    return {
        'version': x.VERSION,
        'setting': setting(),
        'records': [],
        'lead': "",
    }

def user_default():
    return {
        'version': x.VERSION,
        'G': {},
        'credit': 0,
    }

def group_memory_default():
    return {}

# --------------------------------
# Item processor. ----------------

