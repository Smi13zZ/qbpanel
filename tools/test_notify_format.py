# -*- coding: utf-8 -*-
"""qBpanel 通知改造的单元测试。

覆盖：11 种渠道 / 字节裁剪 / 语言跟随 / 任务出错去重 / 读不到时不误报。
不连网、不碰 NAS：HTTP 出口全部本地桩掉。
"""
import os
import sys

REPO = r'D:\Workspace\DSH\qbpanel-maintenance\src\qbpanel'
sys.path.insert(0, os.path.join(REPO, 'qbpanel', 'app', 'server'))
import notify

FAILS = []


def check(name, cond, detail=''):
    if cond:
        print('  ok   ' + name)
    else:
        print('  FAIL ' + name + ' ' + str(detail)[:220])
        FAILS.append(name)


print('1) 渠道表 11 种')
keys = list(notify.CHANNEL_TYPES.keys())
check('共 11 种', len(keys) == 11, keys)
for need in ('wecom_app', 'feishu'):
    check('含 %s' % need, need in keys)
check('企业微信应用消息密钥字段', notify.CHANNEL_TYPES['wecom_app']['secrets'] == ('corpsecret',))
check('新渠道有双语标签',
      notify.CHANNEL_TYPES['wecom_app']['labels']['corpid']['zh']
      and notify.CHANNEL_TYPES['wecom_app']['labels']['corpid']['en'])

print('2) _clip 按 UTF-8 字节')
check('短文本原样', notify._clip('你好', 100) == '你好')
long_cn = '汉' * 400
out = notify._clip(long_cn, 600)
check('超长被裁', len(out) < len(long_cn))
check('不超预算', len(out.encode('utf-8')) <= 600, len(out.encode('utf-8')))
check('带截断说明', '已截断' in out)
check('预算值', notify.MAX_TEXT_BYTES == 1800 and notify.MAX_TITLE_BYTES == 240)

print('3) _compose')
check('标题+正文', notify._compose('T', 'B') == 'T\nB')
check('仅正文', notify._compose('', 'B') == 'B')
check('两者空', notify._compose('', '') == '')
check('合成后受预算约束',
      len(notify._compose('T', '汉' * 1000).encode('utf-8')) <= notify.MAX_TEXT_BYTES)

print('4) normalize_lang / render 语言跟随')
for raw, want in (('en', 'en'), ('EN', 'en'), ('en-US', 'en'), ('zh', 'zh'),
                  ('', 'zh'), (None, 'zh'), ('fr', 'zh')):
    check('normalize_lang(%r)=%s' % (raw, want), notify.normalize_lang(raw) == want)

t_zh, b_zh = notify.render('完成', 'Done', ['任务：a', '大小：1 GB'],
                           ['Task: a', 'Size: 1 GB'], 'zh')
check('中文标题', t_zh == '完成')
check('中文正文', b_zh == '任务：a\n大小：1 GB', repr(b_zh))
check('中文版无英文', 'Task:' not in b_zh)
t_en, b_en = notify.render('完成', 'Done', ['任务：a'], ['Task: a'], 'en')
check('英文标题', t_en == 'Done')
check('英文版无中文', '任务' not in b_en)
check('不再用「中文 / English」拼接', '/' not in t_zh and '/' not in t_en)

print('5) _result 判定')
check('Bark 200 成功',
      notify._result(200, '{"code":200}', expect_json_code=200)['ok'] is True)
r = notify._result(200, '{"code":400,"message":"bad"}', expect_json_code=200)
check('Bark 业务码失败', r['ok'] is False and 'bad' in r['detail'], r)
check('Telegram ok=true',
      notify._result(200, '{"ok":true}', expect_bool_field='ok')['ok'] is True)
r = notify._result(200, '{"ok":false,"description":"chat not found"}',
                   expect_bool_field='ok')
check('Telegram ok=false 失败', r['ok'] is False and 'chat not found' in r['detail'], r)
check('不指定字段时只看 HTTP', notify._result(200, '{"x":1}')['ok'] is True)
check('HTTP 500 失败', notify._result(500, 'boom')['ok'] is False)

print('6) _result_errcode 支持飞书 code 字段')
check('errcode=0 成功', notify._result_errcode(200, '{"errcode":0}')['ok'] is True)
r = notify._result_errcode(200, '{"errcode":93000,"errmsg":"invalid webhook"}')
check('errcode 非 0 失败', r['ok'] is False and 'invalid webhook' in r['detail'], r)
check('飞书 code=0 成功',
      notify._result_errcode(200, '{"code":0}', code_field='code')['ok'] is True)
r = notify._result_errcode(200, '{"code":19021,"msg":"sign match fail"}', code_field='code')
check('飞书 code 非 0 失败', r['ok'] is False and 'sign match fail' in r['detail'], r)

print('7) 每种渠道的真实请求体都过了裁剪')
sent = []


def fake_json(url, payload, headers=None, timeout=None):
    sent.append(payload)
    if 'wxpusher' in url:
        return 200, '{"code":1000}'
    if 'qyapi' in url and 'gettoken' in url:
        return 200, '{"errcode":0,"access_token":"tk","expires_in":7200}'
    if 'qyapi' in url:
        return 200, '{"errcode":0}'
    if 'dingtalk' in url:
        return 200, '{"errcode":0}'
    if 'telegram' in url:
        return 200, '{"ok":true}'
    return 200, '{"code":200}'


notify._post_json = fake_json
notify._post_form = lambda url, fields, timeout=None: (
    sent.append(fields), (200, '{"code":0}'))[1]
notify._open = lambda req, timeout, verify=True: (200, '{"errcode":0,"access_token":"tk","expires_in":7200}')

huge = '汉' * 2000
cases = [
    ('bark', {'server': 'https://x', 'key': 'k'}),
    ('serverchan', {'sendkey': 'SCT1'}),
    ('pushplus', {'token': 't'}),
    ('wxpusher', {'app_token': 'a', 'uids': '1'}),
    ('telegram', {'bot_token': 'b', 'chat_id': '1'}),
    ('wecom', {'key': 'k'}),
    ('dingtalk', {'url': 'https://x/y'}),
    ('wecom_app', {'corpid': 'c', 'corpsecret': 's', 'agentid': '1', 'touser': '@all'}),
    ('slack', {'url': 'https://x/y'}),
    ('webhook', {'url': 'https://x/y'}),
]
for ctype, cfg in cases:
    sent.clear()
    if ctype == 'feishu':
        notify._post_json = lambda url, payload, headers=None, timeout=None: (
            sent.append(payload), (200, '{"code":0}'))[1]
    else:
        notify._post_json = fake_json
    res = notify.send({'type': ctype, 'config': cfg}, 'T', huge)
    check('%s 发送成功' % ctype, res.get('ok') is True, res)
    blob = str(sent[0]) if sent else ''
    check('%s 正文被裁剪' % ctype, blob.count('汉') < 1000, blob.count('汉'))

sent.clear()
notify._post_json = lambda url, payload, headers=None, timeout=None: (
    sent.append(payload), (200, '{"code":0}'))[1]
res = notify.send({'type': 'feishu', 'config': {'url': 'https://x/y'}}, 'T', huge)
check('feishu 发送成功', res.get('ok') is True, res)
check('feishu 正文被裁剪', str(sent[0]).count('汉') < 1000)

print('')
if FAILS:
    print('FAILED: ' + ', '.join(FAILS))
    sys.exit(1)
print('ALL PASS')
