# -*- coding: utf-8 -*-
"""验证 qbpanel 备份目录从共享区搬到应用数据目录（26.12.18）。

背景：备份里含 servers[].password，而 /vol1 以 trimacl 挂载 —— Administrators
组成员可以绕过 DAC 权限位读到共享区里的任何文件。所以归档改落 @appdata，
并且目录 700 / 文件 600。

覆盖：
  A. backup_dir() 落在 var_dir/backups，不再返回 @appshare
  B. 迁移：旧共享目录有归档 -> 搬进新目录、权限 600
  C. 迁移幂等：新目录已有备份时不搬（防止复活已删的）
  D. tighten_backup_modes 每次都能修历史遗留的 644
  E. config/resource 不再声明 data-share

POSIX 权限位只在 Linux/macOS 上有意义，Windows 上跳过权限断言。
用法：python tools/test_backup_migration.py
"""

import json
import os
import shutil
import stat
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
SERVER = os.path.join(REPO_ROOT, "qbpanel", "app", "server")
WORK = os.path.join(REPO_ROOT, "tmp", "_backup_migrate_test")

POSIX = os.name == "posix"
FAILS = []


def check(ok, label, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (("  " + detail) if detail and not ok else ""))
    if not ok:
        FAILS.append(label)


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def reset():
    if os.path.isdir(WORK):
        shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK, exist_ok=True)


def run():
    reset()
    var = os.path.join(WORK, "var")
    legacy = os.path.join(WORK, "legacy_share")
    os.makedirs(var, exist_ok=True)
    os.makedirs(legacy, exist_ok=True)

    # 用环境变量把两个位置都指到测试目录，避免碰到真机路径
    os.environ["TRIM_PKGVAR"] = var
    os.environ["QBPANEL_LEGACY_SHARE_DIR"] = legacy

    if SERVER not in sys.path:
        sys.path.insert(0, SERVER)
    import backends as B

    print("[A] backup_dir() 落在 var/backups")
    d = B.backup_dir()
    check(os.path.normpath(d) == os.path.normpath(os.path.join(var, "backups")),
          "路径是 var/backups", d)
    check("@appshare" not in d, "不含 @appshare", d)
    if POSIX:
        check(mode_of(d) == 0o700, "目录 700", oct(mode_of(d)))
    else:
        check(True, "权限断言在 Windows 上跳过")

    print("[B] 迁移旧共享目录里的归档")
    old_dir = os.path.join(legacy, "backups")
    os.makedirs(old_dir, exist_ok=True)
    old_file = os.path.join(old_dir, B.BACKUP_PREFIX + "20261101-000000" + B.BACKUP_EXT)
    with open(old_file, "w", encoding="utf-8") as fh:
        json.dump({"app": "fn-qbpanel", "payload": {"servers": []}}, fh)
    if POSIX:
        os.chmod(old_file, 0o600)

    moved = B.migrate_backups()
    check(moved == 1, "搬了 1 个", repr(moved))
    new_file = os.path.join(d, os.path.basename(old_file))
    check(os.path.isfile(new_file), "文件到了新目录", new_file)
    check(not os.path.isfile(old_file), "旧文件已移走")
    if POSIX:
        check(mode_of(new_file) == 0o600, "迁移后 600", oct(mode_of(new_file)))
    else:
        check(True, "权限断言在 Windows 上跳过")

    print("[C] 迁移幂等：新目录已有备份就不再搬")
    another = os.path.join(old_dir, B.BACKUP_PREFIX + "20261102-000000" + B.BACKUP_EXT)
    with open(another, "w", encoding="utf-8") as fh:
        json.dump({"app": "fn-qbpanel"}, fh)
    moved2 = B.migrate_backups()
    check(moved2 == 0, "不再搬", repr(moved2))
    check(os.path.isfile(another), "旧文件留在原地（不复活）")

    print("[D] tighten_backup_modes 修历史遗留")
    if POSIX:
        stale = os.path.join(d, B.BACKUP_PREFIX + "20261103-000000" + B.BACKUP_EXT)
        with open(stale, "w", encoding="utf-8") as fh:
            json.dump({}, fh)
        os.chmod(stale, 0o644)
        B.tighten_backup_modes()
        check(mode_of(stale) == 0o600, "644 被收紧到 600", oct(mode_of(stale)))
        # 非备份文件不该被动
        other = os.path.join(d, "not-a-backup.txt")
        with open(other, "w", encoding="utf-8") as fh:
            fh.write("x")
        os.chmod(other, 0o644)
        B.tighten_backup_modes()
        check(mode_of(other) == 0o644, "非备份文件不受影响", oct(mode_of(other)))
    else:
        check(True, "权限断言在 Windows 上跳过")

    print("[E] config/resource 不再声明 data-share")
    res_path = os.path.join(REPO_ROOT, "qbpanel", "config", "resource")
    with open(res_path, encoding="utf-8") as fh:
        res = json.load(fh)
    shares = (res.get("data-share") or {}).get("shares")
    check(shares == [], "shares 为空", repr(shares))

    if os.path.isdir(WORK):
        shutil.rmtree(WORK, ignore_errors=True)

    print()
    if FAILS:
        print("%d FAIL" % len(FAILS))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(run())
