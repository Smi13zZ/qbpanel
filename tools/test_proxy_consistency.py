# -*- coding: utf-8 -*-
"""四款应用的更新代理：收敛规则必须完全一致。

四个产品各写一份实现（模块边界不同），行为必须一样 —— 否则用户在 A 里填
host:port 能用、在 B 里不能用，会以为是自己填错了。
"""
import importlib
import os
import sys

ROOT = r'D:\Workspace\DSH'
FAILS = []


def check(name, cond, detail=''):
    if cond:
        print('  ok   ' + name)
    else:
        print('  FAIL ' + name + '  ' + str(detail)[:200])
        FAILS.append(name)


TARGETS = [
    ('eMule', os.path.join(ROOT, 'fn-emule', 'src', 'emule', 'app', 'server'),
     'netutil', 'set_update_proxy', 'get_update_proxy'),
    ('qBpanel', os.path.join(ROOT, 'qbpanel-maintenance', 'src', 'qbpanel',
                             'qbpanel', 'app', 'server'),
     'qbpanel', 'set_update_proxy', 'get_update_proxy'),
    ('PVEpanel', os.path.join(ROOT, 'pve-panel', 'src', 'fn-pvepanel', 'app',
                              'server'),
     'update', 'set_proxy', 'get_proxy'),
    ('Fail2ban', os.path.join(ROOT, 'fn-fail2ban-upgrade', 'src', 'pkg',
                              'fn-fail2ban', 'app', 'bin'),
     'update', 'set_proxy', 'get_proxy'),
]

CASES = [
    ('', '', '空值 = 直连'),
    ('   ', '', '仅空格 = 直连'),
    ('http://192.168.1.2:7890', 'http://192.168.1.2:7890', 'http 原样'),
    ('https://proxy.local:8443', 'https://proxy.local:8443', 'https 原样'),
    ('192.168.1.2:7890', 'http://192.168.1.2:7890', '缺协议自动补 http://'),
    ('127.0.0.1:8080', 'http://127.0.0.1:8080', '本机地址'),
    ('http://u:p@host:3128', 'http://u:p@host:3128', '带认证'),
    ('socks5://127.0.0.1:1080', '', 'socks 不支持 -> 直连'),
    ('ftp://x', '', '非 http 协议 -> 直连'),
]

for label, path, modname, setter_name, getter_name in TARGETS:
    sys.path.insert(0, path)
    for k in list(sys.modules):
        if k in ('notify', 'notifier', 'netutil', 'qbpanel', 'update'):
            del sys.modules[k]
    try:
        m = importlib.import_module(modname)
    except Exception as e:
        print('=' * 70)
        print('%s  ** 导入失败: %s' % (label, e))
        FAILS.append('%s import' % label)
        sys.path.pop(0)
        continue

    print('=' * 70)
    print(label)

    norm = getattr(m, 'normalize_proxy', None)
    unsup = getattr(m, 'proxy_unsupported', None)
    setter = getattr(m, setter_name, None)
    getter = getattr(m, getter_name, None)

    if not all((norm, unsup, setter, getter)):
        print('  ** 缺少函数: normalize=%s unsupported=%s set=%s get=%s'
              % (bool(norm), bool(unsup), bool(setter), bool(getter)))
        FAILS.append('%s functions' % label)
        sys.path.pop(0)
        continue

    for raw, want, why in CASES:
        got = norm(raw)
        check('%-28s -> %r' % (why, want), got == want, got)

    # 不支持协议能被识别
    check('socks5 被识别为不支持', unsup('socks5://x:1') is True)
    check('http 不算不支持', unsup('http://x:1') is False)
    check('空值不算不支持', unsup('') is False)

    # set / get 成对
    setter('')
    check('清空后为空', getter() == '', getter())
    applied = setter('10.0.0.5:9999')
    check('保存返回收敛值', applied == 'http://10.0.0.5:9999', applied)
    check('get 与 set 一致', getter() == applied, getter())
    bad = setter('socks5://x:1')
    check('不支持协议收敛为空', bad == '', bad)
    check('get 也跟着空', getter() == '', getter())
    setter('')
    sys.path.pop(0)
    print()

print('=' * 70)
if FAILS:
    print('FAILED (%d): %s' % (len(FAILS), ', '.join(FAILS)))
    sys.exit(1)
print('四款应用的代理收敛规则一致，ALL PASS')
