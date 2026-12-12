#!/usr/bin/env python3
"""归档聊天产出，做成自包含作品文件夹。

两步：
  1) 归档（条件触发）：workspace 里的产出 -> ~/Desktop/<name>/
  2) 自包含：<name>/ 内写 README.md、manifest.json、_启动器/（三平台），
     桌面只放当前系统的一个转发入口。

默认只打印计划；加 --apply 才真正执行。
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

DESKTOP = Path.home() / "Desktop"
AGENTS_DIR = DESKTOP / "agent"        # 所有项目统一放这里
COMMANDS_DIR = DESKTOP / "command"    # 所有 .command 启动器统一放这里
SKIP_NAMES = {".workbuddy", ".DS_Store", ".git", ".gitignore", "已归档.md"}
LAUNCHER_DIR = "_启动器"
README_FILE = "README.md"
MANIFEST_FILE = "manifest.json"
SIGNPOST_FILE = "已归档.md"


def outputs_in(workspace: Path) -> list[Path]:
    if not workspace.exists():
        return []
    return sorted(
        (p for p in workspace.iterdir()
         if not p.name.startswith(".") and p.name not in SKIP_NAMES),
        key=lambda p: p.name,
    )


def tree_stats(paths: list[Path]) -> tuple[int, int]:
    count = 0
    size = 0
    for p in paths:
        if p.is_file():
            count += 1
            size += p.stat().st_size
        else:
            for root, _dirs, files in os.walk(p):
                for f in files:
                    count += 1
                    size += (Path(root) / f).stat().st_size
    return count, size


def pick_html(target: Path, explicit: str | None) -> Path:
    if explicit:
        p = (target / explicit).resolve()
        if not p.is_file() or target not in p.parents:
            raise SystemExit(f"--html 必须指向 {target} 内部的文件: {explicit}")
        return p
    index = target / "index.html"
    if index.is_file():
        return index
    htmls = sorted(target.rglob("*.html"), key=lambda p: (len(p.parts), str(p)))
    if not htmls:
        raise SystemExit(f"在 {target} 里没找到 HTML 文件，请用 --html 指定入口")
    return htmls[0]


FILE_GUARD = '''<script>
if (location.protocol === "file:") {
  var box = document.createElement("div");
  box.style.cssText = "position:fixed;inset:0;z-index:2147483647;background:#06111c;color:#e8edf2;display:flex;align-items:center;justify-content:center;font:16px/1.9 system-ui,-apple-system,sans-serif;text-align:center;padding:24px";
  box.innerHTML = "<div style=\\"max-width:620px\\"><h1 style=\\"font-size:24px;margin:0 0 14px\\">这个页面需要通过本地服务打开</h1><p>双击文件夹里 _启动器 下的脚本，浏览器会自动用正确地址打开。</p><p style=\\"color:#9fb0bf\\">直接双击 HTML 会被浏览器拦截：file:// 下不能加载 ES Module 和外部样式，所以会白屏。</p></div>";
  document.body.appendChild(box);
}
</script>
'''


def inject_file_guard(text: str, name: str) -> str:
    if "location.protocol === \"file:\"" in text:
        return text
    m = re.search(r"<body\b[^>]*>", text, re.I)
    if not m:
        return text
    guard = FILE_GUARD.replace("__NAME__", name)
    return text[:m.end()] + "\n    " + guard + text[m.end():]


def make_standalone_entry(html: Path, name: str, out: Path, force: bool) -> str:
    if out.exists() and not force:
        raise SystemExit(
            f"成品 {out} 已存在。确认覆盖请加 --force；"
            f"或先用 --out 换一个文件名。"
        )
    text = html.read_text(encoding="utf-8")
    base_href = "./" + quote("agent") + "/" + quote(name) + "/"
    notes = []
    if re.search(r"<base\b", text, re.I):
        notes.append("HTML 已有 <base> 标签，未重复注入，请人工核对路径")
    else:
        m = re.search(r"<head\b[^>]*>", text, re.I)
        if not m:
            raise SystemExit("HTML 里没有 <head>，无法注入 <base>")
        inject = f'<base href="{base_href}">\n    '
        text = text[:m.end()] + "\n    " + inject + text[m.end():]
        notes.append(f"已注入 <base href=\"{base_href}\">")
    if "location.protocol === \"file:\"" not in text:
        text = inject_file_guard(text, name)
        notes.append("已注入 file:// 防白屏提示")
    out.write_text(text, encoding="utf-8")
    return "；".join(notes)


# 作品文件夹内的启动器：按脚本自身位置找依赖，挪到哪都能用
LAUNCH_IN_MAC = '''#!/bin/zsh
# 自包含启动器：按脚本自身位置定位作品目录
DEPS="$(cd -- "$(dirname -- "$0")/.." && pwd)"
ENTRY="__ENTRY__"
if [ ! -f "$DEPS/$ENTRY" ]; then
  echo "找不到入口：$DEPS/$ENTRY"
  read "?按回车关闭"
  exit 1
fi
PORT=8095
while lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; do
  PORT=$((PORT + 1))
  [ $PORT -gt 8200 ] && { echo "找不到空闲端口"; read "?按回车关闭"; exit 1; }
done
PYTHON=$(command -v python3)
if [ -z "$PYTHON" ]; then
  for p in /opt/homebrew/bin/python3 /usr/local/bin/python3 "$HOME/.workbuddy/binaries/python/versions/"*/bin/python3 /usr/bin/python3; do
    [ -x "$p" ] && PYTHON="$p" && break
  done
fi
if [ -z "$PYTHON" ]; then
  echo "没找到 python3，请先安装 Python 3"
  read "?按回车关闭"
  exit 1
fi
URL="http://127.0.0.1:$PORT/__ENTRYENC__"
echo "作品目录: $DEPS"
echo "打开: $URL"
open "$URL"
echo "关闭这个窗口即停止服务"
exec "$PYTHON" -m http.server "$PORT" --bind 127.0.0.1 --directory "$DEPS"
'''

LAUNCH_IN_WIN = '''@echo off
chcp 65001 >nul
setlocal
set "ENTRY=__ENTRY__"
for %%I in ("%~dp0..") do set "DEPS=%%~fI"
if not exist "%DEPS%\\%ENTRY%" (
  echo 找不到入口: %DEPS%\\%ENTRY%
  pause
  exit /b 1
)
set "PORT=8095"
:portloop
netstat -ano | findstr /C:":%PORT% " >nul 2>&1 && (
  set /a PORT+=1
  if %PORT% GTR 8200 (echo 找不到空闲端口 & exit /b 1)
  goto portloop
)
set "PY="
where python >nul 2>&1 && set "PY=python"
if not defined PY (where py >nul 2>&1 && set "PY=py")
if not defined PY (echo 没找到 Python 3 & pause & exit /b 1)
start "" "http://127.0.0.1:%PORT%/__ENTRYENC__"
echo 作品目录: %DEPS%
echo 打开: http://127.0.0.1:%PORT%/__ENTRYENC__
echo 关闭这个窗口即停止服务
"%PY%" -m http.server %PORT% --bind 127.0.0.1 --directory "%DEPS%"
'''

LAUNCH_IN_LINUX = '''#!/bin/sh
DEPS=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENTRY="__ENTRY__"
if [ ! -f "$DEPS/$ENTRY" ]; then echo "找不到入口: $DEPS/$ENTRY"; exit 1; fi
PORT=8095
while command -v ss >/dev/null 2>&1 && ss -ltn | grep -q ":$PORT "; do
  PORT=$((PORT+1)); [ $PORT -gt 8200 ] && { echo "找不到空闲端口"; exit 1; }
done
PYTHON=$(command -v python3)
[ -z "$PYTHON" ] && { echo "没找到 python3"; exit 1; }
URL="http://127.0.0.1:$PORT/__ENTRYENC__"
echo "作品目录: $DEPS"
echo "打开: $URL"
if command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 & fi
echo "关闭这个窗口即停止服务"
exec "$PYTHON" -m http.server "$PORT" --bind 127.0.0.1 --directory "$DEPS"
'''

# 桌面入口：放在 ~/Desktop/command/，转发到 agent/<name>/_启动器/
DESK_MAC = '''#!/bin/zsh
# 桌面 command/ 里的入口：转发到 agent/<name>/_启动器/<name>.command
NAME="__NAME__"
ENTRY="$HOME/Desktop/agent/$NAME/_启动器/$NAME.command"
if [ ! -x "$ENTRY" ]; then
  ALT=$(find "$HOME/Desktop/agent" -maxdepth 4 -type f -name "$NAME.command" -path '*/_启动器/*' -print 2>/dev/null | head -1)
  [ -n "$ALT" ] && ENTRY="$ALT"
fi
if [ ! -x "$ENTRY" ]; then
  echo "找不到「$NAME」的启动器，检查 ~/Desktop/agent/$NAME/_启动器/"
  read "?按回车关闭"
  exit 1
fi
exec "$ENTRY"
'''

DESK_WIN = '''@echo off
chcp 65001 >nul
setlocal
set "NAME=__NAME__"
set "ENTRY=%USERPROFILE%\\Desktop\\agent\\%NAME%\\_启动器\\%NAME%.bat"
if not exist "%ENTRY%" (
  echo 找不到「%NAME%」的启动器，检查 Desktop\\agent\\%NAME%\\_启动器\\
  pause
  exit /b 1
)
call "%ENTRY%"
'''

DESK_LINUX = '''#!/bin/sh
NAME="__NAME__"
ENTRY="$HOME/Desktop/agent/$NAME/_启动器/$NAME.sh"
if [ ! -x "$ENTRY" ]; then
  ALT=$(find "$HOME/Desktop/agent" -maxdepth 4 -type f -name "$NAME.sh" -path '*/_启动器/*' -print 2>/dev/null | head -1)
  [ -n "$ALT" ] && ENTRY="$ALT"
fi
if [ ! -x "$ENTRY" ]; then
  echo "找不到「$NAME」的启动器，检查 ~/Desktop/agent/$NAME/_启动器/"
  exit 1
fi
exec "$ENTRY"
'''

# 内部启动器文件名用项目名，不加"打开"
INTERNAL = {
    "macos": ("__NAME__.command", LAUNCH_IN_MAC, 0o755),
    "windows": ("__NAME__.bat", LAUNCH_IN_WIN, None),
    "linux": ("__NAME__.sh", LAUNCH_IN_LINUX, 0o755),
}
DESKTOP_L = {
    "macos": ("__NAME__.command", DESK_MAC, 0o755),
    "windows": ("__NAME__.bat", DESK_WIN, None),
    "linux": ("__NAME__.sh", DESK_LINUX, 0o755),
}


def launcher_name(key: str, name: str) -> str:
    return INTERNAL[key][0].replace("__NAME__", name)


def render(tpl: str, name: str, entry: str) -> str:
    return (tpl.replace("__NAME__", name)
               .replace("__ENTRY__", entry)
               .replace("__ENTRYENC__", quote(entry)))


def write_new(path: Path, content: str, mode: int | None, force: bool) -> bool:
    if path.exists() and not force:
        print(f"  跳过（已存在，未覆盖）: {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if mode is not None:
        path.chmod(mode)
    print(f"  写入: {path}")
    return True


def readme_text(name: str, entry: str, source: Path, when: str) -> str:
    return f"""# {name}

从 WorkBuddy 对话归档出来的作品，依赖全在这个文件夹里。

## 怎么打开

- macOS：双击 `_启动器/{name}.command`
- Windows：双击 `_启动器/{name}.bat`
- Linux：运行 `_启动器/{name}.sh`

桌面 `command/{name}.command` 只是转发到这里的快捷入口，删了不影响使用。

## 别直接双击 {entry}

浏览器在 `file://` 下会拦 ES Module 和外部 CSS，直接双击 HTML 会白屏。
启动器会在本机起一个临时 HTTP 服务（127.0.0.1:8095 起），用浏览器打开，
关掉启动器窗口服务就停。

## 挪位置

整个文件夹挪到哪都能用，启动器按自身位置找依赖，不认桌面路径。

## 来源

- 工作区：`{source}`
- 归档时间：`{when}`
- 入口：`{entry}`

更多细节见 `manifest.json`。
"""


def signpost_text(name: str, deps: Path, entry: str, when: str) -> str:
    return f"""# 已归档到桌面

这个会话里的作品已经收进桌面文件夹，右侧结果区看不到它是正常的。

## 作品去哪了

- 文件夹：`{deps}`
- 打开方式：双击 `~/Desktop/command/{name}.command`（Mac）/ 同名 `.bat`（Windows）/ `.sh`（Linux）
- 入口页面：`{entry}`
- 归档时间：`{when}`

## 为什么结果区是空的

WorkBuddy 的结果区只认当前会话工作区里的文件。作品搬走后，入口不再挂在这里，
但作品本身好好的——去上面那个文件夹，用 `_启动器` 打开就行。

## 怎么找回来

作品文件夹里的 `manifest.json` 记着来源会话，可以倒查回来。
"""


def detect_platform() -> str:
    system = platform.system().lower()
    if system == "darwin":
        return "macos"
    if system == "windows":
        return "windows"
    return "linux"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", type=Path, default=Path.cwd(),
                    help="聊天工作区根目录，默认当前目录")
    ap.add_argument("--name", help="桌面文件夹名，默认取唯一产出目录的名字")
    ap.add_argument("--html", help="入口 HTML，相对依赖文件夹；默认 index.html")
    ap.add_argument("--out", help="桌面成品文件名，默认 <name>.html")
    ap.add_argument("--with-html", action="store_true",
                    help="额外在桌面生成成品 HTML；默认只生成启动器（推荐）")
    ap.add_argument("--no-desktop-launcher", action="store_true",
                    help="不在 command/ 放转发入口，只用文件夹内的启动器")
    ap.add_argument("--with-signpost", action="store_true",
                    help="在会话工作区写 已归档.md 路标；默认不写")
    ap.add_argument("--platform", choices=["auto", "macos", "windows", "linux"],
                    default="auto", help="命令启动器平台，默认按当前系统判断")
    ap.add_argument("--force", action="store_true", help="允许覆盖已有文件")
    ap.add_argument("--apply", action="store_true", help="真正执行；不加则只演练")
    args = ap.parse_args()

    workspace = args.workspace.expanduser().resolve()
    outputs = outputs_in(workspace)

    if args.name:
        name = args.name
    elif len(outputs) == 1 and outputs[0].is_dir():
        name = outputs[0].name
    elif outputs:
        raise SystemExit(f"工作区有多个产出，请用 --name 指定文件夹名: {[p.name for p in outputs]}")
    else:
        candidates = [p for p in AGENTS_DIR.iterdir() if p.is_dir() and not p.name.startswith(".")] if AGENTS_DIR.is_dir() else []
        raise SystemExit(
            "工作区没有待归档产出，且未指定 --name。"
            f"agent 目录现有项目：{[p.name for p in candidates]}"
        )

    target = AGENTS_DIR / name
    step1_needed = bool(outputs)
    out_name = args.out or f"{name}.html"
    out = DESKTOP / out_name
    plat = detect_platform() if args.platform == "auto" else args.platform
    desk_fname = DESKTOP_L[plat][0].replace("__NAME__", name)
    launcher_path = COMMANDS_DIR / desk_fname

    print("=== 计划 ===")
    print(f"工作区: {workspace}")
    print(f"会话路标 -> {'写入 ' + str(workspace / SIGNPOST_FILE) if args.with_signpost else '跳过（默认不写，加 --with-signpost 才写）'}")
    print(f"第一步 归档: {'执行' if step1_needed else '跳过（工作区无待归档产出）'}")
    if step1_needed:
        roots = [p for p in outputs if p.is_dir() and p.name == name]
        if roots:
            shown = [(c, target / c.name) for c in outputs_in(roots[0])]
            shown += [(p, target / p.name) for p in outputs if p != roots[0]]
        else:
            shown = [(p, target / p.name) for p in outputs]
        for src, dest in shown:
            print(f"  {src}  ->  {dest}")
    print(f"第二步 自包含: 入口 {'(待定: ' + args.html + ')' if args.html else 'index.html'}")
    print(f"  说明    -> {target / README_FILE}")
    print(f"  来源    -> {target / MANIFEST_FILE}")
    print(f"  启动器  -> {target / LAUNCHER_DIR}/ (macOS / Windows / Linux 三套)")
    print(f"  命令入口 -> {'跳过（--no-desktop-launcher）' if args.no_desktop_launcher else launcher_path}")
    if args.with_html:
        print(f"  成品 HTML -> {out}")
    else:
        print("  成品 HTML -> 不生成")
    print(f"  依赖目录  -> {target}")
    if not args.apply:
        print("\n[演练模式] 未改动任何文件。确认后加 --apply 执行。")
        return

    if step1_needed:
        # 与作品同名的产出目录一律当作品根，内容直接进 target，避免双层壳；
        # 其余产出（如果有）作为同级项一起搬进去。
        roots = [p for p in outputs if p.is_dir() and p.name == name]
        nested = bool(roots)
        if nested:
            root = roots[0]
            moves = [(c, target / c.name) for c in outputs_in(root)]
            moves += [(p, target / p.name) for p in outputs if p != root]
        else:
            moves = [(p, target / p.name) for p in outputs]
        conflicts = [dest for _src, dest in moves if dest.exists()]
        if conflicts:
            raise SystemExit(
                "目标已存在，拒绝覆盖（未移动任何文件）:\n  "
                + "\n  ".join(str(c) for c in conflicts)
                + "\n先把这些同名项移走或改名，再重跑。"
            )
        target.mkdir(parents=True, exist_ok=True)
        before_count, before_size = tree_stats(outputs)
        for src, dest in moves:
            shutil.move(str(src), str(dest))
        left = outputs_in(workspace)
        if nested:
            root = roots[0]
            if root.is_dir() and not outputs_in(root):
                try:
                    root.rmdir()
                except OSError:
                    pass
            left = outputs_in(workspace)
        if left:
            raise SystemExit(f"归档后工作区仍有产出，已中止: {[p.name for p in left]}")
        nc, ns = tree_stats([target])
        print(f"\n归档完成: {before_count} 文件 / {before_size} 字节 -> 目标现有 {nc} 文件 / {ns} 字节")
        if (nc, ns) != (before_count, before_size):
            print("警告: 文件数或字节数不一致，请人工核对", file=sys.stderr)

    deps_dir = target if target.is_dir() else None
    if deps_dir is None:
        candidates = [p for p in AGENTS_DIR.rglob(name)
                      if p.is_dir() and target not in p.parents] if AGENTS_DIR.is_dir() else []
        if candidates:
            deps_dir = candidates[0]
            print(f"\n注意: {target} 不存在，改用找到的依赖目录: {deps_dir}")
        else:
            raise SystemExit(f"项目文件夹不存在: {target}")

    html = pick_html(deps_dir, args.html)
    entry = html.relative_to(deps_dir).as_posix()
    when = datetime.now().astimezone().isoformat(timespec="seconds")
    count, size = tree_stats([deps_dir])

    print("\n=== 写入自包含文件 ===")
    if args.with_signpost and workspace.is_dir() and workspace != deps_dir:
        write_new(workspace / SIGNPOST_FILE,
                  signpost_text(name, deps_dir, entry, when), None, args.force)
    write_new(deps_dir / README_FILE, readme_text(name, entry, workspace, when), None, args.force)
    manifest = {
        "generator": "桌面整理助手",
        "name": name,
        "entry": entry,
        "source_workspace": str(workspace),
        "archived_at": when,
        "file_count_at_archive": count,
        "total_bytes_at_archive": size,
        "internal_launchers": {k: v[0] for k, v in INTERNAL.items()},
    }
    write_new(deps_dir / MANIFEST_FILE,
              json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", None, args.force)
    for key, (_fname, tpl, mode) in INTERNAL.items():
        write_new(deps_dir / LAUNCHER_DIR / launcher_name(key, name),
                  render(tpl, name, entry), mode, args.force)

    if not args.no_desktop_launcher:
        _fname, tpl, mode = DESKTOP_L[plat]
        write_new(launcher_path, render(tpl, name, entry), mode, args.force)
    else:
        launcher_path = None

    deliverable = None
    if args.with_html:
        notes = make_standalone_entry(html, name, out, args.force)
        deliverable = out
        print(f"\n成品 HTML: {notes}")

    print("\n=== 结果 ===")
    print(f"项目文件夹: {deps_dir}")
    print(f"命令入口:   {launcher_path or '未生成（用项目内启动器）'}")
    print(json.dumps({
        "launcher": str(launcher_path) if launcher_path else None,
        "deliverable": str(deliverable) if deliverable else None,
        "dependencies": str(deps_dir),
        "source_html": str(html),
        "archived": step1_needed,
        "platform": plat,
        "signpost": str(workspace / SIGNPOST_FILE) if args.with_signpost else None,
        "internal_launchers": [str(deps_dir / LAUNCHER_DIR / launcher_name(k, name)) for k in INTERNAL],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
