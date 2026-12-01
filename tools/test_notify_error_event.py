# -*- coding: utf-8 -*-
"""qBpanel「任务出错」事件的专项测试：去重、恢复后重新布防、不误报暂停。"""
import os
import sys

REPO = r'D:\Workspace\DSH\qbpanel-maintenance\src\qbpanel'
sys.path.insert(0, os.path.join(REPO, 'qbpanel', 'app', 'server'))
import qbpanel as Q

FAILS = []


def check(name, cond, detail=''):
    if cond:
        print('  ok   ' + name)
    else:
        print('  FAIL ' + name + '  ' + str(detail)[:220])
        FAILS.append(name)


SRV = {'id': 's1', 'name': 'dsm', 'url': 'http://x'}


def fresh_state():
    return {}


def run(state, items):
    out = []
    changed = Q.apply_errors(state, SRV, items, False, out)
    return out, changed


print('1) 首次见到 error 状态：推一次')
st = fresh_state()
items = [{'hash': 'H1', 'name': 'a.mkv', 'state': 'error', 'size': 1024, 'progress': 0.3}]
out, changed = run(st, items)
check('推了 1 条', len(out) == 1, out)
check('有变更标记', changed is True)
title, body, name = out[0]
check('标题只有事件名', title == 'qBpanel 任务出错', title)
check('标题不含任务名', 'a.mkv' not in title, title)
check('正文任务名带「任务：」', '任务：a.mkv' in body, body)
check('正文含原因', '原因' in body or 'Reason' in body, body)
check('带来源服务器', name == 'dsm', name)

print('2) 状态不变：不重复推')
out2, _ = run(st, items)
check('第二轮不推', len(out2) == 0, out2)
out3, _ = run(st, items)
check('第三轮也不推', len(out3) == 0, out3)

print('3) 状态恢复正常：撤防')
ok_items = [{'hash': 'H1', 'name': 'a.mkv', 'state': 'downloading', 'size': 1024}]
out4, changed4 = run(st, ok_items)
check('恢复时不推', len(out4) == 0, out4)
check('去重记录被清掉', 'H1' not in st['servers']['s1']['err'])

print('4) 修好后又坏了：能再推一次')
out5, _ = run(st, items)
check('再次出错又推了', len(out5) == 1, out5)

print('5) 暂停与暂时没源都不算故障')
st = fresh_state()
soft = [
    {'hash': 'H2', 'name': 'paused.mkv', 'state': 'pausedDL', 'size': 1},
    {'hash': 'H3', 'name': 'stalled.mkv', 'state': 'stalledDL', 'size': 1},
    {'hash': 'H4', 'name': 'checking.mkv', 'state': 'checkingUP', 'size': 1},
]
out, _ = run(st, soft)
check('三条都不推', len(out) == 0, out)

print('6) missingFiles 也认，且原因与 error 不同')
st = fresh_state()
mf = [{'hash': 'H5', 'name': 'gone.mkv', 'state': 'missingFiles', 'size': 1}]
out, _ = run(st, mf)
check('推了 1 条', len(out) == 1, out)
check('原因写明文件缺失', '文件缺失' in out[0][1] or 'missing' in out[0][1].lower(), out[0][1])

print('7) 多服务器时来源写进正文，标题保持纯事件名')
st = fresh_state()
out = []
Q.apply_errors(st, SRV, [{'hash': 'H6', 'name': 'multi.mkv', 'state': 'error', 'size': 1}],
               True, out)
check('标题不带 [dsm] 前缀', not out[0][0].startswith('[dsm]'), out[0][0])
check('标题仍是纯事件名', out[0][0] == 'qBpanel 任务出错', out[0][0])
check('正文首行是服务器', out[0][1].split('\n')[0] == '服务器：dsm', out[0][1])

print('8) 任务消失后清掉记录，状态文件不会无限涨')
st = fresh_state()
run(st, [{'hash': 'H7', 'name': 'tmp.mkv', 'state': 'error', 'size': 1}])
check('记录已写入', 'H7' in st['servers']['s1']['err'])
out, changed = run(st, [])
check('任务没了不推', len(out) == 0, out)
check('记录被清掉', 'H7' not in st['servers']['s1']['err'])
check('变更被标记', changed is True)

print('9) 状态文件结构：每次都有 err / errSeen')
bucket = Q.notify_server_bucket({}, 'zz')
check('有 err', isinstance(bucket.get('err'), dict))
check('有 errSeen', isinstance(bucket.get('errSeen'), dict))
check('仍有 done', isinstance(bucket.get('done'), dict))
check('仍有 seen', isinstance(bucket.get('seen'), dict))

print('10) 默认开关里 on_error 是开的')
cfg = Q.default_notify_settings()
check('on_error 默认开', cfg.get('on_error') is True, cfg)

print('11) 下载完成：标题只写事件名，任务名进正文')
st = fresh_state()
out = []
# 首次见到只建基线，第二轮才算完成
Q.apply_completions(st, SRV, [{'hash': 'H8', 'name': 'movie.mkv', 'size': 100,
                               'progress': 0.5}], False, out)
Q.apply_completions(st, SRV, [{'hash': 'H8', 'name': 'movie.mkv', 'size': 100,
                               'progress': 1.0}], False, out)
check('推了 1 条', len(out) == 1, out)
check('标题只有事件名', out[0][0] == 'qBpanel 下载完成', out[0][0])
check('标题不含任务名', 'movie.mkv' not in out[0][0], out[0][0])
check('正文任务名带「任务：」', '任务：movie.mkv' in out[0][1], out[0][1])

st = fresh_state()
out = []
Q.apply_completions(st, SRV, [{'hash': 'H9', 'name': 'multi.mkv', 'size': 100,
                               'progress': 0.5}], True, out)
Q.apply_completions(st, SRV, [{'hash': 'H9', 'name': 'multi.mkv', 'size': 100,
                               'progress': 1.0}], True, out)
check('多服务器标题无 [dsm]', not out[0][0].startswith('[dsm]'), out[0][0])
check('多服务器标题仍是纯事件名', out[0][0] == 'qBpanel 下载完成', out[0][0])
check('多服务器正文首行是服务器',
      out[0][1].split('\n')[0] == '服务器：dsm', out[0][1])

print('')
if FAILS:
    print('FAILED: ' + ', '.join(FAILS))
    sys.exit(1)
print('ALL PASS')
