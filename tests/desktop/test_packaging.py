"""打包形态回归：daemon 必须 onedir，资源常驻安装目录而非 %TEMP%。

回归背景：onefile 每次启动把模板/certifi 证书解压到 %TEMP%\\_MEIxxxx，
清理工具清掉临时文件后，运行中的 daemon 懒加载资源失败
（TemplateNotFound / FileNotFoundError）→ 所有 /admin 页面 500。
"""

import json
from pathlib import Path

from desktop import build

ROOT = Path(__file__).resolve().parents[2]
TAURI_CONF = ROOT / "src-tauri" / "tauri.conf.json"


def test_daemon_packaged_as_onedir():
    cmd = build.daemon_pyinstaller_cmd()
    assert "--onedir" in cmd
    assert "--onefile" not in cmd


def test_tauri_resources_map_daemon_dir_to_resources_root():
    conf = json.loads(TAURI_CONF.read_text(encoding="utf-8"))
    resources = conf["bundle"]["resources"]
    assert isinstance(resources, dict)
    # onedir 目录整体铺到 $INSTDIR/resources/ 下，
    # 与 find_daemon_exe 预期的 resources/llm-apig-daemon.exe 布局一致
    assert resources.get("resources/llm-apig-daemon/") == "resources/"


def test_staging_copies_whole_onedir_and_removes_legacy_onefile(tmp_path):
    dist_dir = tmp_path / "dist" / "llm-apig-daemon"
    (dist_dir / "_internal" / "app").mkdir(parents=True)
    (dist_dir / "llm-apig-daemon.exe").write_text("exe")
    (dist_dir / "_internal" / "app" / "x.txt").write_text("data")

    resources = tmp_path / "resources"
    resources.mkdir()
    legacy = resources / "llm-apig-daemon.exe"
    legacy.write_text("old onefile")

    exe = build.staging_daemon(resources, dist_dir)

    staged = resources / "llm-apig-daemon"
    assert exe == staged / "llm-apig-daemon.exe"
    assert exe.exists()
    assert (staged / "_internal" / "app" / "x.txt").read_text() == "data"
    assert not legacy.exists()


def test_staging_replaces_stale_onedir(tmp_path):
    dist_dir = tmp_path / "dist" / "newname"
    dist_dir.mkdir(parents=True)
    (dist_dir / "llm-apig-daemon.exe").write_text("new")
    resources = tmp_path / "resources"
    stale = resources / "llm-apig-daemon" / "stale.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("stale")

    build.staging_daemon(resources, dist_dir)

    assert not stale.exists()
    assert (resources / "llm-apig-daemon" / "llm-apig-daemon.exe").exists()


def test_tauri_build_passes_ci_flag_for_empty_password_sign():
    """--ci：未设密码 env 时 tauri-cli 用空密码签名而非交互式提示。

    Windows 上 os.environ[var] = "" 等于删除变量（无法传达“空密码”），
    交互密码提示在无终端环境下挂起（本地双击/后台构建曾卡死）。
    """
    assert "--ci" in build.tauri_build_cmd()


def test_tauri_build_preserves_password_env(monkeypatch):
    """tauri_build 不得清空/删除用户已设置的签名密码环境变量。"""
    import os
    monkeypatch.setenv("TAURI_SIGNING_PRIVATE_KEY", "KEY")
    monkeypatch.setenv("TAURI_SIGNING_PRIVATE_KEY_PASSWORD", "secret")
    calls = []
    monkeypatch.setattr(build, "run", lambda cmd, **kw: calls.append(cmd))

    build.tauri_build()

    assert os.environ["TAURI_SIGNING_PRIVATE_KEY_PASSWORD"] == "secret"
    assert calls and "--ci" in calls[0]
