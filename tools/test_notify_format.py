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
# _compose 现在按渠道取上限：未指定渠道时走兜底（最紧的一档）
check('合成后受预算约束',
      len(notify._compose('T', '汉' * 3000).encode('utf-8'))
      <= notify.DEFAULT_TEXT_BYTES + 30)
check('合成时按渠道上限',
      len(notify._compose('T', '汉' * 3000, 'dingtalk').encode('utf-8'))
      <= notify.CHANNEL_LIMITS['dingtalk'][0] + 30)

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
    # 按该渠道自己的真实上限判断：CHANNEL_LIMITS 是实现的唯一来源，
    # 断言跟着它走，上限调整时不会再次过期。
    # webhook 不在表里（它原样交出、不裁剪），这类渠道跳过裁剪断言。
    entry = notify.CHANNEL_LIMITS.get(ctype)
    if entry is None:
        check('%s 不裁剪' % ctype, blob.count('汉') > 100, blob.count('汉'))
    else:
        cap = entry[0]
        limit_han = (cap // 3) + 40 if cap else 999999
        check('%s 正文被裁剪' % ctype, blob.count('汉') < limit_han, blob.count('汉'))

sent.clear()
notify._post_json = lambda url, payload, headers=None, timeout=None: (
    sent.append(payload), (200, '{"code":0}'))[1]
res = notify.send({'type': 'feishu', 'config': {'url': 'https://x/y'}}, 'T', huge)
check('feishu 发送成功', res.get('ok') is True, res)
_fs_cap = notify.CHANNEL_LIMITS['feishu'][0]
check('feishu 正文被裁剪', str(sent[0]).count('汉') < (_fs_cap // 3) + 40,
      str(sent[0]).count('汉'))

print('8) 版本更新通知的固定四行')
notes = """## 26.12.1

**修好了某件事**

- 第一条说明
- 第二条说明
"""
t, b = notify.update_message('qBpanel', '26.11.25', '26.12.1', notes, 'zh')
# 标题只写「有新版本」：软件名在通知组/频道上已有，版本号在正文第一行就有。
# 标题带软件名（通知列表里靠它分辨来源）；重复的是说明首行那串，已单独去掉。
check('标题是「qBpanel 有新版本」', t == 'qBpanel 有新版本', t)
lines = b.split('\n')
check('当前版本行', lines[0] == '当前版本：26.11.25', lines[0])
check('最新版本行', lines[1] == '最新版本：26.12.1', lines[1])
check('时间行', lines[2].startswith('时间：'), lines[2])
check('更新说明行', lines[3].startswith('更新说明：'), lines[3])
check('说明里的版本号标题被丢掉', '26.12.1' not in b.split('\n')[3], b)
check('markdown 标记被清掉', '#' not in b and '**' not in b and '- ' not in b, b)
check('说明内容保留', '第一条说明' in b and '第二条说明' in b, b)

t_en, b_en = notify.update_message('qBpanel', '26.11.25', '26.12.1', notes, 'en')
check('英文标题', t_en == 'qBpanel has a new version', t_en)
check('英文四行', b_en.split('\n')[0].startswith('Current version: ')
      and b_en.split('\n')[1].startswith('Latest version: ')
      and b_en.split('\n')[2].startswith('Time: ')
      and b_en.split('\n')[3].startswith('Release notes: '), b_en)
check('英文正文无中文标签', '当前版本' not in b_en and '最新版本' not in b_en, b_en)

t, b = notify.update_message('qBpanel', '1.0', '2.0', '', 'zh')
check('没有更新说明时写（无）', '更新说明：（无）' in b, b)
long_notes = '\n'.join('- 第 %d 条' % i for i in range(1, 40))
t, b = notify.update_message('qBpanel', '1.0', '2.0', long_notes, 'zh')
check('超长说明被截断', b.count('条') <= notify.NOTES_MAX_LINES + 1, b.count('条'))
check('截断后有省略号', '…' in b, b[-40:])
check('整体不超预算', len(b.encode('utf-8')) <= notify.MAX_TEXT_BYTES)

print('9) 测试通知：标题「通知测试」，正文写渠道名')
t, b = notify.test_message('qBpanel', '手机', 'zh', type_label='Bark')
check('中文标题叫通知测试', t == 'qBpanel 通知测试', t)
check('不再叫测试通知', '测试通知' not in t, t)
check('正文第一行是渠道', b.split('\n')[0] == '渠道：手机', b)
check('正文含内容说明', '内容：' in b, b)
check('正文含时间', b.split('\n')[-1].startswith('时间：'), b)

t, b = notify.test_message('qBpanel', '手机', 'en', type_label='Bark')
check('英文标题', t == 'qBpanel notification test', t)
check('英文界面中文渠道名换成类型名', b.split('\n')[0] == 'Channel: Bark', b)
check('英文正文无中文', '渠道' not in b and '手机' not in b, b)

t, b = notify.test_message('qBpanel', 'my-phone', 'en', type_label='Bark')
check('英文名照用', 'my-phone' in b, b)

t, b = notify.test_message('qBpanel', '', 'zh', type_label='钉钉机器人')
check('没有渠道名时用类型名', '渠道：钉钉机器人' in b, b)

print('')
if FAILS:
    print('FAILED: ' + ', '.join(FAILS))
    sys.exit(1)
print('ALL PASS')
