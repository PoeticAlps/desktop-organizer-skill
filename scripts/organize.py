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
# 服务/业务型项目的启动器：不起 HTTP 服务，直接执行项目自带的启动脚本
SERVICE_LAUNCH_IN_MAC = '''#!/bin/zsh
# 服务型项目启动器：直接执行项目自带的启动脚本
DEPS="$(cd -- "$(dirname -- "$0")/.." && pwd)"
TARGET="$DEPS/__ENTRY__"
if [ ! -f "$TARGET" ]; then
  echo "找不到启动脚本：$TARGET"
  read "?按回车关闭"
  exit 1
fi
echo "项目目录: $DEPS"
echo "执行: $TARGET"
exec /bin/bash "$TARGET"
'''

SERVICE_LAUNCH_IN_WIN = '''@echo off
chcp 65001 >nul
echo 这是服务/业务型项目（macOS launchd + shell 启动脚本）。
echo Windows 下请改用项目自带的启动方式，或到 macOS 上运行 _启动器\\__NAME__.command
pause
'''

SERVICE_LAUNCH_IN_LINUX = '''#!/bin/sh
DEPS=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TARGET="$DEPS/__ENTRY__"
if [ ! -f "$TARGET" ]; then echo "找不到启动脚本: $TARGET"; exit 1; fi
exec /bin/sh "$TARGET"
'''

SERVICE_INTERNAL = {
    "macos": ("__NAME__.command", SERVICE_LAUNCH_IN_MAC, 0o755),
    "windows": ("__NAME__.bat", SERVICE_LAUNCH_IN_WIN, None),
    "linux": ("__NAME__.sh", SERVICE_LAUNCH_IN_LINUX, 0o755),
}

# 服务型项目：为每个自带 .command 生成桌面转发入口（项目名前缀，避免跨项目撞名）
ACTION_FWD_MAC = '''#!/bin/zsh
# 转发到 agent/__PROJECT__/ 里项目自带的启动脚本
PROJ="$HOME/Desktop/agent/__PROJECT__"
ENTRY="$PROJ/__ENTRY__"
if [ ! -f "$ENTRY" ]; then
  echo "找不到启动脚本：$ENTRY"
  read "?按回车关闭"
  exit 1
fi
exec /bin/bash "$ENTRY"
'''

# 服务型项目：桌面默认入口（文件名为「项目名 动作」），转发到项目内启动器
SERVICE_DESK_MAC = '''#!/bin/zsh
# 桌面入口：转发到项目内的服务型启动器
PROJ="$HOME/Desktop/agent/__PROJECT__"
ENTRY="$PROJ/_启动器/__PROJECT__.command"
if [ ! -x "$ENTRY" ]; then
  echo "找不到启动器：$ENTRY"
  read "?按回车关闭"
  exit 1
fi
exec "$ENTRY"
'''

SERVICE_HINTS = ("领取", "签到", "checkin", "claim", "立即", "启动", "start", "run", "恢复")


def detect_mode(deps_dir: Path, explicit: str | None) -> str:
    """static=静态网页；service=服务/业务型（自带 .command、launchd、node 后端）。"""
    if explicit in ("static", "service"):
        return explicit
    root = deps_dir
    if (root / "index.html").is_file():
        return "static"
    if (root / "launchagents").is_dir():
        return "service"
    if (root / "package.json").is_file():
        return "service"
    if any(root.glob("*.command")):
        return "service"
    return "static" if list(root.rglob("*.html")) else "service"


def service_commands(deps_dir: Path) -> list[Path]:
    return sorted((p for p in deps_dir.glob("*.command") if p.is_file()), key=lambda p: p.name)


def pick_entry_command(deps_dir: Path, explicit: str | None) -> str:
    """服务型项目的默认启动脚本（相对项目根）。多脚本时优先业务类（领取/签到/启动）。"""
    if explicit:
        p = (deps_dir / explicit).resolve()
        if not p.is_file() or deps_dir.resolve() not in p.parents:
            raise SystemExit(f"--entry-command 必须指向项目内的启动脚本: {explicit}")
        return p.relative_to(deps_dir.resolve()).as_posix()
    cmds = service_commands(deps_dir)
    if not cmds:
        raise SystemExit("服务型项目需要 --entry-command 指定项目自带的启动脚本（项目根下没有 *.command）")
    hinted = None
    for h in SERVICE_HINTS:
        for p in cmds:
            if h.lower() in p.stem.lower():
                hinted = p
                break
        if hinted:
            break
    return (hinted or cmds[0]).name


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


def readme_text(name: str, entry: str, source: Path, when: str, mode: str = "static") -> str:
    if mode == "service":
        open_section = f"""## 怎么打开

- macOS：双击 `_启动器/{name}.command`，会直接执行项目自带的 `{entry}`（不走浏览器）
- Windows：`_启动器/{name}.bat` 只是提示；这类项目请在 macOS 上运行
- Linux：运行 `_启动器/{name}.sh`

桌面 `command/{name}.command` 是转发入口；`command/{name}-*.command` 是项目里每个脚本的独立入口（项目名前缀，避免跨项目撞名）。

## 这是服务/业务型项目

不是静态网页，**不要**用浏览器直接开。它靠项目自带的启动脚本干活（执行任务、恢复定时服务）。

"""
    else:
        open_section = f"""## 怎么打开

- macOS：双击 `_启动器/{name}.command`
- Windows：双击 `_启动器/{name}.bat`
- Linux：运行 `_启动器/{name}.sh`

桌面 `command/{name}.command` 只是转发到这里的快捷入口，删了不影响使用。

## 别直接双击 {entry}

浏览器在 `file://` 下会拦 ES Module 和外部 CSS，直接双击 HTML 会白屏。
启动器会在本机起一个临时 HTTP 服务（127.0.0.1:8095 起），用浏览器打开，
关掉启动器窗口服务就停。

"""
    return f"""# {name}

从 WorkBuddy 对话归档出来的作品，依赖全在这个文件夹里。

{open_section}## 挪位置

整个文件夹挪到哪都能用，启动器按自身位置找依赖，不认桌面路径。

## 来源

- 工作区：`{source}`
- 归档时间：`{when}`
- 类型：`{mode}`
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
    ap.add_argument("--launch-mode", choices=["auto", "static", "service"], default="auto",
                    help="项目类型：auto 自动判断；static 静态网页；service 服务/业务型（直接执行自带 .command）")
    ap.add_argument("--entry-command", help="服务型项目默认启动脚本，相对项目根，如 立即领取.command")
    ap.add_argument("--entry-label", help="服务型桌面入口的显示名，默认取启动脚本名，如 自动领取")
    ap.add_argument("--all-command-entries", action="store_true",
                    help="服务型：除默认入口外，为项目每个自带 .command 都生成桌面入口（默认只生成一个）")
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
    step1_needed = bool(outputs) and workspace != target.resolve()
    out_name = args.out or f"{name}.html"
    out = DESKTOP / out_name
    plat = detect_platform() if args.platform == "auto" else args.platform
    desk_fname = DESKTOP_L[plat][0].replace("__NAME__", name)
    launcher_path = COMMANDS_DIR / desk_fname

    print("=== 计划 ===")
    print(f"工作区: {workspace}")
    print(f"会话路标 -> {'写入 ' + str(workspace / SIGNPOST_FILE) if args.with_signpost else '跳过（默认不写，加 --with-signpost 才写）'}")
    if step1_needed:
        print("第一步 归档: 执行")
    elif outputs and workspace == target.resolve():
        print("第一步 归档: 跳过（源目录就是 agent 目标目录，无需搬动）")
    else:
        print("第一步 归档: 跳过（工作区无待归档产出）")
    if step1_needed:
        roots = [p for p in outputs if p.is_dir() and p.name == name]
        if roots:
            shown = [(c, target / c.name) for c in outputs_in(roots[0])]
            shown += [(p, target / p.name) for p in outputs if p != roots[0]]
        else:
            shown = [(p, target / p.name) for p in outputs]
        for src, dest in shown:
            print(f"  {src}  ->  {dest}")
    preview_deps = target if target.is_dir() else None
    preview_mode = detect_mode(preview_deps, args.launch_mode) if preview_deps else args.launch_mode
    if preview_deps and preview_mode == "service":
        try:
            preview_entry = pick_entry_command(preview_deps, args.entry_command)
        except SystemExit as e:
            preview_entry = f"（错误: {e}）"
    else:
        preview_entry = args.entry_command or args.html
    print(f"第二步 自包含: 类型 {preview_mode}，入口 {preview_entry or '自动判断'}")
    if preview_deps and preview_mode == "service":
        print("  服务入口 -> 默认只一个；需要多脚本入口加 --all-command-entries")
    print(f"  说明    -> {target / README_FILE}")
    print(f"  来源    -> {target / MANIFEST_FILE}")
    print(f"  启动器  -> {target / LAUNCHER_DIR}/ (macOS / Windows / Linux 三套)")
    if args.no_desktop_launcher:
        cmd_shown = "跳过（--no-desktop-launcher）"
    elif preview_mode == "service":
        _plabel = args.entry_label or (Path(preview_entry).stem if preview_entry and not str(preview_entry).startswith("（") else "<动作>")
        cmd_shown = COMMANDS_DIR / f"{name} {_plabel}.command"
    else:
        cmd_shown = launcher_path
    print(f"  命令入口 -> {cmd_shown}")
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

    mode = detect_mode(deps_dir, args.launch_mode)
    html = None
    entry_command = None
    if mode == "static":
        html = pick_html(deps_dir, args.html)
        entry = html.relative_to(deps_dir).as_posix()
    else:
        entry_command = pick_entry_command(deps_dir, args.entry_command)
        entry = entry_command
    when = datetime.now().astimezone().isoformat(timespec="seconds")
    count, size = tree_stats([deps_dir])

    print("\n=== 写入自包含文件 ===")
    if args.with_signpost and workspace.is_dir() and workspace != deps_dir:
        write_new(workspace / SIGNPOST_FILE,
                  signpost_text(name, deps_dir, entry, when), None, args.force)
    write_new(deps_dir / README_FILE, readme_text(name, entry, workspace, when, mode), None, args.force)
    internal = SERVICE_INTERNAL if mode == "service" else INTERNAL
    manifest = {
        "generator": "agent对话框整理skill",
        "name": name,
        "mode": mode,
        "entry": entry,
        "source_workspace": str(workspace),
        "archived_at": when,
        "file_count_at_archive": count,
        "total_bytes_at_archive": size,
        "internal_launchers": {k: v[0] for k, v in internal.items()},
    }
    if mode == "service":
        manifest["entry_command"] = entry_command
        manifest["project_commands"] = [p.name for p in service_commands(deps_dir)]
    write_new(deps_dir / MANIFEST_FILE,
              json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", None, args.force)
    for key, (_fname, tpl, lmode) in internal.items():
        write_new(deps_dir / LAUNCHER_DIR / launcher_name(key, name),
                  render(tpl, name, entry), lmode, args.force)

    action_paths: list[Path] = []
    if not args.no_desktop_launcher:
        if mode == "service" and plat == "macos":
            label = args.entry_label or Path(entry_command).stem
            apath = COMMANDS_DIR / f"{name} {label}.command"
            write_new(apath, SERVICE_DESK_MAC.replace("__PROJECT__", name), 0o755, args.force)
            action_paths.append(apath)
            launcher_path = apath
            if args.all_command_entries:
                for p in service_commands(deps_dir):
                    if p.name == entry_command:
                        continue
                    aname = f"{name} {p.stem}"
                    ap2 = COMMANDS_DIR / f"{aname}.command"
                    body = ACTION_FWD_MAC.replace("__PROJECT__", name)
                    write_new(ap2, render(body, aname, p.name), 0o755, args.force)
                    action_paths.append(ap2)
        elif mode == "service":
            # 非 macOS 不生成桌面入口，用项目内 _启动器
            launcher_path = None
        else:
            _fname, tpl, lmode = DESKTOP_L[plat]
            write_new(launcher_path, render(tpl, name, entry), lmode, args.force)
    else:
        launcher_path = None

    deliverable = None
    if args.with_html and html:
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
        "mode": mode,
        "entry_command": entry_command,
        "source_html": str(html) if html else None,
        "action_entries": [str(p) for p in action_paths],
        "archived": step1_needed,
        "platform": plat,
        "signpost": str(workspace / SIGNPOST_FILE) if args.with_signpost else None,
        "internal_launchers": [str(deps_dir / LAUNCHER_DIR / launcher_name(k, name)) for k in INTERNAL],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
