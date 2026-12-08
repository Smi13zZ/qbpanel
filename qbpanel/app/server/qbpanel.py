#!/usr/bin/env python3
"""qbpanel : a fnOS native BitTorrent control panel.

Pure Python 3 standard library. Serves the web UI, stores configuration in
$TRIM_PKGVAR and reverse-proxies requests to the configured
qBittorrent / Transmission instance so the browser never needs direct access
to the downloader and its credentials stay server side.

A background worker watches the download queue so finished torrents can raise
notifications, and the maintenance section can install a newer package on
request (the installer runs detached from this process).
"""
import base64
import json
import mimetypes
import os
import re
import socket
import ssl
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from html import unescape as html_unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import backends  # noqa: E402
import notify  # noqa: E402
from backends import (  # noqa: E402
    APP_NAME,
    VERSION,
    TRClient,
    Store,
    log,
    make_client,
    var_dir,
    web_dir,
)

STORE = None
CLIENTS = {}
CLIENTS_LOCK = threading.RLock()

EXTRA_MIME = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".map": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".wasm": "application/wasm",
}

# qBittorrent 5.0 renamed these endpoints and removed the 4.x names. Try the
# alias whenever the requested path 404s so one UI works across both majors.
QB_ALIASES = {
    "/api/v2/torrents/pause": ("/api/v2/torrents/stop",),
    "/api/v2/torrents/resume": ("/api/v2/torrents/start",),
}


def guess_type(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in EXTRA_MIME:
        return EXTRA_MIME[ext]
    return mimetypes.guess_type(path)[0] or "application/octet-stream"


def client_for(server):
    key = server.get("id") or "default"
    fp = json.dumps(
        {k: server.get(k) for k in ("url", "username", "password", "kind", "verify_ssl")},
        sort_keys=True,
    )
    with CLIENTS_LOCK:
        ent = CLIENTS.get(key)
        if ent and ent[0] == fp:
            return ent[1]
        cli = make_client(server)
        CLIENTS[key] = (fp, cli)
        return cli


def normalize_url(u):
    """Server identity for duplicate detection - case and trailing slash free."""
    return (u or "").strip().rstrip("/").lower()


def public_server(srv):
    out = {
        "id": srv.get("id"),
        "name": srv.get("name") or srv.get("url") or "server",
        "kind": srv.get("kind") or "qbittorrent",
        "url": srv.get("url") or "",
        "username": srv.get("username") or "",
        "verify_ssl": bool(srv.get("verify_ssl", False)),
        "has_password": bool(srv.get("password")),
    }
    return out


def reset_clients():
    """Drop cached clients - call after the server list changes wholesale."""
    with CLIENTS_LOCK:
        CLIENTS.clear()


# --------------------------------------------------------------------------
# automatic backups
# --------------------------------------------------------------------------
BACKUP_STATE_FILE = os.path.join(var_dir(), "backup-state.json")


def load_backup_state():
    try:
        with open(BACKUP_STATE_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_backup_state(state):
    try:
        tmp = BACKUP_STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
        os.replace(tmp, BACKUP_STATE_FILE)
    except Exception:
        pass


def auto_backup_settings():
    st = (STORE.data.get("settings") or {}) if STORE else {}
    try:
        interval = int(st.get("auto_backup_interval_hours") or 24)
    except (TypeError, ValueError):
        interval = 24
    try:
        retention = int(st.get("auto_backup_retention_days") or 30)
    except (TypeError, ValueError):
        retention = 30
    return {
        "enabled": bool(st.get("auto_backup_enabled")),
        "interval_hours": max(backends.INTERVAL_MIN_HOURS, min(backends.INTERVAL_MAX_HOURS, interval)),
        "retention_days": max(backends.RETENTION_MIN_DAYS, min(backends.RETENTION_MAX_DAYS, retention)),
    }


def run_auto_backup(force=False):
    cfg = auto_backup_settings()
    if not cfg["enabled"] and not force:
        return {"ok": True, "skipped": "disabled"}
    state = load_backup_state()
    now = time.time()
    if not force and state.get("last_success"):
        try:
            due = float(state["last_success"]) + cfg["interval_hours"] * 3600
        except (TypeError, ValueError):
            due = 0
        if now < due:
            return {"ok": True, "skipped": "not_due"}
    try:
        data = backends.make_backup(STORE, "auto")
        path = backends.write_backup(data)
        removed = backends.prune_backups(cfg["retention_days"])
        state.update({
            "last_success": int(now),
            "last_attempt": int(now),
            "last_path": path,
            "last_error": "",
            "removed": removed,
        })
        save_backup_state(state)
        log("auto backup -> %s (pruned %d)" % (path, removed))
        return {"ok": True, "path": path, "removed": removed}
    except Exception as exc:
        state.update({"last_attempt": int(now), "last_error": repr(exc)})
        save_backup_state(state)
        log("auto backup failed: %r" % (exc,))
        return {"ok": False, "error": repr(exc)}


def backup_status():
    cfg = auto_backup_settings()
    state = load_backup_state()
    items = backends.list_backups()
    try:
        last = int(state.get("last_success") or 0)
    except (TypeError, ValueError):
        last = 0
    nxt = (last + cfg["interval_hours"] * 3600) if (cfg["enabled"] and last) else 0
    return {
        "enabled": cfg["enabled"],
        "interval_hours": cfg["interval_hours"],
        "retention_days": cfg["retention_days"],
        "interval_min": backends.INTERVAL_MIN_HOURS,
        "interval_max": backends.INTERVAL_MAX_HOURS,
        "retention_min": backends.RETENTION_MIN_DAYS,
        "retention_max": backends.RETENTION_MAX_DAYS,
        "prefix": backends.BACKUP_PREFIX,
        "directory": backends.backup_dir(),
        "share_dir": backends.share_dir(),
        "last_success": last,
        "next_run": nxt,
        "last_error": state.get("last_error") or "",
        "count": len(items),
        "backups": [
            {"name": b["name"], "size": b["size"], "mtime": b["mtime"]} for b in items
        ],
    }


def backup_thread():
    time.sleep(15)
    while True:
        try:
            run_auto_backup()
        except Exception as exc:
            log("auto backup loop error: %r" % (exc,))
        time.sleep(300)


# --------------------------------------------------------------------------
# release check
#
# Reads the project's published releases and compares the tag against the
# running VERSION. Three paths, tried in order:
#   1. the REST API (rich payload: notes + asset list)
#   2. the releases Atom feed (no rate limit, notes as escaped HTML)
#   3. the "expanded assets" HTML fragment for the tag (download links)
# The API allows only 60 anonymous calls per hour per IP, and a busy home
# network can burn through that - 403 from step 1 is therefore treated as
# "try the feed", not as a failure.
# --------------------------------------------------------------------------
RELEASE_API = "https://api.github.com"
RELEASE_WEB = "https://github.com"
RELEASE_REPO = "Smi13zZ/qbpanel"
RELEASE_TTL = 900
RELEASE_CACHE = {"at": 0.0, "payload": None}
RELEASE_FAIL = {"at": 0.0, "payload": None}
RELEASE_LOCK = threading.Lock()


def version_tuple(value):
    """'v26.10.21' -> (26, 10, 21, 0) so plain tuple comparison orders builds."""
    nums = [int(p) for p in re.findall(r"\d+", str(value or ""))[:4]]
    while len(nums) < 4:
        nums.append(0)
    return tuple(nums)


def release_settings():
    st = (STORE.data.get("settings") or {}) if STORE else {}
    repo = str(st.get("update_repo") or RELEASE_REPO).strip().strip("/") or RELEASE_REPO
    base = str(st.get("update_api_base") or RELEASE_API).strip().rstrip("/") or RELEASE_API
    return repo, base


class UpdateError(Exception):
    """A failure carrying a stable code so the browser can translate it.

    The Chinese sentence in str(exc) stays as the fallback for the panel log
    and for anything that does not know the code; the dotted code is what the
    UI renders, which keeps the English interface free of Chinese text.
    """

    def __init__(self, code, detail="", arg=""):
        Exception.__init__(self, detail or code)
        self.code = code
        self.arg = arg


def error_code(exc):
    """Stable identifier for a failure the browser can translate.

    Empty string means "no known code" - the caller then shows the raw text.
    """
    if isinstance(exc, UpdateError):
        return exc.code
    if isinstance(exc, urllib.error.HTTPError):
        # 401 是 token 无效/过期：GitHub 这时回 401 而不是 403，认不出来就只剩
        # 一句「HTTP 401」，用户不知道是自己的 token 填错了。
        if exc.code == 401:
            return "gh401"
        if exc.code == 403:
            return "gh403"
        if exc.code == 404:
            return "gh404"
        return ""
    if isinstance(exc, urllib.error.URLError):
        inner = getattr(exc, "reason", None)
        return error_code(inner) if inner is not None else ""
    if isinstance(exc, socket.timeout):
        return "netTimeout"
    if isinstance(exc, socket.gaierror):
        return "netDns"
    if isinstance(exc, ConnectionRefusedError):
        return "netRefused"
    if isinstance(exc, ConnectionResetError):
        return "netReset"
    if isinstance(exc, ssl.SSLError):
        return "netTls"
    return ""


def describe_error(exc):
    """One line the user can act on, for any network failure.

    Used by the release lookup and the package download alike, so the same
    failure reads the same way wherever it surfaces. Anything unrecognised
    falls through to the raw text rather than hiding it.
    """
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 401:
            return "HTTP 401（GitHub Token 无效或已过期）"
        if exc.code == 403:
            return "HTTP 403（GitHub 接口限流）"
        if exc.code == 404:
            return "HTTP 404（仓库或发布不存在）"
        return "HTTP %d" % exc.code
    # urllib wraps the real cause: unwrap once and read it with the rules below
    if isinstance(exc, urllib.error.URLError):
        return describe_error(getattr(exc, "reason", None) or exc)
    if isinstance(exc, socket.timeout):
        return "请求超时"
    if isinstance(exc, socket.gaierror):
        return "域名解析失败，请检查设备的网络与 DNS 设置"
    if isinstance(exc, ConnectionRefusedError):
        return "连接被拒绝，对方没有应答"
    if isinstance(exc, ConnectionResetError):
        return "连接被中断，请重试"
    if isinstance(exc, ssl.SSLError):
        return "TLS 握手失败，请检查设备的证书与时间"
    return str(exc) or exc.__class__.__name__


#: 更新专用代理。只作用于「查新版本」与「下载更新包」——
#: 用户配它是为了连 GitHub，不是想让整个面板都绕道。
#: 空串 = 直连。带认证写成 http://user:pass@host:port。
UPDATE_PROXY = {"url": ""}
_PROXY_SCHEMES = ("http://", "https://")


def normalize_proxy(value):
    """把用户填的地址收敛成可直接用的形式；不支持或为空返回空串（直连）。

    「填了 host:port 忘了协议」最常见，自动补 http:// —— 否则 urllib 会把它
    当成相对路径，报一个完全看不懂的错。
    """
    text = str(value or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "http://" + text
    if not text.lower().startswith(_PROXY_SCHEMES):
        return ""
    return text


def proxy_unsupported(value):
    """填的值像是代理地址但协议不支持时返回 True（用于给用户提示）。"""
    text = str(value or "").strip().lower()
    if not text:
        return False
    return "://" in text and not text.startswith(_PROXY_SCHEMES)


def set_update_proxy(value):
    """设置更新专用代理，返回收敛后的值。"""
    UPDATE_PROXY["url"] = normalize_proxy(value)
    return UPDATE_PROXY["url"]


def get_update_proxy():
    return UPDATE_PROXY["url"]


# ------------------------------------------------------------- GitHub token ---
# 匿名 API 额度按出口 IP 计，每小时 60 次；家用宽带共享 IP，经常抢不到。
# 带上 token 是 5000 次/小时、按 token 计，而且走完整 JSON 接口，
# 不必退到 atom 那种摊平过的 HTML。空串表示不认证。
UPDATE_TOKEN = {"val": ""}

#: 最近一次 API 响应的配额快照。
_RATE = {}


#: GitHub 的 token 只有这几种前缀。匿名请求被误填成代理地址之类的东西时，
#: 请求会带着一个必然 401 的 Authorization 头，而额度是记不到的 —— 界面
#: 上只剩「暂时读不到」。在这里挡下来，保存当场就报错，用户能立刻改。
_TOKEN_PREFIXES = ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_")


class TokenFormatError(ValueError):
    """填进来的内容不像一个 GitHub token。"""

    def __init__(self, value):
        self.value = value
        super().__init__("tokenInvalid")


def looks_like_token(text):
    """长度与前缀都像才放行。

    不能只查前缀：`ghp_` 后面跟一两个字符也是错的，那种请求同样 401，
    白白多一轮排查。GitHub 的 token 最短也有 40 字符量级。
    """
    text = str(text or "").strip()
    if not text:
        return True                       # 空串＝回到匿名，合法
    if len(text) < 20:
        return False
    return text.startswith(_TOKEN_PREFIXES)


def set_update_token(value):
    """由启动流程与设置保存注入；空串回到匿名。

    换 token 后把上一条额度记录清掉：那条是上一次请求（多半是匿名的）返回的，
    留着会让界面在拿到新额度之前继续显示旧的 60/小时。

    格式不像 GitHub token 时抛 TokenFormatError，调用方据此拒绝保存：
    存进去只会让每次检查都 401，问题被推迟到「额度怎么读不到」才暴露。
    """
    text = str(value or "").strip()
    if not looks_like_token(text):
        raise TokenFormatError(text)
    UPDATE_TOKEN["val"] = text
    _RATE.pop("limit", None)
    _RATE.pop("remaining", None)
    _RATE.pop("reset", None)
    _RATE.pop("authenticated", None)
    return UPDATE_TOKEN["val"]


def get_update_token():
    return UPDATE_TOKEN["val"]


def _auth_headers(url):
    """只有 api.github.com 才带 token。

    安全底线：token 绝不能跟着请求跑到代理、Release 下载地址或任何
    第三方域名上去 —— 那些地方不归 GitHub 管。
    """
    tok = UPDATE_TOKEN["val"]
    if not tok:
        return {}
    if not str(url or "").lower().startswith("https://api.github.com/"):
        return {}
    return {"Authorization": "Bearer " + tok}


def _remember_rate(headers, authenticated=None):
    """记下 x-ratelimit-*，供界面显示「额度剩余 N」。

    authenticated 要跟这批额度一起存：额度是「某一次请求」的返回，而是否认证
    取决于那一次请求有没有带 token。原先 quota() 用「现在存没存 token」去标注
    上一次请求的额度，两者不同源 —— 刚填上 token 但那次请求走了订阅源（不占额度、
    不带 x-ratelimit-*）时，界面上就会显示「剩余 43/60（已认证）」这种自相矛盾的
    组合：limit 还是匿名那一档的 60。
    """
    if not headers:
        return
    try:
        limit = headers.get("x-ratelimit-limit")
        remaining = headers.get("x-ratelimit-remaining")
        reset = headers.get("x-ratelimit-reset")
    except AttributeError:
        return
    if limit is None and remaining is None:
        return
    try:
        _RATE.clear()
        if limit is not None:
            _RATE["limit"] = int(limit)
        if remaining is not None:
            _RATE["remaining"] = int(remaining)
        if reset is not None:
            _RATE["reset"] = int(reset)
        if authenticated is not None:
            _RATE["authenticated"] = bool(authenticated)
        _RATE.pop("auth_invalid", None)
    except (TypeError, ValueError):
        pass


def quota():
    """当前配额快照；没查过返回只含 authenticated 的 dict。

    额度里自带 authenticated 时以它为准（那是真正发请求时的状态）；没有额度
    记录时（还没查过、或只走了订阅源）才回落到「现在存没存 token」。
    """
    out = dict(_RATE)
    if "authenticated" not in out:
        out["authenticated"] = bool(UPDATE_TOKEN["val"])
    return out


def _update_opener():
    """配了代理就返回带 ProxyHandler 的 opener，否则 None（保持默认行为）。"""
    url = UPDATE_PROXY["url"]
    if not url:
        return None
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": url, "https": url}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()))


def http_get(url, timeout=8, accept=None, update_proxy=False):
    headers = {"User-Agent": "qBpanel/" + VERSION}
    if accept:
        headers["Accept"] = accept
    auth = _auth_headers(url)
    headers.update(auth)
    # 这次请求到底带没带 token，要跟着返回的额度一起记下来（见 _remember_rate）
    authed = bool(auth)
    req = urllib.request.Request(url, headers=headers)
    try:
        if update_proxy:
            opener = _update_opener()
            if opener is not None:
                with opener.open(req, timeout=timeout) as resp:
                    _remember_rate(getattr(resp, "headers", None), authed)
                    return resp.read().decode("utf-8", "replace")
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            _remember_rate(getattr(resp, "headers", None), authed)
            return resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        # 403/429 的响应头里就带着额度（剩余 0、limit 60），这正是用户最需要
        # 看到那行数字的时候。原先只在成功路径记额度，一被限流就再也记不到，
        # 界面上「接口额度」那一整行直接消失 —— 看起来像功能没了。
        _remember_rate(getattr(exc, "headers", None), authed)
        if exc.code == 401:
            # 401 的头里没有 x-ratelimit-*，额度是空的。留一个标记，界面才能说
            # 「Token 无效」而不是含糊的「暂时读不到」。
            _RATE["auth_invalid"] = True
            _RATE["authenticated"] = authed
        raise


def strip_html(raw):
    """Atom feeds carry escaped HTML - flatten it to readable plain text."""
    text = html_unescape(raw or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|li|h[1-6])>", "\n", text, flags=re.I)
    text = re.sub(r"<li[^>]*>", "· ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html_unescape(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()



def _html_to_markdown(raw):
    """把订阅源里的 HTML 正文转回 Markdown，供面板渲染。

    与 _strip_html 的分工：那个是给推送用的纯文本（通知里不渲染标记，
    留着 ** 只会变成一堆符号）；面板是把正文当 Markdown 渲染的，
    摊平后加粗、列表全丢，只剩裸文本，协议头还会被前端认成链接。
    """
    # 用已导入的 html_unescape：本模块只有 `from html import unescape as
    # html_unescape`，没有 `import html`，写 _html.unescape 会抛 NameError。
    # 这条恰恰在「接口不可用、退回订阅源」那条路上，一旦触发就是整次检查失败。
    text = html_unescape(raw or "")
    # 行内 <br> 用「两个空格 + 换行」表示段内换行；直接写裸换行会与段间距
    # 混在一起，把列表项拆成两个段落。
    text = re.sub(r"[ \t]*<br\s*/?>[ \t]*\n?", "  \n", text, flags=re.I)
    text = re.sub(r"<h([1-6])[^>]*>(.*?)</h\1>",
                  lambda m: "\n" + "#" * int(m.group(1)) + " " + m.group(2).strip() + "\n",
                  text, flags=re.I | re.S)
    text = re.sub(r"<(strong|b)[^>]*>(.*?)</\1>", r"**\2**", text, flags=re.I | re.S)
    text = re.sub(r"<(em|i)[^>]*>(.*?)</\1>", r"*\2*", text, flags=re.I | re.S)
    text = re.sub(r"<code[^>]*>(.*?)</code>", r"`\1`", text, flags=re.I | re.S)
    # 列表项：结束后只留一个换行，不要空行 —— Markdown 里空行会结束整个列表
    text = re.sub(r"[ \t]*<li[^>]*>(.*?)</li>[ \t]*\n?", lambda m: "- " + m.group(1).strip() + "\n",
                  text, flags=re.I | re.S)
    # 列表容器自身不产生额外换行，否则会与项尾的换行叠加成空行
    text = re.sub(r"</(ul|ol)>[ \t]*\n?", "", text, flags=re.I)
    text = re.sub(r"<(ul|ol)[^>]*>[ \t]*\n?", "", text, flags=re.I)
    text = re.sub(r"</(p|div|h[1-6]|tr|blockquote)>[ \t]*\n?", "\n\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html_unescape(text)
    text = re.sub(r"(?<!  )[ \t]+\n", "\n", text)
    text = re.sub(r"  \n\n+", "  \n", text)
    text = re.sub(r"\n[ \t]*\n(?=[\s\S]*?\n[ \t]*\n)", "\n\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()

def release_from_api(repo, base):
    raw = http_get("%s/repos/%s/releases/latest" % (base, repo), accept="application/vnd.github+json", update_proxy=True)
    rel = json.loads(raw)
    tag = str(rel.get("tag_name") or rel.get("name") or "").strip()
    return {
        "tag": tag,
        "name": str(rel.get("name") or tag),
        "notes": str(rel.get("body") or ""),
        "published_at": str(rel.get("published_at") or ""),
        "html_url": str(rel.get("html_url") or ""),
        "assets": [
            {
                "name": str(a.get("name") or ""),
                "size": int(a.get("size") or 0),
                "url": str(a.get("browser_download_url") or ""),
            }
            for a in (rel.get("assets") or [])
            if a.get("browser_download_url")
        ],
        "source": "api",
    }


def release_from_atom(repo):
    xml = http_get("%s/%s/releases.atom" % (RELEASE_WEB, repo), update_proxy=True)
    entry = re.search(r"<entry>(.*?)</entry>", xml, re.S)
    if not entry:
        raise ValueError("发布订阅源里没有条目")
    block = entry.group(1)
    title = re.search(r"<title>(.*?)</title>", block, re.S)
    link = re.search(r'<link[^>]+rel="alternate"[^>]+href="([^"]+)"', block)
    updated = re.search(r"<updated>(.*?)</updated>", block, re.S)
    body = re.search(r"<content[^>]*>(.*?)</content>", block, re.S)
    url = html_unescape(link.group(1)) if link else ""
    tag = ""
    m = re.search(r"/tag/([^/]+)$", url)
    if m:
        tag = m.group(1)
    if not tag and title:
        m = re.search(r"(v?\d+(?:\.\d+)+)", title.group(1))
        tag = m.group(1) if m else ""
    return {
        "tag": tag,
        "name": html_unescape(strip_html(title.group(1))) if title else tag,
        "notes": strip_html(body.group(1)) if body else "",
        # 面板按 Markdown 渲染，给它保留结构的那一份
        "notes_md": _html_to_markdown(body.group(1)) if body else "",
        "published_at": updated.group(1) if updated else "",
        "html_url": url,
        "assets": [],
        "source": "atom",
    }


def assets_from_html(repo, tag):
    """The release page renders its asset list in a separate fragment - no API
    quota involved, which is what makes one-click update work while rate limited."""
    if not tag:
        return []
    page = http_get("%s/%s/releases/expanded_assets/%s" % (RELEASE_WEB, repo, urllib.parse.quote(tag)), update_proxy=True)
    out = []
    seen = set()
    # the visible name sits in a nested <span>, so take it from the URL itself
    for href in re.findall(r'href="(/[^"]+/releases/download/[^"]+)"', page):
        href = html_unescape(href)
        if href in seen:
            continue
        seen.add(href)
        name = urllib.parse.unquote(href.rsplit("/", 1)[-1])
        out.append({"name": name, "size": 0, "url": RELEASE_WEB + href})
    return out


def check_update(force=False):
    repo, base = release_settings()
    now = time.time()
    with RELEASE_LOCK:
        cached = RELEASE_CACHE["payload"]
        if not force and cached and now - RELEASE_CACHE["at"] < RELEASE_TTL:
            return dict(cached)
        # a failed lookup is cached for a minute: without this every page load
        # retried a rate-limited API and dug the hole deeper
        if not force and RELEASE_FAIL["payload"] and now - RELEASE_FAIL["at"] < 60:
            return dict(RELEASE_FAIL["payload"])
    out = {
        "ok": True,
        # 配额快照：界面据此显示「匿名 60/小时」还是「带 token 5000/小时」
        "quota": quota(),
        "latest": "",
        "has_update": False,
        "notes": "",
        "notes_md": "",
        "published_at": "",
        "html_url": "",
        "repo": repo,
        "assets": [],
        "checked_at": int(now),
        "error": "",
        "error_code": "",
    }
    rel = None
    first_error = ""
    first_code = ""
    try:
        rel = release_from_api(repo, base)
    except Exception as exc:
        first_error = describe_error(exc)
        first_code = error_code(exc)
        log("release api failed (%s), falling back to the feed" % first_error)
    if rel is None:
        try:
            rel = release_from_atom(repo)
        except Exception as exc:
            # 两条路都断了才报错。报哪条更说明问题？
            # 接口那条通常只是限流/超时，订阅源那条才是真正卡住的地方（不占额度，
            # 接口失败时它本该兜住）。原先把接口那条顶上来，用户看到的是「限流」，
            # 于是以为是等一会儿的事，实际是退路自己坏了。所以这里以第二条为准，
            # 把接口那条并进日志。
            log("release feed failed: %s" % describe_error(exc))
            out["ok"] = False
            out["error"] = describe_error(exc) or first_error
            out["error_code"] = error_code(exc) or first_code
            log("release check failed: %s" % out["error"])
            # 这一刻才取额度：out 是在发请求之前造的，那时还没有 401/403，
            # 也就没有 auth_invalid 与 x-ratelimit-*。
            out["quota"] = quota()
            with RELEASE_LOCK:
                RELEASE_FAIL["at"] = now
                RELEASE_FAIL["payload"] = dict(out)
            return out

    tag = (rel.get("tag") or "").strip()
    latest = tag[1:] if tag[:1] in ("v", "V") else tag
    out["latest"] = latest or tag
    out["notes"] = (rel.get("notes") or "")[:6000]
    # notes_md 只有订阅源那条路才有（那里的正文是 HTML，能转回 Markdown）。
    # 接口那条路给的是 Release 正文原文，本身就是 Markdown —— 它只会填 notes，
    # 于是「接口能通」时面板反而拿不到正文，版本更新说明一片空白，只有限流
    # 退到订阅源时才显示。这里补上：notes_md 为空时直接用 notes 顶替。
    out["notes_md"] = (rel.get("notes_md") or rel.get("notes") or "")[:6000]
    out["published_at"] = rel.get("published_at") or ""
    out["html_url"] = rel.get("html_url") or ""
    assets = rel.get("assets") or []
    if not assets and latest:
        try:
            assets = assets_from_html(repo, tag or ("v" + latest))
        except Exception as exc:
            log("asset list unavailable: %s" % describe_error(exc))
    out["assets"] = assets
    out["has_update"] = bool(latest) and version_tuple(latest) > version_tuple(VERSION)
    # 同上：真正发完请求之后才取额度（atom 那条路不占额度，但 403 那次带回来的
    # x-ratelimit-* 正是在这一刻才有意义）。
    out["quota"] = quota()
    with RELEASE_LOCK:
        RELEASE_CACHE["at"] = now
        RELEASE_CACHE["payload"] = dict(out)
    notify_update_event(out)
    return out


# --------------------------------------------------------------------------
# notifications
#
# Two event sources: a torrent leaving "downloading" (completion monitor) and a
# newer release appearing. Both fan out to the configured channels through
# notify.send(); a failure is logged per channel and never breaks the loop.
# --------------------------------------------------------------------------
NOTIFY_STATE_FILE = os.path.join(var_dir(), "notify-state.json")
NOTIFY_STATE_LOCK = threading.Lock()
# The completion monitor polls every server in turn, so one dead downloader
# must not eat the whole cycle: keep each snapshot call short, and stop asking
# a server that keeps failing for a while.
NOTIFY_POLL_TIMEOUT = 12
NOTIFY_FAIL_SKIP_AFTER = 2
NOTIFY_FAIL_SKIP_SECS = 300
NOTIFY_FAIL = {}
NOTIFY_FAIL_LOCK = threading.Lock()


def notify_fail_skip(sid, now):
    """True while a repeatedly failing server is resting, so the loop stays
    responsive instead of waiting on the same dead host every cycle."""
    with NOTIFY_FAIL_LOCK:
        ent = NOTIFY_FAIL.get(sid)
        return bool(ent) and ent[1] > now


def notify_fail_note(sid, failed, now):
    with NOTIFY_FAIL_LOCK:
        if not failed:
            NOTIFY_FAIL.pop(sid, None)
            return
        fails = (NOTIFY_FAIL.get(sid) or [0, 0.0])[0] + 1
        skip_until = now + NOTIFY_FAIL_SKIP_SECS if fails >= NOTIFY_FAIL_SKIP_AFTER else 0.0
        NOTIFY_FAIL[sid] = [fails, skip_until]


def default_notify_settings():
    return {"enabled": False, "on_complete": True, "on_error": True,
            "on_update": True, "channels": []}


def ui_lang():
    """面板界面语言，推送给所有渠道共用一套：界面英文就发英文。"""
    try:
        st = (STORE.data.get("settings") or {}) if STORE else {}
        return notify.normalize_lang(st.get("lang"))
    except Exception:                      # noqa: BLE001 - 读不到就按默认中文
        return "zh"


def notify_settings():
    st = (STORE.data.get("settings") or {}) if STORE else {}
    raw = st.get("notify")
    cfg = default_notify_settings()
    if isinstance(raw, dict):
        cfg["enabled"] = bool(raw.get("enabled"))
        cfg["on_complete"] = bool(raw.get("on_complete", True))
        # 任务出错（磁盘满、做种被删、种子损坏）以前一条都不推
        cfg["on_error"] = bool(raw.get("on_error", True))
        cfg["on_update"] = bool(raw.get("on_update", True))
        if isinstance(raw.get("channels"), list):
            cfg["channels"] = [c for c in raw["channels"] if isinstance(c, dict)]
    return cfg


def save_notify_settings(cfg):
    with STORE._lock:
        st = STORE.data.setdefault("settings", {})
        st["notify"] = cfg
        STORE.save()


def load_notify_state():
    try:
        with open(NOTIFY_STATE_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_notify_state(state):
    try:
        tmp = NOTIFY_STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(tmp, NOTIFY_STATE_FILE)
    except Exception as exc:
        log("notify state save failed: %r" % (exc,))


# --------------------------------------------------------------------------
# delivery records
#
# Every attempt - the two automatic events and the "test" button - is written
# here, so the settings page can answer "did it really go out, and what was in
# it?" without digging through the service log. Newest first, ring buffered.
# --------------------------------------------------------------------------
NOTIFY_LOG_FILE = os.path.join(var_dir(), "notify-log.json")
NOTIFY_LOG_LOCK = threading.Lock()
NOTIFY_LOG_MAX = 200
NOTIFY_LOG_BODY = 600


def load_notify_log():
    try:
        with open(NOTIFY_LOG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    recs = data.get("records") if isinstance(data, dict) else data
    if not isinstance(recs, list):
        return []
    return [r for r in recs if isinstance(r, dict)]


def save_notify_log(records):
    try:
        tmp = NOTIFY_LOG_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"records": records}, f, ensure_ascii=False)
        os.replace(tmp, NOTIFY_LOG_FILE)
    except Exception as exc:
        log("notify log save failed: %r" % (exc,))


def clear_notify_log():
    with NOTIFY_LOG_LOCK:
        save_notify_log([])


def record_delivery(channel, title, body, event, res, server=""):
    """Append one delivery attempt. The message body is kept - that is the
    whole point of the record - but channel secrets never are: they live in
    config.json only."""
    rec = {
        "id": uuid.uuid4().hex[:12],
        "at": int(time.time()),
        "event": event or "manual",
        "server": str(server or "")[:80],
        "channel": channel.get("name") or channel.get("type") or "",
        "channel_id": channel.get("id") or "",
        "type": channel.get("type") or "",
        "ok": bool(res.get("ok")),
        "detail": str(res.get("detail") or "")[:300],
        "title": str(title or "")[:200],
        "body": str(body or "")[:NOTIFY_LOG_BODY],
    }
    with NOTIFY_LOG_LOCK:
        recs = load_notify_log()
        recs.insert(0, rec)
        if len(recs) > NOTIFY_LOG_MAX:
            del recs[NOTIFY_LOG_MAX:]
        save_notify_log(recs)
    return rec


def dispatch(title, body, event="", server=""):
    """Fan a message out to every enabled channel."""
    cfg = notify_settings()
    results = []
    if not cfg["enabled"]:
        return results
    for ch in cfg["channels"]:
        if not ch.get("enabled", True):
            continue
        res = notify.send(ch, title, body)
        record_delivery(ch, title, body, event, res, server)
        results.append({
            "id": ch.get("id") or "",
            "name": ch.get("name") or ch.get("type") or "",
            "ok": bool(res.get("ok")),
            "detail": res.get("detail") or "",
        })
        if not res.get("ok"):
            log("notify[%s] failed: %s" % (ch.get("name"), res.get("detail")))
    return results


def notify_update_event(info):
    """Announce a release once - repeated checks for the same tag stay silent."""
    cfg = notify_settings()
    if not (cfg["enabled"] and cfg["on_update"]):
        return
    latest = (info or {}).get("latest") or ""
    if not latest or not info.get("has_update"):
        return
    with NOTIFY_STATE_LOCK:
        state = load_notify_state()
        if state.get("last_update_notified") == latest:
            return
        state["last_update_notified"] = latest
        save_notify_state(state)
    lang = ui_lang()
    title, body = notify.update_message(
        "qBpanel", VERSION, latest, (info or {}).get("notes") or "", lang)
    dispatch(title, body, event="update")


def torrents_snapshot(server=None):
    """Torrent list of one server - the current one when none is given.

    Returns None (not an empty list) when the server could not be read, so the
    completion monitor can tell "no torrents" from "unreachable".
    """
    srv = server or STORE.current()
    if not srv:
        return None
    cli = client_for(srv)
    if isinstance(cli, TRClient):
        return cli.torrents_info()
    res = cli.api("GET", "/api/v2/torrents/info", timeout=NOTIFY_POLL_TIMEOUT)
    if res.status != 200:
        return None
    try:
        data = json.loads(res.text)
    except Exception:
        return None
    return data if isinstance(data, list) else None


def human_size(num):
    try:
        num = float(num or 0)
    except (TypeError, ValueError):
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return ("%d %s" % (num, unit)) if unit == "B" else ("%.2f %s" % (num, unit))
        num /= 1024.0
    return "-"


def notify_server_bucket(state, sid):
    """Per-server seen/done bookkeeping.

    The same torrent can exist on two servers (identical info hash), so a flat
    map would let the first server's completion mask the second one's.
    """
    buckets = state.get("servers")
    if not isinstance(buckets, dict):
        buckets = {}
        state["servers"] = buckets
    bucket = buckets.get(sid)
    if not isinstance(bucket, dict):
        bucket = {}
        buckets[sid] = bucket
    if not isinstance(bucket.get("done"), dict):
        bucket["done"] = {}
    if not isinstance(bucket.get("seen"), dict):
        bucket["seen"] = {}
    # 出错通知的去重：err 记「已经为哪种状态推过」，errSeen 记上一轮看到的状态。
    # 状态回到正常就把它从 err 里移除，等于重新布防 —— 同一个种子修好后又坏了
    # 还会再推一次，但停在同一个错误上不会反复刷。
    if not isinstance(bucket.get("err"), dict):
        bucket["err"] = {}
    if not isinstance(bucket.get("errSeen"), dict):
        bucket["errSeen"] = {}
    return bucket


def migrate_notify_state(state):
    """<= 26.10.27 kept a flat done/seen map, and only for the current server.
    Fold it into that server's bucket so nothing gets re-announced on upgrade."""
    if isinstance(state.get("servers"), dict):
        state.pop("done", None)
        state.pop("seen", None)
        return
    done = state.pop("done", None)
    seen = state.pop("seen", None)
    if not (isinstance(done, dict) and isinstance(seen, dict)):
        return
    if not (done or seen):
        return
    srv = STORE.current() if STORE else None
    sid = (srv or {}).get("id") or ""
    if sid:
        state["servers"] = {sid: {"done": done, "seen": seen}}


def drop_notify_server_state(sid):
    """Forget a removed server, so a re-added one starts from a clean slate."""
    if not sid:
        return
    with NOTIFY_FAIL_LOCK:
        NOTIFY_FAIL.pop(sid, None)
    with NOTIFY_STATE_LOCK:
        state = load_notify_state()
        buckets = state.get("servers")
        if isinstance(buckets, dict) and sid in buckets:
            buckets.pop(sid, None)
            save_notify_state(state)


def apply_completions(state, srv, items, multi, out):
    """Fold one server's snapshot into the state and append finished events.

    Torrents that are already complete when first seen are recorded silently,
    so a first run (or a freshly added server) never fires a burst.
    """
    sid = srv.get("id") or ""
    name = srv.get("name") or srv.get("url") or sid
    lang = ui_lang()
    bucket = notify_server_bucket(state, sid)
    done = bucket["done"]
    seen = bucket["seen"]
    changed = False
    for t in items:
        h = str(t.get("hash") or "")
        if not h or h in done:
            continue
        if h not in seen:
            # first sighting: remember it, but never notify yet
            seen[h] = 1
            changed = True
            if float(t.get("progress") or 0) >= 0.999:
                done[h] = int(time.time())
            continue
        if float(t.get("progress") or 0) >= 0.999:
            tname = str(t.get("name") or h)
            size = human_size(t.get("size") or t.get("total_size"))
            path = str(t.get("save_path") or t.get("download_dir") or "")
            zh_lines = ["任务：%s" % tname, "大小：%s" % size]
            en_lines = ["Task: %s" % tname, "Size: %s" % size]
            if path:
                zh_lines.append("路径：%s" % path)
                en_lines.append("Saved to: %s" % path)
            if multi:
                # 管着多台下载器时必须带来源，否则分不清是哪台完成的。
                # 来源写在正文里而不是标题：标题前缀会把任务本身的含义挤到
                # 手机通知横幅的第二行，收件人扫一眼只看得到服务器名。
                zh_lines.insert(0, "服务器：%s" % name)
                en_lines.insert(0, "Server: %s" % name)
            title, body = notify.render(
                "qBpanel 下载完成", "qBpanel download complete",
                zh_lines, en_lines, lang)
            out.append((title, body, name))
            done[h] = int(time.time())
            seen.pop(h, None)
            changed = True
    if changed and len(done) > 500:
        for k in sorted(done, key=lambda x: done[x])[:-400]:
            done.pop(k, None)
    return changed


#: qBittorrent 里表示「这个种子真的坏了」的状态。pausedDL 是用户主动暂停，
#: stalledDL 只是暂时没有可用源，都不该报警 —— 那会把噪音当故障。
NOTIFY_ERROR_STATES = ("error", "missingFiles")


def apply_errors(state, srv, items, multi, out):
    """把一台服务器的快照折进状态，把「刚出错」的条目追加到 out。

    只在状态**首次**落进 NOTIFY_ERROR_STATES 时推一次；状态回到正常就把
    去重记录清掉，等于重新布防。
    """
    sid = srv.get("id") or ""
    name = srv.get("name") or srv.get("url") or sid
    label = srv.get("name") or srv.get("url") or sid
    bucket = notify_server_bucket(state, sid)
    err = bucket["err"]
    err_seen = bucket["errSeen"]
    changed = False
    alive = set()
    for t in items:
        h = str(t.get("hash") or "")
        if not h:
            continue
        alive.add(h)
        raw_state = str(t.get("state") or "").strip()
        low = raw_state.lower()
        prev = err_seen.get(h)
        err_seen[h] = low
        changed = changed or (prev != low)
        bad = low in [s.lower() for s in NOTIFY_ERROR_STATES]
        if not bad:
            # 恢复正常：撤掉去重，下次再坏还能推
            if h in err:
                err.pop(h, None)
                changed = True
            continue
        if err.get(h) == low:
            continue                       # 同一状态已经推过
        tname = str(t.get("name") or h)
        size = human_size(t.get("size") or t.get("total_size"))
        path = str(t.get("save_path") or t.get("download_dir") or "")
        reason_zh = "文件缺失（种子指向的文件不在了）" if low == "missingfiles" else "任务进入错误状态"
        reason_en = ("Files missing (the torrent's data is gone)" if low == "missingfiles"
                     else "The torrent entered an error state")
        zh_lines = ["任务：%s" % tname, "大小：%s" % size, "原因：%s" % reason_zh]
        en_lines = ["Task: %s" % tname, "Size: %s" % size, "Reason: %s" % reason_en]
        if path:
            zh_lines.append("路径：%s" % path)
            en_lines.append("Saved to: %s" % path)
        if multi:
            # 同上：来源放正文首行，标题保持纯事件名
            zh_lines.insert(0, "服务器：%s" % label)
            en_lines.insert(0, "Server: %s" % label)
        title, body = notify.render(
            "qBpanel 任务出错", "qBpanel task failed",
            zh_lines, en_lines, ui_lang())
        out.append((title, body, label))
        err[h] = low
        changed = True
    # 不再存在的任务清掉记录，避免状态文件无限增长
    for h in list(err.keys()):
        if h not in alive:
            err.pop(h, None)
            changed = True
    for h in list(err_seen.keys()):
        if h not in alive:
            err_seen.pop(h, None)
            changed = True
    return changed


def poll_errors():
    """扫一遍所有服务器，把刚进入错误状态的种子推出去。

    与完成监控同一套：设备级、不跟随顶部选中的服务器、读不到就跳过不误报。
    """
    cfg = notify_settings()
    if not (cfg["enabled"] and cfg.get("on_error")):
        return
    servers = [s for s in (STORE.servers() if STORE else []) if s.get("id")]
    if not servers:
        return
    snaps = []
    now = time.time()
    for srv in servers:
        sid = srv.get("id") or ""
        label = srv.get("name") or srv.get("url") or sid
        if notify_fail_skip(sid, now):
            continue
        try:
            items = torrents_snapshot(srv)
        except Exception as exc:
            log("notify snapshot failed [%s]: %r" % (label, exc))
            items = None
        if items is None:
            notify_fail_note(sid, True, now)
            log("notify skipped [%s]: 读取失败" % label)
            continue
        notify_fail_note(sid, False, now)
        if items:
            snaps.append((srv, items))
    if not snaps:
        return

    multi = len(servers) > 1
    events = []
    with NOTIFY_STATE_LOCK:
        state = load_notify_state()
        migrate_notify_state(state)
        changed = False
        for srv, items in snaps:
            try:
                if apply_errors(state, srv, items, multi, events):
                    changed = True
            except Exception as exc:
                log("notify error scan failed [%s]: %r"
                    % (srv.get("name") or srv.get("id"), exc))
        if changed:
            save_notify_state(state)

    for title, body, name in events:
        dispatch(title, body, event="error", server=name)


def poll_completions():
    """Notify on the transition to 100% on every configured server.

    The monitor is device wide: it is not tied to the server selected in the
    top bar, otherwise a panel that manages several downloaders would stay
    silent for all but one of them.
    """
    cfg = notify_settings()
    if not (cfg["enabled"] and cfg["on_complete"]):
        return
    servers = [s for s in (STORE.servers() if STORE else []) if s.get("id")]
    if not servers:
        return

    # network first, lock second: an unreachable server must never hold the
    # state lock (or the release check) hostage
    snaps = []
    now = time.time()
    for srv in servers:
        sid = srv.get("id") or ""
        label = srv.get("name") or srv.get("url") or sid
        if notify_fail_skip(sid, now):
            continue
        try:
            items = torrents_snapshot(srv)
        except Exception as exc:
            log("notify snapshot failed [%s]: %r" % (label, exc))
            items = None
        if items is None:
            notify_fail_note(sid, True, now)
            log("notify skipped [%s]: 读取失败" % label)
            continue
        notify_fail_note(sid, False, now)
        if items:
            snaps.append((srv, items))
    if not snaps:
        return

    multi = len(servers) > 1
    events = []
    with NOTIFY_STATE_LOCK:
        state = load_notify_state()
        migrate_notify_state(state)
        changed = False
        known = set(s.get("id") for s in servers)
        for sid in list((state.get("servers") or {}).keys()):
            if sid not in known:
                state["servers"].pop(sid, None)
                changed = True
        for srv, items in snaps:
            try:
                if apply_completions(state, srv, items, multi, events):
                    changed = True
            except Exception as exc:
                log("notify scan failed [%s]: %r" % (srv.get("name") or srv.get("id"), exc))
        if changed:
            save_notify_state(state)

    for title, body, name in events:
        dispatch(title, body, event="complete", server=name)


def notify_thread():
    time.sleep(25)
    while True:
        try:
            poll_completions()
        except Exception as exc:
            log("notify loop error: %r" % (exc,))
        try:
            poll_errors()
        except Exception as exc:
            log("notify error loop error: %r" % (exc,))
        time.sleep(30)


UPDATE_POLL_DELAY = 60
UPDATE_POLL_INTERVAL = 3600


def update_poll_thread():
    """服务端自己定期查一次新版本。

    之前的版本检查只发生在浏览器打开设置页的时候，没人开面板就一直不知道
    有新版本，站内通知也就发不出去。这里补一个后台定时任务：先等一分钟让
    面板先把请求服务起来，之后每小时查一次。check_update 内部已有 900 秒
    缓存和失败冷却，多调几次也不会把 GitHub 的额度打满。
    """
    time.sleep(UPDATE_POLL_DELAY)
    while True:
        try:
            info = check_update(force=False)
            if info.get("has_update"):
                log("update check: %s available (current %s)" % (info.get("latest"), VERSION))
        except Exception as exc:
            # 查版本失败（断网、限流、解析异常）只记日志，线程必须活着
            log("update poll loop error: %r" % (exc,))
        time.sleep(UPDATE_POLL_INTERVAL)


# --------------------------------------------------------------------------
# storage / cleanup
# --------------------------------------------------------------------------
UPDATE_KEEP = 2
PANEL_LOG = os.path.join(var_dir(), "qbpanel.log")
INSTALL_LOG = os.path.join(var_dir(), "update", "install.log")
# 回滚包：升级脚本装不上新版本时用来装回旧版本，永远不参与「保留 N 个」的计数。
ROLLBACK_FPK = "rollback.fpk"


def update_download_running():
    with UPDATE_LOCK:
        return UPDATE_STATE.get("phase") in ("downloading", "verifying", "installing")


def _update_cache_items():
    """Everything in UPDATE_DIR that a cleanup decision cares about.

    The rollback copy is included (the storage page lists it like any other
    package), but it carries ``rollback: True`` so the cleanup below never
    counts it against the "keep N" quota and never deletes it.
    """
    out = []
    try:
        names = os.listdir(UPDATE_DIR)
    except OSError:
        return out
    for name in names:
        low = name.lower()
        if not (low.endswith(".fpk") or low.endswith(".part") or low.endswith(".tmp")):
            continue
        path = os.path.join(UPDATE_DIR, name)
        try:
            stat = os.stat(path)
        except OSError:
            continue
        out.append({
            "name": name,
            "bytes": int(stat.st_size),
            "t": int(stat.st_mtime),
            "partial": low.endswith(".part") or low.endswith(".tmp"),
            "rollback": name == ROLLBACK_FPK,
            "path": path,
        })
    out.sort(key=lambda item: item["t"], reverse=True)
    return out


def updates_list():
    """Cached update packages, newest first, including the rollback copy."""
    return [{k: v for k, v in item.items() if k != "path"}
            for item in _update_cache_items()]


def purge_update_cache(keep=UPDATE_KEEP, protect_version=VERSION):
    """Drop stale update packages, temporary files and interrupted downloads.

    Keeps the newest keep complete packages plus the package matching the
    running version (rollback needs it). Partial and temporary files are always
    removed unless an update is currently downloading. rollback.fpk is never
    touched. Failures are logged, never raised: this runs on every start-up.
    """
    try:
        keep = max(0, min(20, int(keep)))
    except (TypeError, ValueError):
        keep = UPDATE_KEEP
    protect = str(protect_version or "").strip().lstrip("vV")
    root = os.path.realpath(UPDATE_DIR)
    items = _update_cache_items()
    full = [item for item in items
            if not item["partial"] and not item.get("rollback")]
    keep_names = set(item["name"] for item in full[:keep])
    removed = []
    kept = []
    freed = 0
    refused = False
    for item in items:
        name = item["name"]
        if item.get("rollback"):
            # 回滚包是升级失败时的底牌，既不占保留名额也永不删除。
            kept.append(name)
            continue
        if protect and protect in name:
            kept.append(name)
            continue
        if not item["partial"] and name in keep_names:
            kept.append(name)
            continue
        # A download in progress writes straight into UPDATE_DIR: never unlink
        # the file it holds open, and leave every .part/.tmp where it is.
        if item["partial"] and update_download_running():
            refused = True
            kept.append(name)
            continue
        if not os.path.realpath(item["path"]).startswith(root + os.sep):
            continue
        try:
            os.remove(item["path"])
            removed.append(name)
            freed += item["bytes"]
        except OSError as exc:
            log("update cache cleanup skip %s: %r" % (name, exc))
    if removed:
        log("update cache cleanup: removed %d files, freed %.1f MB"
            % (len(removed), freed / 1024.0 / 1024.0))
    return {"removed": removed, "kept": kept, "count": len(removed),
            "freed": freed, "keep": keep, "protect": protect,
            "refused": refused}


def purge_update_cache_at_start():
    # The update installer replaces this very process; cleaning in the old one
    # could delete the package being installed. Running here, in the new
    # process, is the first point guaranteed to be after "install done".
    try:
        purge_update_cache(UPDATE_KEEP, VERSION)
    except Exception as exc:
        log("update cache cleanup failed: %r" % (exc,))


def _dir_size(path):
    total = 0
    files = 0
    try:
        for root, _dirs, names in os.walk(path):
            for name in names:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                    files += 1
                except OSError:
                    pass
    except OSError:
        pass
    return total, files


def _file_size(path):
    try:
        if os.path.isfile(path):
            return os.path.getsize(path), 1
    except OSError:
        pass
    return 0, 0


def storage_report():
    """Disk usage of the panel folders. Unreadable entries count as 0.

    The rows are a *view*, not a partition: install.log lives inside the update
    folder and is listed separately as well, so adding every row double-counted
    it (38 KB of log made the total 38 KB too high). Rows flagged nested are
    shown but kept out of the sum.
    """
    rows = []
    for key, path, kind, nested in (
        ("updates", UPDATE_DIR, "dir", False),
        ("backups", backends.backup_dir(), "dir", False),
        ("panel_log", PANEL_LOG, "file", False),
        ("panel_log1", PANEL_LOG + ".1", "file", False),
        ("update_log", INSTALL_LOG, "file", True),
    ):
        size, files = _dir_size(path) if kind == "dir" else _file_size(path)
        rows.append({"key": key, "bytes": int(size), "files": int(files),
                     "path": path, "nested": nested})
    return {"items": rows,
            "total": sum(item["bytes"] for item in rows if not item["nested"]),
            "var_dir": var_dir()}


def clear_panel_logs():
    """Empty the panel log in place while the process holds its fd.

    log() opens qbpanel.log with "a" for every line, so unlinking it would only
    remove the directory entry - the running process keeps writing to the old
    inode and the space never comes back. Truncating with "wb" frees it safely.
    The detached update script appends to install.log the same way, so it is
    truncated too. The rotated .1 copy is not open by this process.
    """
    freed = 0
    removed = []
    for path in (PANEL_LOG, PANEL_LOG + ".1", INSTALL_LOG):
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        try:
            with open(path, "wb"):
                pass
            freed += size
            removed.append(os.path.basename(path))
        except OSError as exc:
            log("log cleanup skip %s: %r" % (path, exc))
    return {"removed": removed, "count": len(removed), "freed": freed}


# --------------------------------------------------------------------------
# one-click update
#
# fnOS refuses to upgrade an installed app through install-fpk, so the update
# is uninstall + install. That has to outlive this process, hence the detached
# shell script; the package is validated and the previous one kept as a
# rollback before anything is uninstalled.
# --------------------------------------------------------------------------
UPDATE_DIR = os.path.join(var_dir(), "update")
# phase: idle | checking | downloading | installing | failed
# code:  a stable identifier the browser translates (empty = use detail as-is)
UPDATE_STATE = {"phase": "idle", "detail": "", "code": "", "done": 0, "total": 0,
                "attempt": 0}
UPDATE_LOCK = threading.Lock()


def _set_update(phase, detail="", done=None, total=None, code=""):
    with UPDATE_LOCK:
        UPDATE_STATE.update({
            "phase": phase,
            "detail": detail,
            "code": code,
        })
        # Byte counters drive the progress bar. A new download seeds them to 0/0
        # and the download loop fills them in; later phases (installing, failed)
        # leave them at whatever the download ended on, so the bar keeps showing
        # 100% while the install runs instead of snapping back to empty.
        if done is not None:
            UPDATE_STATE["done"] = int(done)
        if total is not None:
            UPDATE_STATE["total"] = int(total)


def _fail_update(exc):
    """Publish a failure both as readable text and as a translatable code."""
    _set_update("failed", describe_error(exc), code=error_code(exc))


#: appcenter-cli 把终端转圈动画直接写进重定向的日志：`\r\ stopping.\r| stopping.`
#: 这类片段。按行切分后一条动画会变成几十行阶梯状的「stopping...」，把真正有用
#: 的 `[Info]` 行挤出窗口，卡片上只剩噪音。这里只保留能读的行。
_SPINNER_WORDS = frozenset((
    "stopping", "installing", "starting", "uninstalling", "verifying files",
    "verifying", "downloading", "extracting", "compressing", "removing",
    "cleaning", "unpacking", "upgrading",
))


def clean_install_log(text):
    """滤掉 appcenter-cli 的转圈帧，只留真正能读的日志行。"""
    out = []
    for row in (text or "").splitlines():
        s = row.strip()
        if not s:
            continue
        if set(s) <= set("-\\|/. \t"):          # 纯符号帧（`.` / `..` / `\ ...`）
            continue
        word = s.lstrip("-\\|/").strip().rstrip(".").strip().lower()
        if word in _SPINNER_WORDS:
            continue
        out.append(s)
    return out


def update_status():
    """Everything the progress card needs, in one poll.

    `attempt` lets the browser tell "the failure I already showed" from "the
    failure of the run I just started"; `rollback` tells it whether the
    installer actually has a package to fall back to.
    """
    st = dict(UPDATE_STATE)
    st["current"] = VERSION
    st["rollback"] = os.path.isfile(os.path.join(UPDATE_DIR, ROLLBACK_FPK))
    log_path = os.path.join(UPDATE_DIR, "install.log")
    st["log"] = ""
    if os.path.isfile(log_path):
        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                lines = clean_install_log(f.read())
            st["log"] = "\n".join(lines[-12:])
        except Exception:
            pass
    return st


def pick_fpk_asset(info):
    assets = info.get("assets") or []
    fpks = [a for a in assets if str(a.get("name") or "").lower().endswith(".fpk")]
    for a in fpks:
        if "-all" in a["name"]:
            return a
    return fpks[0] if fpks else None


def download_file(url, dest, limit=128 * 1024 * 1024, on_progress=None):
    """Fetch `dest` through `dest.part`, so a broken transfer leaves no fake package.

    Writing straight to the final name made an interrupted download look like a
    complete one: the cleanup only recognises ".part"/".tmp" as half-downloaded,
    so the truncated .fpk survived every purge and even took one of the two kept
    slots. The rename only happens once every byte arrived.
    """
    part = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "qBpanel/" + VERSION})
    ctx = ssl.create_default_context()
    total = 0
    opener = _update_opener()
    resp_ctx = opener.open(req, timeout=180) if opener is not None \
        else urllib.request.urlopen(req, timeout=180, context=ctx)
    with resp_ctx as resp, open(part, "wb") as f:
        # GitHub serves a Content-Length for release assets, so the browser can
        # show a real percentage instead of an endless spinner. It can be absent
        # (chunked replies), in which case total stays 0 and the UI falls back to
        # an indeterminate bar.
        try:
            expect = int(resp.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            expect = 0
        if on_progress:
            on_progress(0, expect)
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise UpdateError("pkgTooBig", "安装包超过 %d MB，已中止"
                                  % (limit // 1024 // 1024))
            f.write(chunk)
            if on_progress:
                on_progress(total, expect)
    try:
        os.replace(part, dest)
    except OSError as exc:
        raise UpdateError("pkgUnreadable", "无法保存安装包：%s" % exc)
    return total


def validate_fpk(path):
    """Refuse to uninstall anything unless the package is a real, matching build."""
    import tarfile
    try:
        with tarfile.open(path, "r:gz") as tf:
            names = tf.getnames()
            if "manifest" not in names or "app.tgz" not in names:
                raise UpdateError("pkgStructure",
                                  "安装包结构不完整（缺少 manifest 或 app.tgz）")
            raw = tf.extractfile("manifest").read().decode("utf-8", "replace")
    except UpdateError:
        raise
    except Exception as exc:
        raise UpdateError("pkgUnreadable", "安装包无法解压：%s" % exc)
    appname = ""
    for line in raw.splitlines():
        if line.strip().startswith("appname"):
            appname = line.split("=", 1)[1].strip()
            break
    if appname != APP_NAME:
        raise UpdateError("pkgAppName", "安装包应用名不匹配：%s（应为 %s）"
                          % (appname or "?", APP_NAME), arg=appname or "?")
    if not os.path.isfile("/usr/bin/appcenter-cli") and not shutil.which("appcenter-cli"):
        raise UpdateError("noCli", "找不到 appcenter-cli，无法自动安装")


def find_previous_fpk():
    """The package matching the running version, used as a rollback.

    UPDATE_DIR comes first: the one-click updater downloads every package into
    it, so after one upgrade the package that is *currently running* is sitting
    right there. Searching only the shared folders left the rollback empty on
    any device that had ever upgraded through this panel - the installer's
    "install the previous version again" branch then never ran at all.
    """
    want = "fn-qbpanel-%s" % VERSION
    folders = [UPDATE_DIR, "/vol1/1000/development/qbpanel", "/vol1/@appshare/fn-qbpanel"]
    best = ""
    best_t = -1
    for folder in folders:
        try:
            for fn in os.listdir(folder):
                if not (fn.startswith(want) and fn.endswith(".fpk")):
                    continue
                path = os.path.join(folder, fn)
                try:
                    t = os.path.getmtime(path)
                except OSError:
                    continue
                if t > best_t:
                    best, best_t = path, t
        except OSError:
            continue
    return best


UPDATE_SCRIPT = """#!/bin/sh
# One-click update helper. Detached from the panel process on purpose: the
# uninstall step stops the service, so a child of it would be killed too.
set -u
LOG="%(log)s"
exec >>"$LOG" 2>&1
echo "=== $(date '+%%F %%T') update to %(version)s ==="
sleep 2
APP=fn-qbpanel
ENVF=/tmp/qbp-update-env
printf 'wizard_backend_port=%%s\\n' '%(port)s' > "$ENVF"
appcenter-cli uninstall "$APP"
sleep 3
appcenter-cli install-fpk -e "$ENVF" "%(pkg)s"
# install-fpk 返回时应用中心往往还没把应用登记完，立刻 start 会报
# "Something wrong with appcenter: code 10500 / Failed to launch app"，
# 而几秒后系统又会自己把它拉起来 —— 用户只在版面里看到一条像失败的报错。
# 因此改成：先看状态，真没起来才 start；start 的输出先收起来，
# 只有最终确实没起来时才把它打出来（并进入回滚分支）。
started=0
n=0
last=""
while [ "$n" -lt 6 ]; do
  if appcenter-cli status "$APP" | grep -qE 'running|starting'; then
    started=1
    break
  fi
  last=$(appcenter-cli start "$APP" 2>&1 || true)
  sleep 3
  if appcenter-cli status "$APP" | grep -qE 'running|starting'; then
    started=1
    break
  fi
  n=$((n + 1))
  echo "=== start attempt $n did not report running, retrying ==="
done
if [ "$started" = "1" ]; then
  echo "=== update finished ==="
  exit 0
fi
echo "=== new package did not start ==="
[ -n "$last" ] && echo "$last"
if [ -n "%(prev)s" ] && [ -f "%(prev)s" ]; then
  echo "=== rolling back ==="
  appcenter-cli uninstall "$APP"
  sleep 3
  appcenter-cli install-fpk -e "$ENVF" "%(prev)s"
  appcenter-cli start "$APP"
fi
"""


def build_update_script(version, port, pkg, prev, log_path):
    return UPDATE_SCRIPT % {
        "log": log_path,
        "version": version,
        "port": port,
        "pkg": pkg,
        "prev": prev,
    }


def _refuse(code, detail, **extra):
    out = {"ok": False, "code": code, "error": detail}
    out.update(extra)
    return out


def start_update():
    """Download, validate and hand off to the detached installer.

    Every attempt starts by publishing "checking". UPDATE_STATE never returns to
    "idle" on its own, so without this reset a retry after a failure would be
    read as the *previous* failure on the very first poll - the modal closed
    instantly, quoting last time's reason, while the new download kept running
    in the background.
    """
    if UPDATE_STATE.get("phase") in ("checking", "downloading", "verifying",
                                    "installing"):
        return _refuse("busy", "更新已在进行中")
    _set_update("checking", "", done=0, total=0)
    attempt = UPDATE_STATE.get("attempt", 0) + 1
    with UPDATE_LOCK:
        UPDATE_STATE["attempt"] = attempt

    info = check_update(force=True)
    if not info.get("ok"):
        _set_update("failed", info.get("error") or "无法获取版本信息", code="checkFailed")
        return _refuse("checkFailed", info.get("error") or "无法获取版本信息")
    if not info.get("has_update"):
        _set_update("failed", "当前已是最新版本", code="upToDate")
        return _refuse("upToDate", "当前已是最新版本", latest=info.get("latest"))
    asset = pick_fpk_asset(info)
    if not asset:
        _set_update("failed", "该版本没有附带 .fpk 安装包", code="noAsset")
        return _refuse("noAsset", "该版本没有附带 .fpk 安装包")
    try:
        os.makedirs(UPDATE_DIR, exist_ok=True)
    except OSError as exc:
        err = UpdateError("noDir", "无法创建下载目录：%s" % exc)
        _fail_update(err)
        return _refuse("noDir", describe_error(err))
    name = os.path.basename(asset["name"]) or "qBpanel-update.fpk"
    dest = os.path.join(UPDATE_DIR, name)
    # Start every attempt with an empty install.log: the file is appended to by
    # the detached script, and leaving the previous run in place would make the
    # card show last time's rollback lines while this download is still going.
    try:
        with open(os.path.join(UPDATE_DIR, "install.log"), "wb"):
            pass
    except OSError:
        pass
    _set_update("downloading", "", done=0, total=0)

    def _on_dl(done, total):
        _set_update("downloading", "", done=done, total=total)

    try:
        download_file(asset["url"], dest, on_progress=_on_dl)
        # 校验单独一阶段：解包读 manifest 需要时间，界面在这段时间没有
        # 总量可测。不置这个阶段，下载 100% 之后会静止几秒看起来像卡住。
        _set_update("verifying", "")
        validate_fpk(dest)
    except Exception as exc:
        _fail_update(exc)
        log("update download failed: %r" % (exc,))
        return _refuse(error_code(exc), describe_error(exc))

    prev = ""
    try:
        src = find_previous_fpk()
        if src:
            prev = os.path.join(UPDATE_DIR, ROLLBACK_FPK)
            shutil.copyfile(src, prev)
    except Exception as exc:
        log("rollback copy skipped: %r" % (exc,))
        prev = ""
    if not prev:
        # No usable package to fall back to. Say so instead of promising a
        # rollback the installer will silently skip.
        log("rollback package not found for %s" % VERSION)

    script = os.path.join(UPDATE_DIR, "install.sh")
    try:
        with open(script, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_update_script(
                info["latest"], pick_port(), dest, prev,
                os.path.join(UPDATE_DIR, "install.log"),
            ))
        os.chmod(script, 0o755)
        # start_new_session detaches from this process group: the installer
        # stops the very service that spawned it, so it must survive the kill.
        subprocess.Popen(
            ["/bin/sh", script],
            cwd=UPDATE_DIR,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as exc:
        err = UpdateError("noScript", "无法启动安装脚本：%s" % describe_error(exc))
        _fail_update(err)
        return _refuse("noScript", describe_error(err))
    _set_update("installing", "")
    log("one-click update started -> %s" % info["latest"])
    return {"ok": True, "version": info["latest"], "attempt": attempt,
            "rollback": bool(prev)}



# --------------------------------------------------------------------------
# request handler
# --------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "qbpanel/" + VERSION
    protocol_version = "HTTP/1.0"

    # -- plumbing ---------------------------------------------------------
    def log_message(self, fmt, *args):
        if os.environ.get("QBPANEL_DEBUG"):
            log("%s - %s" % (self.address_string(), fmt % args))

    def read_body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0:
            return b""
        if n > 512 * 1024 * 1024:
            return b""
        buf = b""
        remaining = n
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 1 << 20))
            if not chunk:
                break
            buf += chunk
            remaining -= len(chunk)
        return buf

    def json_body(self):
        raw = self.read_body()
        if not raw:
            return {}
        try:
            d = json.loads(raw.decode("utf-8"))
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def send_payload(self, status, body=b"", ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD" and body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json(self, obj, status=200):
        self.send_payload(status, json.dumps(obj, ensure_ascii=False))

    def fail(self, status, message, **extra):
        payload = {"ok": False, "error": message}
        payload.update(extra)
        self.send_json(payload, status)

    # -- routing ----------------------------------------------------------
    def do_GET(self):
        self.route("GET")

    def do_HEAD(self):
        self.route("HEAD")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")

    def do_OPTIONS(self):
        self.send_payload(
            204,
            b"",
            extra={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type,X-QBP-Server",
            },
        )

    def route(self, method):
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        query = parsed.query

        try:
            if path.startswith("/api/"):
                self.handle_api(method, path, query)
            else:
                if method not in ("GET", "HEAD"):
                    self.fail(405, "method not allowed")
                    return
                self.serve_static(path)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # pragma: no cover - defensive
            log("handler error on %s %s: %r" % (method, path, exc))
            try:
                self.fail(500, "internal error: %r" % (exc,))
            except Exception:
                pass

    # -- API --------------------------------------------------------------
    def handle_api(self, method, path, query):
        qs = urllib.parse.parse_qs(query)

        if path == "/api/health":
            self.send_json(
                {
                    "ok": True,
                    "app": APP_NAME,
                    "version": VERSION,
                    "python": sys.version.split()[0],
                    "var_dir": var_dir(),
                    "uptime": int(time.time() - START_TIME),
                }
            )
            return

        if path == "/api/config":
            if method == "GET":
                self.send_json(
                    {
                        "ok": True,
                        "settings": STORE.data.get("settings") or {},
                        "servers": [public_server(s) for s in STORE.servers()],
                        "current": (STORE.current() or {}).get("id", ""),
                        "app_version": VERSION,
                    }
                )
            elif method in ("POST", "PUT"):
                body = self.json_body()
                settings = body.get("settings")
                if isinstance(settings, dict):
                    STORE.update_settings(settings)
                    # 更新代理改了立刻生效，不必重启：填完地址马上去点「检查更新」
                    # 就该走新代理，否则用户会以为没保存成功。
                    # raw / applied 必须在这里就定好初值：下面 token 分支要拿它们
                    # 判断「代理协议不被支持」，只存 token 的那次请求不会进代理分支，
                    # 引用未赋值的局部变量会直接抛 UnboundLocalError（整条保存失败）。
                    raw = ""
                    applied = ""
                    if "update_proxy" in settings:
                        raw = str(settings.get("update_proxy") or "").strip()
                        applied = set_update_proxy(raw)
                        STORE.update_settings({"update_proxy": applied})
                        if raw and not applied and proxy_unsupported(raw):
                            # 填了不支持的协议：必须说出来，否则用户以为生效了。
                            self.send_json({
                                "ok": False,
                                "error": "proxyUnsupported",
                                "settings": STORE.data.get("settings") or {},
                            })
                            return
                    if "update_token" in settings:
                        # token 保存后立即生效，用户不必重启面板
                        try:
                            token = set_update_token(settings.get("update_token") or "")
                        except TokenFormatError:
                            # 存进去只会让每次检查都 401，问题要等到「额度读不到」
                            # 才暴露；在保存这一步就说清楚。
                            self.send_json({
                                "ok": False,
                                "error": "tokenInvalid",
                                "settings": STORE.data.get("settings") or {},
                            })
                            return
                        STORE.update_settings({"update_token": token})
                self.send_json({"ok": True, "settings": STORE.data.get("settings") or {}})
            else:
                self.fail(405, "method not allowed")
            return

        if path == "/api/servers":
            if method == "GET":
                self.send_json({"ok": True, "servers": [public_server(s) for s in STORE.servers()]})
            elif method == "POST":
                self.upsert_server()
            else:
                self.fail(405, "method not allowed")
            return

        m = re.match(r"^/api/servers/([^/]+)$", path)
        if m:
            sid = m.group(1)
            if method == "POST" or method == "PUT":
                self.upsert_server(sid)
            elif method == "DELETE":
                STORE.delete_server(sid)
                drop_notify_server_state(sid)
                self.send_json({"ok": True})
            else:
                self.fail(405, "method not allowed")
            return

        m = re.match(r"^/api/servers/([^/]+)/test$", path)
        if m and method == "POST":
            sid = m.group(1)
            body = self.json_body()
            saved = STORE.server(sid)
            if saved:
                srv = dict(saved)
                srv.update({k: v for k, v in body.items()
                            if k in ("url", "username", "kind", "verify_ssl")})
                if body.get("password"):
                    srv["password"] = body["password"]
                res = client_for(srv).test()
            else:
                # The add dialog lets you test before saving, so build a
                # throwaway client from the submitted form. Using the cache here
                # would key it under a bogus id and could echo stale credentials.
                srv = dict(body or {})
                srv.pop("id", None)
                if not (srv.get("url") or "").strip():
                    self.fail(400, "url is required")
                    return
                res = make_client(srv).test()
            self.send_json({"ok": bool(res.get("ok")), "result": res})
            return

        if path == "/api/current" and method == "POST":
            body = self.json_body()
            sid = body.get("id") or ""
            if sid and not STORE.server(sid):
                self.fail(404, "server not found")
                return
            with STORE._lock:
                STORE.data["current"] = sid
                STORE.save()
            self.send_json({"ok": True, "current": sid})
            return

        if path == "/api/upload":
            self.handle_upload(qs)
            return

        # ---------------- backups ----------------
        if path == "/api/backup/status":
            payload = {"ok": True}
            payload.update(backup_status())
            self.send_json(payload)
            return

        if path == "/api/backup/export":
            data = backends.make_backup(STORE, "manual")
            body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
            name = backends.backup_filename(data.get("created_at"))
            # application/octet-stream, not json: Android WebView (the fnOS
            # phone app) consults the MIME type when deciding whether a
            # response is downloadable; json may render or be dropped even
            # with the attachment disposition, octet-stream always lands in
            # the download path.
            self.send_payload(200, body, "application/octet-stream", {
                "Content-Disposition": 'attachment; filename="%s"' % name,
            })
            return

        if path == "/api/backup/to-folder" and method == "POST":
            try:
                data = backends.make_backup(STORE, "manual")
                written = backends.write_backup(data)
                self.send_json({"ok": True, "path": written})
            except Exception as exc:
                self.fail(500, "export failed: %r" % (exc,))
            return

        if path == "/api/backup/run" and method == "POST":
            res = run_auto_backup(force=True)
            payload = {"ok": bool(res.get("ok"))}
            payload.update(res)
            self.send_json(payload, 200 if res.get("ok") else 500)
            return

        if path == "/api/backup/import" and method == "POST":
            raw = self.read_body()
            if not raw:
                self.fail(400, "empty backup")
                return
            try:
                data = backends.parse_backup(raw)
            except ValueError as exc:
                self.fail(400, "invalid backup: %s" % exc)
                return
            try:
                res = backends.apply_backup(STORE, data)
            except Exception as exc:
                self.fail(500, "import failed: %r" % (exc,))
                return
            reset_clients()
            self.send_json({"ok": True, "restored": res})
            return

        m = re.match(r"^/api/backup/(restore|delete)$", path)
        if m and method == "POST":
            body = self.json_body()
            safe = os.path.basename(body.get("name") or "")
            target = os.path.join(backends.backup_dir(), safe)
            if not safe.startswith(backends.BACKUP_PREFIX) or not os.path.isfile(target):
                self.fail(404, "backup not found")
                return
            if m.group(1) == "delete":
                try:
                    os.remove(target)
                    self.send_json({"ok": True})
                except OSError as exc:
                    self.fail(500, "delete failed: %r" % (exc,))
                return
            try:
                with open(target, "rb") as f:
                    data = backends.parse_backup(f.read())
                res = backends.apply_backup(STORE, data)
            except ValueError as exc:
                self.fail(400, "invalid backup: %s" % exc)
                return
            except Exception as exc:
                self.fail(500, "restore failed: %r" % (exc,))
                return
            reset_clients()
            self.send_json({"ok": True, "restored": res})
            return

        if path == "/api/update/check":
            flag = (qs.get("force") or ["0"])[0].lower()
            self.send_json(check_update(flag not in ("", "0", "false", "no")))
            return

        if path == "/api/update/install" and method == "POST":
            res = start_update()
            self.send_json(res, 200 if res.get("ok") else 400)
            return

        if path == "/api/update/status":
            payload = {"ok": True}
            payload.update(update_status())
            self.send_json(payload)
            return

        # ---------------- storage / cleanup ----------------
        if path == "/api/maintenance/storage":
            if method not in ("GET", "HEAD"):
                self.fail(405, "method not allowed")
                return
            payload = {"ok": True}
            payload.update(storage_report())
            payload["updates"] = updates_list()
            payload["updates_keep"] = UPDATE_KEEP
            payload["current_version"] = VERSION
            self.send_json(payload)
            return

        if path == "/api/maintenance/cleanup" and method == "POST":
            body = self.json_body()
            target = str(body.get("target") or "").strip().lower()
            if target not in ("updates", "logs", "all"):
                self.fail(400, "请指定要清理的内容（updates / logs / all）")
                return
            # A download writes straight into UPDATE_DIR; deleting its files
            # underneath it would corrupt the install in progress.
            if target in ("updates", "all") and update_download_running():
                self.fail(409, "正在下载更新包，请等下载完成后再清理")
                return
            results = {}
            if target in ("updates", "all"):
                try:
                    keep = int(body.get("keep") if body.get("keep") is not None else UPDATE_KEEP)
                except (TypeError, ValueError):
                    keep = UPDATE_KEEP
                results["updates"] = purge_update_cache(keep, VERSION)
            if target in ("logs", "all"):
                results["logs"] = clear_panel_logs()
            freed = 0
            removed = 0
            warnings = []
            for value in results.values():
                if not isinstance(value, dict):
                    continue
                try:
                    freed += int(value.get("freed") or 0)
                except (TypeError, ValueError):
                    pass
                removed += len(value.get("removed") or [])
                if value.get("refused"):
                    warnings.append("下载进行中，部分临时文件未删除")
            log("maintenance cleanup: target=%s, removed %d files, freed %.1f MB"
                % (target, removed, freed / 1024.0 / 1024.0))
            payload = {"ok": True, "target": target, "results": results,
                       "removed": removed, "freed": freed}
            if warnings:
                payload["warnings"] = warnings
            self.send_json(payload)
            return

        # ---------------- notifications ----------------
        if path == "/api/notify" and method == "GET":
            cfg = notify_settings()
            # lang 只影响显示名，缺省中文；面板切语言时重新拉一次即可
            lang = (qs.get("lang") or ["zh"])[0].strip().lower() or "zh"
            self.send_json({
                "ok": True,
                "settings": {
                    "enabled": cfg["enabled"],
                    "on_complete": cfg["on_complete"],
                    "on_error": cfg["on_error"],
                    "on_update": cfg["on_update"],
                },
                "channels": [notify.channel_public(c) for c in cfg["channels"]],
                "types": list(notify.CHANNEL_TYPES.keys()),
                # 字段表交给后端定义，面板据此动态渲染，新增渠道时前端不用跟着改
                "typeMeta": notify.type_meta(lang),
            })
            return

        if path == "/api/notify/settings" and method == "POST":
            body = self.json_body()
            cfg = notify_settings()
            for key in ("enabled", "on_complete", "on_error", "on_update"):
                if key in body:
                    cfg[key] = bool(body[key])
            save_notify_settings(cfg)
            self.send_json({"ok": True, "settings": {
                "enabled": cfg["enabled"],
                "on_complete": cfg["on_complete"],
                "on_error": cfg["on_error"],
                "on_update": cfg["on_update"],
            }})
            return

        if path == "/api/notify/channel" and method == "POST":
            body = self.json_body()
            ctype = (body.get("type") or "").strip()
            if ctype not in notify.CHANNEL_TYPES:
                self.fail(400, "unknown channel type")
                return
            cfg = notify_settings()
            cid = (body.get("id") or "").strip() or uuid.uuid4().hex[:12]
            old = None
            for c in cfg["channels"]:
                if c.get("id") == cid:
                    old = c
                    break
            ch = {
                "id": cid,
                "name": (body.get("name") or "").strip() or notify.CHANNEL_TYPES[ctype]["label_zh"],
                "type": ctype,
                "enabled": bool(body.get("enabled", True)),
                "config": notify.merge_config(ctype, body.get("config") or {}, (old or {}).get("config") or {}),
            }
            if old is None:
                cfg["channels"].append(ch)
            else:
                cfg["channels"] = [ch if c.get("id") == cid else c for c in cfg["channels"]]
            # first channel switches the feature on - adding one and getting
            # silence would be a confusing default
            if not cfg["enabled"] and len(cfg["channels"]) == 1:
                cfg["enabled"] = True
            save_notify_settings(cfg)
            self.send_json({
                "ok": True,
                "channel": notify.channel_public(ch),
                "settings": {
                    "enabled": cfg["enabled"],
                    "on_complete": cfg["on_complete"],
                    "on_update": cfg["on_update"],
                },
            })
            return

        m = re.match(r"^/api/notify/channel/([^/]+)$", path)
        if m and method == "DELETE":
            cid = m.group(1)
            cfg = notify_settings()
            cfg["channels"] = [c for c in cfg["channels"] if c.get("id") != cid]
            save_notify_settings(cfg)
            self.send_json({"ok": True})
            return

        if path == "/api/notify/test" and method == "POST":
            body = self.json_body()
            cid = (body.get("id") or "").strip()
            cfg = notify_settings()
            ch = None
            for c in cfg["channels"]:
                if c.get("id") == cid:
                    ch = c
                    break
            if not ch:
                self.fail(404, "channel not found")
                return
            lang_now = ui_lang()
            type_meta = notify.CHANNEL_TYPES.get(str(ch.get("type") or "")) or {}
            type_label = (type_meta.get("label_en") if notify.normalize_lang(lang_now) == "en"
                          else type_meta.get("label_zh")) or str(ch.get("type") or "")
            title, body = notify.test_message(
                "qBpanel", str(ch.get("name") or ""), lang_now,
                type_label=str(type_label))
            res = notify.send(ch, title, body)
            record_delivery(ch, title, body, "test", res)
            self.send_json({"ok": bool(res.get("ok")), "result": res})
            return

        if path == "/api/notify/log" and method == "GET":
            try:
                limit = int((qs.get("limit") or ["50"])[0])
            except (TypeError, ValueError):
                limit = 50
            limit = max(1, min(limit, NOTIFY_LOG_MAX))
            recs = load_notify_log()
            self.send_json({
                "ok": True,
                "records": recs[:limit],
                "total": len(recs),
                "max": NOTIFY_LOG_MAX,
            })
            return

        if path == "/api/notify/log" and method == "DELETE":
            clear_notify_log()
            self.send_json({"ok": True})
            return

        if path.startswith("/api/qb/"):
            self.handle_proxy(method, path[len("/api/qb/"):], query)
            return

        if path == "/api/proxy":
            target = (qs.get("p") or [""])[0]
            self.handle_proxy(method, target, "")
            return

        self.fail(404, "unknown api endpoint: %s" % path)

    def upsert_server(self, sid=None):
        body = self.json_body()
        if sid:
            body["id"] = sid
        existing = STORE.server(body.get("id")) if body.get("id") else None
        pw = body.get("password")
        if existing and (pw is None or pw == "" or pw == "__KEEP__"):
            body["password"] = existing.get("password") or ""
        if not (body.get("url") or "").strip():
            self.fail(400, "url is required")
            return
        # one entry per downloader - the same address added twice just creates
        # confusing duplicates in the switcher
        key = normalize_url(body.get("url"))
        for other in STORE.servers():
            if other.get("id") == body.get("id"):
                continue
            if normalize_url(other.get("url")) == key:
                self.fail(409, "duplicate server")
                return
        srv = STORE.upsert_server(body)
        self.send_json({"ok": True, "server": public_server(srv)})

    # -- torrent file upload (raw body) -----------------------------------
    def handle_upload(self, qs):
        raw = self.read_body()
        if not raw:
            self.fail(400, "empty file")
            return
        srv = STORE.current()
        if not srv:
            self.fail(400, "no server configured")
            return
        filename = (qs.get("filename") or ["upload.torrent"])[0]
        savepath = (qs.get("savepath") or [""])[0]
        category = (qs.get("category") or [""])[0]
        tags = (qs.get("tags") or [""])[0]
        paused = (qs.get("paused") or ["false"])[0]
        cli = client_for(srv)

        if isinstance(cli, TRClient):
            res = cli.rpc(
                "torrent-add",
                {
                    "metainfo": base64.b64encode(raw).decode("ascii"),
                    "download-dir": savepath or None,
                    "paused": paused.lower() == "true",
                },
            )
            ok = res.status == 200
            self.send_json({"ok": ok, "status": res.status, "body": res.text[:400]}, 200 if ok else 502)
            return

        boundary = "----qbpanel%s" % os.urandom(8).hex()
        parts = []
        fields = {"savepath": savepath, "category": category, "tags": tags, "paused": paused}
        for name, value in fields.items():
            if value == "" and name != "paused":
                continue
            parts.append(
                ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (boundary, name, value)).encode("utf-8")
            )
        parts.append(
            (
                '--%s\r\nContent-Disposition: form-data; name="torrents"; filename="%s"\r\n'
                "Content-Type: application/x-bittorrent\r\n\r\n" % (boundary, filename)
            ).encode("utf-8")
            + raw
            + b"\r\n"
        )
        parts.append(("--%s--\r\n" % boundary).encode("utf-8"))
        payload = b"".join(parts)

        res = cli.api(
            "POST",
            "/api/v2/torrents/add",
            payload,
            {"Content-Type": "multipart/form-data; boundary=%s" % boundary},
        )
        ok = res.status == 200
        self.send_json({"ok": ok, "status": res.status, "body": res.text[:400]}, 200 if ok else 502)

    # -- proxy ------------------------------------------------------------
    def handle_proxy(self, method, rest, query):
        srv = STORE.current()
        sid_header = self.headers.get("X-QBP-Server")
        if sid_header:
            srv = STORE.server(sid_header) or srv
        if not srv:
            self.fail(400, "no server configured")
            return
        cli = client_for(srv)

        if isinstance(cli, TRClient):
            self.proxy_transmission(method, cli, rest, query)
            return

        base = "/" + rest
        suffix = ("?" + query) if query else ""
        body = self.read_body()
        headers = {}
        ct = self.headers.get("Content-Type")
        if ct:
            headers["Content-Type"] = ct
        res = cli.api(method, base + suffix, body if body else None, headers)
        if res.status == 404:
            for alt in QB_ALIASES.get(base, ()):
                res = cli.api(method, alt + suffix, body if body else None, headers)
                if res.status != 404:
                    break
        self.relay(res)

    def relay(self, res):
        if res.status == 0:
            self.fail(502, res.error or "upstream unreachable")
            return
        ctype = res.headers.get("Content-Type") if res.headers else None
        self.send_payload(res.status, res.body, ctype or "application/json; charset=utf-8")

    # -- transmission translation -----------------------------------------
    def proxy_transmission(self, method, cli, rest, query):
        qs = urllib.parse.parse_qs(query)
        body_raw = self.read_body()
        form = urllib.parse.parse_qs(body_raw.decode("utf-8", "replace")) if body_raw else {}

        def arg(name, default=""):
            if name in qs:
                return qs[name][0]
            if name in form:
                return form[name][0]
            return default

        hashes = [h for h in (arg("hashes") or "all").split("|") if h and h != "all"]
        ids = [int(h) for h in hashes if h.isdigit()] if hashes else []

        def target_args():
            if ids:
                return {"ids": ids}
            return {}

        if rest == "api/v2/app/version":
            data, _ = cli.json_rpc("session-get")
            ver = (data or {}).get("arguments", {}).get("version", "")
            self.send_payload(200, json.dumps("Transmission %s" % ver), "application/json")
            return

        if rest == "api/v2/app/webapiVersion":
            self.send_payload(200, json.dumps("2.8.3"), "application/json")
            return

        if rest == "api/v2/torrents/info":
            items = cli.torrents_info()
            if items is None:
                self.fail(502, "transmission unreachable")
                return
            flt = arg("filter", "all")
            if flt == "downloading":
                items = [t for t in items if t["state"] in ("downloading", "stalledDL", "checkingDL")]
            elif flt == "seeding":
                items = [t for t in items if t["state"] in ("seeding", "stalledUP", "checkingUP")]
            elif flt == "paused":
                items = [t for t in items if t["state"] == "stopped"]
            elif flt == "completed":
                items = [t for t in items if t["progress"] >= 1]
            h = arg("hashes")
            if h and h != "all":
                want = set(h.split("|"))
                items = [t for t in items if t["hash"] in want]
            self.send_payload(200, json.dumps(items, ensure_ascii=False), "application/json")
            return

        if rest == "api/v2/transfer/info":
            data, _ = cli.json_rpc("session-stats")
            st = (data or {}).get("arguments", {})
            self.send_payload(
                200,
                json.dumps(
                    {
                        "connection_status": "connected",
                        "dl_info_speed": st.get("downloadSpeed", 0),
                        "up_info_speed": st.get("uploadSpeed", 0),
                        "dl_info_data": st.get("cumulative-stats", {}).get("downloadedBytes", 0),
                        "up_info_data": st.get("cumulative-stats", {}).get("uploadedBytes", 0),
                        "dl_rate_limit": 0,
                        "up_rate_limit": 0,
                        "dht_nodes": st.get("activeTorrentCount", 0),
                    }
                ),
            )
            return

        if rest == "api/v2/sync/maindata":
            items = cli.torrents_info() or []
            data, _ = cli.json_rpc("session-stats")
            st = (data or {}).get("arguments", {})
            torrents = {}
            for t in items:
                hash_ = t["hash"]
                torrents[hash_] = {
                    "name": t["name"],
                    "size": t["size"],
                    "progress": t["progress"],
                    "dlspeed": t["dlspeed"],
                    "upspeed": t["upspeed"],
                    "state": t["state"],
                    "eta": t["eta"],
                    "ratio": t["ratio"],
                    "category": t["category"],
                    "tags": t["tags"],
                    "num_seeds": t["num_seeds"],
                    "num_leechs": t["num_leechs"],
                    "downloaded": t["downloaded"],
                    "uploaded": t["uploaded"],
                    "save_path": t["save_path"],
                    "added_on": t["added_on"],
                    "completion_on": t["completion_on"],
                    "priority": t["priority"],
                    "seq_dl": t["seq_dl"],
                    "error": t["error"],
                }
            self.send_payload(
                200,
                json.dumps(
                    {
                        "rid": int(time.time()),
                        "torrents": torrents,
                        "removed": [],
                        "server_state": {
                            "dl_info_speed": st.get("downloadSpeed", 0),
                            "up_info_speed": st.get("uploadSpeed", 0),
                            "dl_info_data": st.get("cumulative-stats", {}).get("downloadedBytes", 0),
                            "up_info_data": st.get("cumulative-stats", {}).get("uploadedBytes", 0),
                            "alltime_dl": st.get("cumulative-stats", {}).get("downloadedBytes", 0),
                            "alltime_ul": st.get("cumulative-stats", {}).get("uploadedBytes", 0),
                            "connection_status": "connected",
                            "free_space_on_disk": 0,
                        },
                        "categories": {},
                        "tags": [],
                    },
                    ensure_ascii=False,
                ),
                "application/json",
            )
            return

        if rest in ("api/v2/torrents/pause", "api/v2/torrents/stop"):
            res = cli.rpc("torrent-stop", target_args())
            self.send_payload(200 if res.status == 200 else 502, b"")
            return

        if rest in ("api/v2/torrents/resume", "api/v2/torrents/start"):
            res = cli.rpc("torrent-start", target_args())
            self.send_payload(200 if res.status == 200 else 502, b"")
            return

        if rest == "api/v2/torrents/recheck":
            res = cli.rpc("torrent-verify", target_args())
            self.send_payload(200 if res.status == 200 else 502, b"")
            return

        if rest == "api/v2/torrents/delete":
            delete_files = arg("deleteFiles", "false").lower() == "true"
            res = cli.rpc("torrent-remove", dict(target_args(), **{"delete-local-data": delete_files}))
            self.send_payload(200 if res.status == 200 else 502, b"")
            return

        if rest == "api/v2/torrents/add":
            payload = {"paused": arg("paused", "false").lower() == "true"}
            urls = arg("urls")
            if urls:
                payload["filename"] = urls
            res = cli.rpc("torrent-add", payload)
            body = b"Ok." if res.status == 200 else b"Fail."
            self.send_payload(res.status if res.status else 502, body, "text/plain; charset=utf-8")
            return

        if rest == "api/v2/torrents/files":
            data, _ = cli.json_rpc("torrent-get", dict(target_args(), **{"fields": ["files", "id", "name"]}))
            files = []
            for t in (data or {}).get("arguments", {}).get("torrents", []):
                for f in t.get("files", []):
                    files.append(
                        {
                            "name": f.get("name"),
                            "size": f.get("length"),
                            "progress": f.get("bytesCompleted", 0) / max(f.get("length", 1), 1),
                            "priority": 0,
                            "is_seed": False,
                            "piece_range": [],
                        }
                    )
            self.send_payload(200, json.dumps(files, ensure_ascii=False), "application/json")
            return

        if rest == "api/v2/torrents/trackers":
            data, _ = cli.json_rpc("torrent-get", dict(target_args(), **{"fields": ["trackers", "trackerStats", "id"]}))
            out = []
            for t in (data or {}).get("arguments", {}).get("torrents", []):
                for tr in t.get("trackerStats", t.get("trackers", [])):
                    out.append(
                        {
                            "url": tr.get("announce") or tr.get("host") or "",
                            "status": 2,
                            "tier": tr.get("tier", 0),
                            "num_peers": tr.get("lastAnnouncePeerCount", 0),
                            "msg": tr.get("lastAnnounceResult") or "",
                        }
                    )
            self.send_payload(200, json.dumps(out, ensure_ascii=False), "application/json")
            return

        if rest == "api/v2/torrents/properties":
            data, _ = cli.json_rpc(
                "torrent-get",
                dict(
                    target_args(),
                    **{
                        "fields": [
                            "hashString", "name", "totalSize", "sizeWhenDone", "percentDone",
                            "downloadDir", "addedDate", "doneDate", "rateDownload", "rateUpload",
                            "uploadedEver", "downloadedEver", "eta", "uploadRatio", "status",
                            "peersConnected", "peersSendingToUs", "peersGettingFromUs", "comment",
                            "creator", "dateCreated", "pieceCount", "pieceSize", "isPrivate",
                            "secondsDownloading", "secondsSeeding", "error", "errorString",
                        ]
                    },
                ),
            )
            ts = (data or {}).get("arguments", {}).get("torrents", [])
            if not ts:
                self.fail(404, "not found")
                return
            t = ts[0]
            self.send_payload(
                200,
                json.dumps(
                    {
                        "hash": t.get("hashString"),
                        "name": t.get("name"),
                        "total_size": t.get("totalSize"),
                        "total_wasted": 0,
                        "save_path": t.get("downloadDir"),
                        "creation_date": t.get("dateCreated") or 0,
                        "comment": t.get("comment") or "",
                        "created_by": t.get("creator") or "",
                        "piece_size": t.get("pieceSize"),
                        "pieces_have": int((t.get("percentDone") or 0) * (t.get("pieceCount") or 0)),
                        "pieces_num": t.get("pieceCount"),
                        "dl_speed": t.get("rateDownload"),
                        "up_speed": t.get("rateUpload"),
                        "dl_speed_avg": 0,
                        "up_speed_avg": 0,
                        "eta": t.get("eta") if t.get("eta") not in (-1, -2) else 8640000,
                        "seeds": t.get("peersSendingToUs"),
                        "peers": t.get("peersGettingFromUs"),
                        "connections": t.get("peersConnected"),
                        "time_elapsed": (t.get("secondsDownloading") or 0) + (t.get("secondsSeeding") or 0),
                        "seeding_time": t.get("secondsSeeding") or 0,
                        "share_ratio": t.get("uploadRatio") if t.get("uploadRatio") not in (-1, -2) else 0,
                        "added_on": t.get("addedDate"),
                        "completion_on": t.get("doneDate"),
                        "is_private": bool(t.get("isPrivate")),
                        "state": "downloading" if not t.get("doneDate") else "seeding",
                    },
                    ensure_ascii=False,
                ),
                "application/json",
            )
            return

        if rest == "api/v2/log/main":
            data, _ = cli.json_rpc("session-get")
            self.send_payload(200, json.dumps([], ensure_ascii=False), "application/json")
            return

        if rest == "api/v2/torrents/categories":
            self.send_payload(200, json.dumps({}, ensure_ascii=False), "application/json")
            return

        if rest == "api/v2/torrents/tags":
            self.send_payload(200, json.dumps([], ensure_ascii=False), "application/json")
            return

        if rest == "api/v2/torrents/peers":
            self.send_payload(200, json.dumps({"peers": {}, "rid": 0}, ensure_ascii=False), "application/json")
            return

        if rest == "api/v2/app/preferences":
            self.send_payload(200, json.dumps({}, ensure_ascii=False), "application/json")
            return

        self.fail(501, "not implemented for transmission: %s" % rest)

    # -- static -----------------------------------------------------------
    def serve_static(self, path):
        root = os.path.abspath(web_dir())
        rel = path.lstrip("/") or "index.html"
        target = os.path.abspath(os.path.join(root, rel))
        if not (target == root or target.startswith(root + os.sep)):
            self.fail(403, "forbidden")
            return
        if os.path.isdir(target):
            target = os.path.join(target, "index.html")
        if not os.path.isfile(target):
            # SPA fallback
            index = os.path.join(root, "index.html")
            if os.path.isfile(index):
                self.send_file(index)
            else:
                self.fail(404, "not found: %s" % rel)
            return
        self.send_file(target)

    def send_file(self, target):
        try:
            with open(target, "rb") as f:
                data = f.read()
        except OSError as exc:
            self.fail(404, "cannot read file: %r" % (exc,))
            return
        ctype = guess_type(target)
        cache = "no-cache"
        if "/lib/" in target.replace("\\", "/"):
            cache = "public, max-age=86400"
        self.send_payload(200, data, ctype, {"Cache-Control": cache})


START_TIME = time.time()


def pick_port():
    for key in ("wizard_backend_port", "BACKEND_PORT", "QBPANEL_PORT", "PORT"):
        v = os.environ.get(key)
        if v and v.strip().isdigit():
            return int(v.strip())
    return 8898


def pick_host():
    v = os.environ.get("QBPANEL_LISTEN") or os.environ.get("wizard_listen_addr")
    if v:
        return v.strip()
    return "0.0.0.0"


def main():
    global STORE
    STORE = Store()
    # 备份目录从共享区搬到应用数据目录（26.12.18）。启动时搬一次旧的归档，
    # 并把现有归档权限收紧到 600 —— 后者每次都做，历史文件才会被修到。
    try:
        moved = backends.migrate_backups()
        if moved:
            log("已迁移 %d 个备份到 %s" % (moved, backends.backup_dir()))
    except Exception as _exc:                                    # noqa: BLE001
        log("backup migration skipped: %r" % (_exc,))
    try:
        backends.tighten_backup_modes()
    except Exception as _exc:                                    # noqa: BLE001
        log("backup mode tighten skipped: %r" % (_exc,))
    port = pick_port()
    host = pick_host()
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    httpd.allow_reuse_address = True
    threading.Thread(target=backup_thread, daemon=True).start()
    threading.Thread(target=notify_thread, daemon=True).start()
    # 更新专用代理：启动时读一次配置装到模块上，后台轮询与手动检查都会用它。
    try:
        set_update_proxy((STORE.data.get("settings") or {}).get("update_proxy") or "")
    except Exception as _exc:                                    # noqa: BLE001
        log("update proxy init failed: %r" % (_exc,))
    try:
        # 匿名额度按出口 IP 计（60/小时），共享出口常常抢不到；
        # 带上 token 是 5000/小时。
        try:
            set_update_token(
                (STORE.data.get("settings") or {}).get("update_token") or "")
        except TokenFormatError:
            # 存量配置里可能是坏值（历史版本存进去的），不能让它把启动拖垮：
            # 当成匿名跑，界面上那行会说明 token 无效。
            log("stored update token is not a GitHub token; running anonymously")
    except Exception as _exc:                                    # noqa: BLE001
        log("update token init failed: %r" % (_exc,))
    threading.Thread(target=update_poll_thread, daemon=True).start()
    # The installer replaces this process, so the new process is the first
    # point guaranteed to be after an upgrade has finished. Cleaning here
    # also sweeps up leftovers from earlier failed downloads on every start.
    threading.Thread(target=purge_update_cache_at_start, daemon=True).start()
    log("qbpanel %s listening on %s:%d (web=%s var=%s share=%s)" % (
        VERSION, host, port, web_dir(), var_dir(), backends.share_dir() or "-"))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
