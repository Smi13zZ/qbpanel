"""qbpanel : notification channels.

Every channel is a small adapter that turns (title, body) into one HTTP call.
Only the standard library is used, matching the rest of the app.

Secret handling: values listed in SECRET_FIELDS are never sent back to the
browser. The public view replaces a stored secret with the literal
SECRET_MARK, and a save that submits SECRET_MARK (or an empty value) keeps
whatever is already on disk.

渠道清单分两组：早期落地的是 Bark / Server 酱 / PushPlus / WxPusher /
自定义 Webhook，之后又补了 Telegram / 企业微信机器人 / 钉钉机器人 / Slack。
前五个的键名、字段名与 SECRET_MARK 语义保持不变，已存下来的老配置照常发送。

每个渠道除字段顺序外还带 labels / hints 两份双语元数据，供面板按当前
语言渲染表单；type_meta() 把它们按语言摊平后一次性交给前端。
"""
import base64
import hashlib
import hmac
import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

SECRET_MARK = "__SET__"

#: 单条消息的 UTF-8 字节预算。企业微信的硬上限是 2048 字节，而一个汉字占三字节，
#: 超了会被整条拒收且不说明原因，所以按字节裁而不是按字符。
MAX_TEXT_BYTES = 1800
MAX_TITLE_BYTES = 240

#: Bark 的正文上限是 4096 字节，比企业微信（2048）宽松。它原先复用
#: MAX_TEXT_BYTES，等于被最紧的那个渠道拖累，白白丢掉一半可用空间。
BARK_TEXT_BYTES = 4096

#: 企业微信应用消息的 access_token 缓存：{corpid: (token, 过期时间)}
_TOKEN_CACHE = {}
_TOKEN_LOCK = threading.Lock()
_TOKEN_INVALID_CODES = (40014, 42001, 41001)
DEFAULT_WECOM_API = "https://qyapi.weixin.qq.com"

# type -> 显示名 / 密钥字段 / 字段顺序 / 字段显示名与说明
#
# fields 决定表单里字段的排列顺序，secrets 里的字段永远不回传浏览器。
# labels 与 hints 按字段各存中英两份，供面板按当前语言渲染；hints 允许为空。
CHANNEL_TYPES = {
    "bark": {
        "label_zh": "Bark",
        "label_en": "Bark",
        "secrets": ("key",),
        "fields": ("server", "key"),
        "labels": {
            "server": {"zh": "服务器地址", "en": "Server URL"},
            "key": {"zh": "设备 Key", "en": "Device key"},
        },
        "hints": {
            "server": {"zh": "留空则使用官方地址 https://api.day.app",
                       "en": "Leave empty to use https://api.day.app"},
            "key": {"zh": "Bark App 里显示的设备密钥",
                    "en": "The device key shown in the Bark app"},
        },
    },
    "serverchan": {
        "label_zh": "Server 酱",
        "label_en": "ServerChan",
        "secrets": ("sendkey",),
        "fields": ("sendkey",),
        "labels": {
            "sendkey": {"zh": "SendKey", "en": "SendKey"},
        },
        "hints": {
            "sendkey": {"zh": "Server 酱后台的 SendKey，通常以 SCT 开头",
                        "en": "The SendKey from your ServerChan account, usually starting with SCT"},
        },
    },
    "pushplus": {
        "label_zh": "PushPlus",
        "label_en": "PushPlus",
        "secrets": ("token",),
        "fields": ("token",),
        "labels": {
            "token": {"zh": "Token", "en": "Token"},
        },
        "hints": {
            "token": {"zh": "PushPlus 账号页给出的推送 token",
                      "en": "The push token shown on your PushPlus account page"},
        },
    },
    "wxpusher": {
        "label_zh": "WxPusher",
        "label_en": "WxPusher",
        "secrets": ("app_token",),
        "fields": ("app_token", "uids", "topics"),
        "labels": {
            "app_token": {"zh": "AppToken", "en": "AppToken"},
            "uids": {"zh": "UID 列表", "en": "UID list"},
            "topics": {"zh": "主题 ID 列表", "en": "Topic ID list"},
        },
        "hints": {
            "app_token": {"zh": "WxPusher 应用的 AppToken",
                          "en": "AppToken of your WxPusher application"},
            "uids": {"zh": "可留空；多个 UID 用英文逗号分隔",
                     "en": "Optional; separate multiple UIDs with commas"},
            "topics": {"zh": "可留空；多个主题 ID 用英文逗号分隔",
                       "en": "Optional; separate multiple topic IDs with commas"},
        },
    },
    "telegram": {
        "label_zh": "Telegram",
        "label_en": "Telegram",
        "secrets": ("bot_token",),
        "fields": ("bot_token", "chat_id", "api_base"),
        "labels": {
            "bot_token": {"zh": "Bot Token", "en": "Bot token"},
            "chat_id": {"zh": "Chat ID", "en": "Chat ID"},
            "api_base": {"zh": "API 地址", "en": "API base"},
        },
        "hints": {
            "bot_token": {"zh": "向 @BotFather 申请机器人时拿到的 token",
                          "en": "The token @BotFather gives you for the bot"},
            "chat_id": {"zh": "接收消息的会话 ID；私聊填用户 ID，群组填负数 ID",
                        "en": "Target chat ID; a user ID for private chats, a negative ID for groups"},
            "api_base": {"zh": "留空使用 https://api.telegram.org，走自建中转时填这里",
                         "en": "Empty means https://api.telegram.org; set it when using a relay"},
        },
    },
    "wecom": {
        "label_zh": "企业微信机器人",
        "label_en": "WeCom bot",
        "secrets": ("key",),
        "fields": ("key",),
        "labels": {
            "key": {"zh": "机器人 Key", "en": "Bot key"},
        },
        "hints": {
            "key": {"zh": "群机器人 Webhook 地址里 key= 后面那一段",
                    "en": "The part after key= in the group bot webhook URL"},
        },
    },
    "dingtalk": {
        "label_zh": "钉钉机器人",
        "label_en": "DingTalk bot",
        "secrets": ("url", "secret"),
        "fields": ("url", "secret"),
        "labels": {
            "url": {"zh": "Webhook 地址", "en": "Webhook URL"},
            "secret": {"zh": "加签密钥", "en": "Signing secret"},
        },
        "hints": {
            "url": {"zh": "群机器人的 Webhook 完整地址",
                    "en": "Full webhook URL of the group bot"},
            "secret": {"zh": "机器人开启「加签」时必填，未开启可留空",
                       "en": "Required when the bot has signing enabled, otherwise leave empty"},
        },
    },
    "slack": {
        "label_zh": "Slack",
        "label_en": "Slack",
        "secrets": ("url",),
        "fields": ("url",),
        "labels": {
            "url": {"zh": "Webhook 地址", "en": "Webhook URL"},
        },
        "hints": {
            "url": {"zh": "Slack App 的 Incoming Webhook 地址",
                    "en": "Incoming webhook URL of your Slack app"},
        },
    },
    "wecom_app": {
        "label_zh": "企业微信应用消息",
        "label_en": "WeCom app message",
        "secrets": ("corpsecret",),
        "fields": ("corpid", "corpsecret", "agentid", "touser", "api_base"),
        "labels": {
            "corpid": {"zh": "企业 ID (corpid)", "en": "Company ID (corpid)"},
            "corpsecret": {"zh": "应用 Secret", "en": "App secret"},
            "agentid": {"zh": "应用 AgentId", "en": "App AgentId"},
            "touser": {"zh": "接收成员", "en": "Recipients"},
            "api_base": {"zh": "API 地址（可选）", "en": "API base (optional)"},
        },
        "hints": {
            "corpid": {"zh": "企业微信「我的企业」页里的企业 ID",
                       "en": "The company ID on the WeCom profile page"},
            "corpsecret": {"zh": "应用管理页里该应用的 Secret",
                           "en": "The secret shown on the app's management page"},
            "agentid": {"zh": "应用详情页里的 AgentId，纯数字",
                        "en": "Numeric AgentId of the app"},
            "touser": {"zh": "多个成员用 | 分隔，@all 表示全员",
                       "en": "Separate members with |; @all means everyone"},
            "api_base": {"zh": "留空使用 https://qyapi.weixin.qq.com",
                         "en": "Empty means https://qyapi.weixin.qq.com"},
        },
    },
    "feishu": {
        "label_zh": "飞书自定义机器人",
        "label_en": "Feishu bot",
        "secrets": ("url", "secret"),
        "fields": ("url", "secret"),
        "labels": {
            "url": {"zh": "Webhook 地址", "en": "Webhook URL"},
            "secret": {"zh": "签名密钥（可选）", "en": "Signing secret (optional)"},
        },
        "hints": {
            "url": {"zh": "群机器人的完整 Webhook 地址",
                    "en": "Full webhook URL of the group bot"},
            "secret": {"zh": "机器人开启「签名校验」时必填，未开启留空",
                       "en": "Required when signature verification is on, otherwise leave empty"},
        },
    },
    "webhook": {
        "label_zh": "自定义 Webhook",
        "label_en": "Custom webhook",
        "secrets": ("headers",),
        "fields": ("url", "headers"),
        "labels": {
            "url": {"zh": "Webhook 地址", "en": "Webhook URL"},
            "headers": {"zh": "自定义请求头", "en": "Custom headers"},
        },
        "hints": {
            "url": {"zh": "接收 POST 请求的完整地址",
                    "en": "Full address that receives the POST request"},
            "headers": {"zh": "每行一个，格式为「名称: 值」",
                        "en": "One per line, formatted as name: value"},
        },
    },
}


def _pick(entry, lang):
    """双语取值：entry 是 {zh, en} 时按语言取，否则原样返回。"""
    if isinstance(entry, dict):
        key = "en" if str(lang or "zh").lower().startswith("en") else "zh"
        return entry.get(key) or entry.get("zh") or entry.get("en") or ""
    return entry if entry is not None else ""


def label_for(ctype, field, lang="zh"):
    """某个渠道某个字段在当前语言下的显示名，缺省回落到字段名本身。"""
    meta = CHANNEL_TYPES.get(ctype) or {}
    return _pick((meta.get("labels") or {}).get(field), lang) or str(field)


def hint_for(ctype, field, lang="zh"):
    """某个渠道某个字段在当前语言下的说明，没有说明时返回空串。"""
    meta = CHANNEL_TYPES.get(ctype) or {}
    return _pick((meta.get("hints") or {}).get(field), lang)


def type_meta(lang="zh"):
    """各渠道的表单元数据，按当前语言摊平后交给前端。

    面板据此动态渲染字段，新增渠道时只改这里，前端不用再内置一份字段表。
    labels / hints 是摊平后的当前语言字符串，labels_i18n / hints_i18n 保留
    中英两份，方便前端在切换语言时不重新拉接口。
    """
    out = {}
    for key, meta in CHANNEL_TYPES.items():
        fields = list(meta["fields"])
        out[key] = {
            "label_zh": meta["label_zh"],
            "label_en": meta["label_en"],
            "label": meta["label_zh"] if str(lang or "zh").lower().startswith("zh") else meta["label_en"],
            "fields": fields,
            "secrets": list(meta["secrets"]),
            "labels": {f: label_for(key, f, lang) for f in fields},
            "hints": {f: hint_for(key, f, lang) for f in fields},
            "labels_i18n": {f: dict((meta.get("labels") or {}).get(f) or {}) for f in fields},
            "hints_i18n": {f: dict((meta.get("hints") or {}).get(f) or {}) for f in fields},
        }
    return out


def channel_public(ch):
    """Channel shape for the browser - stored secrets are replaced by a mark."""
    meta = CHANNEL_TYPES.get(ch.get("type") or "", {"secrets": (), "fields": ()})
    cfg = ch.get("config") or {}
    out = {}
    for key in meta["fields"]:
        val = cfg.get(key)
        if key in meta["secrets"]:
            out[key] = SECRET_MARK if val else ""
        else:
            out[key] = val if val is not None else ""
    return {
        "id": ch.get("id") or "",
        "name": ch.get("name") or "",
        "type": ch.get("type") or "",
        "enabled": bool(ch.get("enabled", True)),
        "config": out,
        "fields": list(meta["fields"]),
        "secrets": list(meta["secrets"]),
    }


def merge_config(ch_type, incoming, existing):
    """Keep stored secrets when the form echoes the mark or leaves the field blank."""
    meta = CHANNEL_TYPES.get(ch_type or "", {"secrets": (), "fields": ()})
    old = existing or {}
    out = {}
    for key in meta["fields"]:
        val = (incoming or {}).get(key, None)
        if key in meta["secrets"]:
            if val in (None, "", SECRET_MARK, "__KEEP__"):
                out[key] = old.get(key) or ""
            else:
                out[key] = str(val).strip()
        else:
            out[key] = "" if val is None else str(val).strip()
    return out


# --------------------------------------------------------------------------
# transport
# --------------------------------------------------------------------------
def _open(req, timeout, verify=True):
    ctx = None if verify else ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.status, resp.read(4096).decode("utf-8", "replace")


def _post_json(url, payload, headers=None, timeout=8):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    h = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "qBpanel",
    }
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    return _open(req, timeout)


def _post_form(url, fields, timeout=8):
    data = urllib.parse.urlencode(fields).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": "qBpanel",
    }, method="POST")
    return _open(req, timeout)


# --------------------------------------------------------------- 渠道上限 ---
# 各推送渠道的单条长度上限，逐个查官方文档核实。单位是 **UTF-8 字节**：
# _clip() 按字节裁剪，而"按字符限制"的渠道在纯英文下 1 字符 = 1 字节，
# 所以字节上限必须 <= 它的字符上限，下表所有值都满足。
#
#   渠道         官方上限                本表   说明
#   dingtalk     4000 字符               3800   钉钉帮助中心：文本 4000 字符
#   wecom        2048 字节               1900   企业微信：content 超 2048 截断
#   wecom_app    2048 字节               1900   同上（应用文本消息）
#   feishu       请求体 20KB             18000  整个请求体上限，留 12%
#   bark         4096 字节               3900   APNs 单条推送 4KB
#   slack        40000 字符              12000  text 4 万但 markdown_text 1.2 万，取低
#   serverchan   32768 字节              31000  desp 最大 32KB
#   pushplus     20000 字符              19000  内容 2 万字（会员 10 万）
#   wxpusher     40000 字符/65535 字节   39000  双限，按字符额度吃满
#   telegram     4096 字符               3900   Bot API text 4096 字符
#   generic      无                      不裁剪  由接收方决定
#
# 元组是 (正文上限, 标题上限)：None 表示该渠道没有这个字段或不裁剪。
CHANNEL_LIMITS = {
    "dingtalk":   (3800, None),
    "wecom":      (1900, None),
    "wecom_app":  (1900, None),
    "feishu":     (18000, None),
    "bark":       (3900, 96),
    "slack":      (12000, None),
    "serverchan": (31000, 32),
    "pushplus":   (19000, 100),
    "wxpusher":   (39000, 100),
    "telegram":   (3900, None),
    "generic":    (None, None),
}

#: 认不出的渠道按最紧的一档处理，宁可短也不能被服务端拒收。
DEFAULT_TEXT_BYTES = 1900


def channel_limits(kind):
    """该渠道的 (正文上限, 标题上限)；None 表示不裁剪。"""
    return CHANNEL_LIMITS.get(str(kind or ""), (DEFAULT_TEXT_BYTES, None))


def clip_for(kind, text, is_title=False):
    """按该渠道自己的上限裁剪。上限为 None 时不裁剪。"""
    body, title = channel_limits(kind)
    limit = title if is_title else body
    if limit is None:
        return str(text or "")
    return _clip(text, limit)


def _clip(text, max_bytes):
    """按 UTF-8 字节裁剪，并显式说明被截断了。

    为什么按字节：企业微信上限是 2048 **字节**，一个汉字占三字节，
    按字符数算会超得很离谱。截断要留一句说明，否则用户以为消息就到这里。
    """
    text = str(text or "")
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    suffix = "…(过长已截断)"
    keep = max(0, max_bytes - len(suffix.encode("utf-8")))
    return raw[:keep].decode("utf-8", "ignore") + suffix


def _compose(title, body, kind=""):
    """标题 + 正文合成一条纯文本（大多数渠道要的形态）。"""
    title = str(title or "").strip()
    body = str(body or "").strip()
    if title and body:
        return clip_for(kind, "%s\n%s" % (title, body))
    return clip_for(kind, title or body)


def normalize_lang(lang):
    """把任意写法收敛成 'zh' 或 'en'；空值按中文（面板默认语言）。"""
    text = str(lang or "").strip().lower()
    return "en" if text.startswith("en") else "zh"


def render(zh_title, en_title, zh_lines, en_lines, lang="zh"):
    """按语言挑一套标题与正文，返回 (title, body)。"""
    if normalize_lang(lang) == "en":
        title, lines = en_title, en_lines
    else:
        title, lines = zh_title, zh_lines
    body = "\n".join(str(line) for line in (lines or []) if line is not None)
    return str(title or ""), body.strip()


# --------------------------------------------------------------------------
# 固定排版的三类消息
# --------------------------------------------------------------------------
#: 更新说明留在消息里的行数与字节上限。Release 正文动辄几十行，整段塞进手机
#: 通知会被折叠成「点击展开」，读者反而看不到重点。
#: 字节数是硬约束：企业微信单条上限 2048 字节（一个汉字三字节），而正文还有
#: 当前版本 / 最新版本 / 时间三行，说明留给自己的部分必须在 520 字节以内，
#: 否则整条会被服务端截断 —— 截断点通常落在最后一行，也就是说明本身。
NOTES_MAX_LINES = 20
NOTES_MAX_BYTES = 4000


def clean_notes(notes, limit_lines=NOTES_MAX_LINES, limit_bytes=NOTES_MAX_BYTES,
                drop_heading=""):
    """把 Release 正文收成手机上能读完的几行纯文本。

    去掉 markdown 标记（#、**、反引号、列表符）与空行：这些在短信式通知里
    不渲染，留着只会变成一堆符号。drop_heading 用来丢掉开头那行版本号 ——
    正文上面已经写了「最新版本」，再说一遍只是占掉一行手机屏幕。
    """
    text = str(notes or "").replace("\r\n", "\n").replace("\r", "\n")
    heading = str(drop_heading or "").strip()
    variants = {heading, "v" + heading, "V" + heading} if heading else set()
    version_like = re.compile(r"^[vV]?\d+(?:\.\d+){1,3}$")
    # Release 正文首行通常是「软件名 + 版本号」（如 Fail2ban 26.12.6）。
    # 只认纯版本号会漏掉它，那行就原样出现在「更新说明：」后面。
    titled_like = re.compile(r"^\S+\s+[vV]?\d+(?:\.\d+){1,3}$")
    out = []
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = line.replace("**", "").replace("`", "")
        line = re.sub(r"^[-*+]\s+", "", line)
        line = line.strip()
        if not line:
            continue
        # 开头那行版本号：正文已经写了「最新版本」，再说一遍只是占掉一行
        # 手机屏幕。发布说明的标题行有时与 tag 不完全同形（多了 v、少了补丁
        # 位），所以既比对本条版本号，也认得「长得像版本号」的那一行。
        if not out and (line in variants or version_like.match(line)
                        or titled_like.match(line)):
            continue
        out.append(line)
        if len(out) >= limit_lines:
            out.append("…")
            break
    joined = "\n".join(out)
    return _clip(joined, limit_bytes) if joined else ""


def update_message(app, current, latest, notes, lang="zh", when=""):
    """版本更新通知的统一排版，返回 (title, body)。

    固定四行：当前版本 / 最新版本 / 时间 / 更新说明。标题里不再带版本号 ——
    两个版本号紧挨着出现在正文里，标题再写一遍只会被手机的通知横幅截断。
    """
    lang = normalize_lang(lang)
    when = when or time.strftime("%Y-%m-%d %H:%M:%S")
    detail = clean_notes(notes, drop_heading=latest)
    if lang == "en":
        title = "%s has a new version" % app
        lines = ["Current version: %s" % (current or "unknown"),
                 "Latest version: %s" % (latest or "unknown"),
                 "Time: %s" % when,
                 "Release notes: %s" % (detail or "(none)")]
    else:
        title = "%s 有新版本" % app
        lines = ["当前版本：%s" % (current or "未知"),
                 "最新版本：%s" % (latest or "未知"),
                 "时间：%s" % when,
                 "更新说明：%s" % (detail or "（无）")]
    return title, "\n".join(lines)


def _has_cjk(text):
    return bool(re.search(r"[\u4e00-\u9fff]", str(text or "")))


def test_message(app, channel_name, lang="zh", type_label="", when=""):
    """测试通知的固定排版，返回 (title, body)。

    标题统一用「通知测试」，正文写清这条消息是从哪个渠道配置发出来的 ——
    手上开着好几个渠道时，光看「测试成功」分不出是哪一条通了。
    """
    lang = normalize_lang(lang)
    when = when or time.strftime("%Y-%m-%d %H:%M:%S")
    name = str(channel_name or "").strip()
    label = str(type_label or "").strip()
    if lang == "en":
        # 英文界面下渠道名若是中文就换成渠道类型的英文名：英文消息里夹一行
        # 中文，比不写渠道名更让人困惑。
        shown = name if (name and not _has_cjk(name)) else (label or name or "this channel")
        title = "%s notification test" % app
        lines = ["Channel: %s" % shown,
                 "Content: this message confirms the channel works.",
                 "Time: %s" % when]
    else:
        shown = name or label or "未命名"
        title = "%s 通知测试" % app
        lines = ["渠道：%s" % shown,
                 "内容：收到这条消息说明该渠道配置正确。",
                 "时间：%s" % when]
    return title, "\n".join(lines)

def _parse_headers(raw):
    out = {}
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        if k.strip():
            out[k.strip()] = v.strip()
    return out


def _fail(msg):
    return {"ok": False, "detail": str(msg)[:300]}


def send(channel, title, body):
    """Deliver one message. Returns {'ok': bool, 'detail': str}."""
    ctype = (channel.get("type") or "").strip()
    cfg = channel.get("config") or {}
    # 标题可能缺失（比如只发正文的调用方），统一成字符串免得拼出 "None"
    title = str(title or "")
    body = str(body or "")
    try:
        if ctype == "bark":
            server = (cfg.get("server") or "https://api.day.app").strip().rstrip("/")
            key = (cfg.get("key") or "").strip()
            if not key:
                return _fail("缺少设备 key")
            url = "%s/%s" % (server, urllib.parse.quote(key))
            status, text = _post_json(url, {
                "title": clip_for("bark", title, is_title=True),
                # Bark 自己的正文上限是 4096 字节，比企业微信（2048）宽松，
                # 单独放开，不让它跟着最紧的那个渠道一起被砍。
                "body": clip_for("bark", body),
                "group": "qBpanel",
                "icon": "",
            })
            return _result(status, text, expect_json_code=200)

        if ctype == "serverchan":
            key = (cfg.get("sendkey") or "").strip()
            if not key:
                return _fail("缺少 SendKey")
            # v3 keys look like SCT...; both forms post to sctapi.ftqq.com
            url = "https://sctapi.ftqq.com/%s.send" % urllib.parse.quote(key, safe="")
            status, text = _post_form(url, {
                "title": clip_for("serverchan", title, is_title=True),
                "desp": clip_for("serverchan", body),
            })
            return _result(status, text, expect_json_code=0)

        if ctype == "pushplus":
            token = (cfg.get("token") or "").strip()
            if not token:
                return _fail("缺少 token")
            status, text = _post_json("https://www.pushplus.plus/send", {
                "token": token,
                "title": clip_for("pushplus", title, is_title=True),
                "content": clip_for("pushplus", body),
                # 正文是纯文本行，用 txt 渲染最稳：markdown 会把「任务：x」当成列表
                "template": "txt",
            })
            return _result(status, text, expect_json_code=200)

        if ctype == "wxpusher":
            app_token = (cfg.get("app_token") or "").strip()
            if not app_token:
                return _fail("缺少 appToken")
            uids = [x.strip() for x in (cfg.get("uids") or "").split(",") if x.strip()]
            topics = []
            for x in (cfg.get("topics") or "").split(","):
                x = x.strip()
                if x.isdigit():
                    topics.append(int(x))
            payload = {
                "appToken": app_token,
                "content": _compose(title, body, "wxpusher"),
                "summary": clip_for("wxpusher", title or body, is_title=True),
                "contentType": 1,
            }
            if uids:
                payload["uids"] = uids
            if topics:
                payload["topicIds"] = topics
            status, text = _post_json("https://wxpusher.zjiecode.com/api/send/message", payload)
            return _result(status, text, expect_json_code=1000)

        if ctype == "telegram":
            token = (cfg.get("bot_token") or "").strip()
            chat_id = (cfg.get("chat_id") or "").strip()
            if not token:
                return _fail("缺少 Bot Token")
            if not chat_id:
                return _fail("缺少 Chat ID")
            base = (cfg.get("api_base") or "https://api.telegram.org").strip().rstrip("/")
            url = "%s/bot%s/sendMessage" % (base, token)
            status, text = _post_json(url, {
                "chat_id": chat_id,
                "text": _compose(title, body, "telegram"),
                "disable_web_page_preview": True,
            })
            # HTTP 成功只说明请求送达，真正的结果是响应里的 ok 字段
            return _result(status, text, expect_bool_field="ok")

        if ctype == "wecom":
            key = (cfg.get("key") or "").strip()
            if not key:
                return _fail("缺少机器人 key")
            url = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=%s" % urllib.parse.quote(key)
            status, text = _post_json(url, {
                "msgtype": "text",
                "text": {"content": _compose(title, body, "wecom")},
            })
            return _result_errcode(status, text)

        if ctype == "dingtalk":
            url = (cfg.get("url") or "").strip()
            if not url.startswith("http"):
                return _fail("Webhook 地址无效")
            url = _dingtalk_url(url, cfg.get("secret") or "")
            status, text = _post_json(url, {
                "msgtype": "text",
                "text": {"content": _compose(title, body, "dingtalk")},
            })
            return _result_errcode(status, text)

        if ctype == "slack":
            url = (cfg.get("url") or "").strip()
            if not url.startswith("http"):
                return _fail("Webhook 地址无效")
            # Slack 的 mrkdwn 用 * 包裹即加粗；没有标题时只发正文
            text = ("*%s*\n%s" % (title, body or "")).strip() if title else (body or "")
            status, resp = _post_json(url, {"text": clip_for("slack", text)})
            return _result(status, resp)

        if ctype == "feishu":
            url = (cfg.get("url") or "").strip()
            if not url.startswith("http"):
                return _fail("Webhook 地址无效")
            status, text = _post_json(url, _feishu_payload(title, body,
                                                         cfg.get("secret", "feishu") or ""))
            # 飞书的业务结果在 code 里，0 才是成功
            return _result_errcode(status, text, code_field="code")

        if ctype == "wecom_app":
            return _send_wecom_app(cfg, title, body)

        if ctype == "webhook":
            url = (cfg.get("url") or "").strip()
            if not url.startswith("http"):
                return _fail("Webhook 地址无效")
            status, text = _post_json(url, {
                "title": title,
                "content": body,
                "source": "qBpanel",
            }, _parse_headers(cfg.get("headers") or ""))
            return _result(status, text)

        return _fail("未知渠道类型：%s" % ctype)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read(300).decode("utf-8", "replace")
        except Exception:
            pass
        return _fail("HTTP %d %s" % (exc.code, detail))
    except urllib.error.URLError as exc:
        return _fail(getattr(exc, "reason", exc))
    except Exception as exc:  # pragma: no cover - defensive
        return _fail(exc)


def _feishu_payload(title, body, secret):
    """飞书文本消息；配了签名密钥时带上 timestamp 与 sign。"""
    payload = {"msg_type": "text", "content": {"text": _compose(title, body, "webhook")}}
    secret = str(secret or "").strip()
    if secret:
        stamp = str(int(time.time()))
        to_sign = ("%s\n%s" % (stamp, secret)).encode("utf-8")
        digest = hmac.new(to_sign, digestmod=hashlib.sha256).digest()
        payload["timestamp"] = stamp
        payload["sign"] = base64.b64encode(digest).decode("ascii")
    return payload


def _wecom_base(cfg):
    base = str(cfg.get("api_base") or "").strip().rstrip("/") or DEFAULT_WECOM_API
    if not base.startswith(("http://", "https://")):
        base = "https://" + base
    return base


def _wecom_token(base, corpid, corpsecret, force=False):
    """换企业微信 access_token，按 corpid 缓存到过期前 2 分钟。"""
    if not force:
        with _TOKEN_LOCK:
            cached = _TOKEN_CACHE.get(corpid)
            if cached and cached[1] > time.time():
                return cached[0], None
    url = ("%s/cgi-bin/gettoken?corpid=%s&corpsecret=%s"
           % (base, urllib.parse.quote(corpid), urllib.parse.quote(corpsecret)))
    try:
        status, detail = _open(urllib.request.Request(url, method="GET"), 8)
        data = json.loads(detail)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return None, "获取 access_token 失败：%s" % exc
    if not isinstance(data, dict) or data.get("errcode") != 0:
        code = (data or {}).get("errcode") if isinstance(data, dict) else None
        msg = (data or {}).get("errmsg") if isinstance(data, dict) else ""
        return None, "%s（errcode %s）" % (msg or "调用失败", code)
    token = data.get("access_token")
    if not token:
        return None, "企业微信未返回 access_token"
    try:
        expires = int(data.get("expires_in") or 7200)
    except (TypeError, ValueError):
        expires = 7200
    with _TOKEN_LOCK:
        _TOKEN_CACHE[corpid] = (token, time.time() + max(60, expires - 120))
    return token, None


def _send_wecom_app(cfg, title, body):
    """企业微信应用消息：先换 access_token，再发给指定成员。"""
    corpid = str(cfg.get("corpid") or "").strip()
    corpsecret = str(cfg.get("corpsecret") or "").strip()
    agentid = str(cfg.get("agentid") or "").strip()
    touser = str(cfg.get("touser") or "").strip() or "@all"
    base = _wecom_base(cfg)

    if not corpid or not corpsecret:
        return _fail("请填写企业 ID 与应用 Secret")
    if not agentid.isdigit():
        return _fail("AgentId 必须是数字")

    payload = {
        "touser": touser,
        "msgtype": "text",
        "agentid": int(agentid),
        "text": {"content": _compose(title, body, "wecom_app")},
        "safe": 0,
    }
    for attempt in (1, 2):
        token, error = _wecom_token(base, corpid, corpsecret, force=(attempt == 2))
        if not token:
            return _fail(error)
        try:
            _, detail = _post_json("%s/cgi-bin/message/send?access_token=%s"
                                   % (base, token), payload)
            data = json.loads(detail)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return _fail("发送失败：%s" % exc)
        code = data.get("errcode") if isinstance(data, dict) else None
        if code == 0:
            return {"ok": True, "detail": "已下发给 %s" % touser}
        if code in _TOKEN_INVALID_CODES and attempt == 1:
            continue
        hint = "（请检查企业可信 IP 是否包含本机公网 IP）" if code == 60020 else ""
        msg = (data or {}).get("errmsg") if isinstance(data, dict) else ""
        return _fail("%s（errcode %s）%s" % (msg or "调用失败", code, hint))
    return _fail("发送失败")


def _result(status, text, expect_json_code=None, expect_bool_field=None):
    if status < 200 or status >= 300:
        return _fail("HTTP %d %s" % (status, text[:200]))
    if expect_json_code is None and expect_bool_field is None:
        return {"ok": True, "detail": text[:120]}
    try:
        data = json.loads(text)
    except Exception:
        return {"ok": True, "detail": text[:120]}
    if not isinstance(data, dict):
        return {"ok": True, "detail": text[:120]}
    if expect_bool_field is not None:
        flag = data.get(expect_bool_field)
        if flag is None or bool(flag):
            return {"ok": True, "detail": ""}
        reason = data.get("description") or data.get("message") or text[:160]
        return _fail("Telegram 返回失败：%s" % reason)
    code = data.get("code")
    if code is None:
        return {"ok": True, "detail": text[:120]}
    try:
        ok = int(code) == int(expect_json_code)
    except (TypeError, ValueError):
        ok = str(code) == str(expect_json_code)
    if ok:
        return {"ok": True, "detail": ""}
    msg = data.get("message") or data.get("msg") or text[:160]
    return _fail("服务返回 %s：%s" % (code, msg))


def _result_errcode(status, text, code_field="errcode"):
    """企业微信、钉钉与飞书的成败写在 JSON 的业务码里，HTTP 200 也可能是失败。

    code_field 让飞书复用这条：它的成功码在 code 里而不是 errcode。
    """
    if status < 200 or status >= 300:
        return _fail("HTTP %d %s" % (status, text[:200]))
    try:
        data = json.loads(text)
    except Exception:
        # 拿不到 JSON 就没法判断，按响应体本身当作成功处理
        return {"ok": True, "detail": text[:120]}
    code = data.get(code_field)
    if code not in (None, 0, "0"):
        reason = data.get("errmsg") or data.get("message") or data.get("msg") or text[:160]
        return _fail("服务返回 %s：%s" % (code, reason))
    return {"ok": True, "detail": ""}


def _dingtalk_url(url, secret):
    """钉钉机器人开启「加签」后，URL 必须补上 timestamp 与 sign。

    签名算法固定：以毫秒时间戳拼上换行和密钥做 HMAC-SHA256，结果先 base64
    再 urlencode。少这一步钉钉会直接回 400。
    """
    secret = (secret or "").strip()
    if not secret:
        return url
    stamp = str(int(time.time() * 1000))
    string_to_sign = "%s\n%s" % (stamp, secret)
    digest = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"),
                      digestmod=hashlib.sha256).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(digest))
    joiner = "&" if "?" in url else "?"
    return "%s%stimestamp=%s&sign=%s" % (url, joiner, stamp, sign)
