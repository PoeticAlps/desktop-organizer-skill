---
name: 桌面整理助手
description: 把一个聊天窗口里的产出文件归档到桌面，做成自包含作品文件夹——自带说明、来源记录和 macOS/Windows/Linux 三套启动器，桌面只放当前系统的一个转发入口。触发词：桌面整理助手、归档到桌面、成品与依赖分离、作品落地桌面、把文件移到桌面、整理这个聊天窗口的文件。
---

# 桌面整理助手

一个 skill，两步，自动判断是否需要第一步。用户的实际措辞优先：只说「归档」就只做第一步，只说「分离」就只做第二步。

**安装检测**：若本文件是作为附件被读取的（不在已安装的 skill 目录里），先读同目录的 `AGENTS.md`，按里面的判断逻辑处理；或简单检查 `~/.workbuddy/skills/桌面整理助手` 是否存在——不存在就问用户「检测到桌面整理助手 skill，还没安装，要装吗？」；同意则把本文件夹复制到该路径，提示用户新开对话后用。已存在则跳过，直接按用户的需求执行归档，不要反复提示安装。

## 产出布局（默认）

```
~/Desktop/command/<项目名>.command  ← 所有启动器集中在这里，文件名就是项目名
<会话工作区>/已归档.md              ← 仅 --with-signpost 时写，默认不写
~/Desktop/agent/<项目名>/
├── index.html                    ← 入口页面，可换成 --html 指定
├── README.md                     ← 打开方式、为什么不能双击 HTML、怎么挪位置
├── manifest.json                 ← 来源工作区、归档时间、入口、文件数
└── _启动器/
    ├── <项目名>.command          ← macOS
    ├── <项目名>.bat              ← Windows
    └── <项目名>.sh               ← Linux
```

**所有项目统一放 `~/Desktop/agent/`，所有命令入口统一放 `~/Desktop/command/`，文件名不带"打开"两字，直接是项目名。** 用户桌面已有这两个目录时直接用，不要另建。

项目文件夹是**自包含**的：里面三套启动器都按脚本自身位置找依赖，整个文件夹挪到哪都能用，不认桌面路径。`command/` 里的只是转发入口，删了不影响项目打开。

**默认不再生成桌面根部的成品 HTML 副本**。原因：浏览器在 `file://` 下会拦截 ES Module 和外部 CSS，双击 HTML 必然白屏；副本还依赖 `<base href>` 指向正确位置，文件夹一被挪动就失效。启动器直接 serve 项目文件夹里的入口 HTML，没有这两个问题。用户明确要一份可发送的 HTML 副本时，加 `--with-html`，脚本会生成 `<项目名>.html` 并注入 `<base href="./agent/<项目名>/">` 和 `file://` 防白屏提示。

启动器用 `python3 -m http.server`，Python 3.13 对 `.wasm` 返回 `application/wasm`，其它二进制资源回落到 `application/octet-stream`。端口从 8095 起顺延，`python3` 不在 PATH 时自动查 Homebrew、WorkBuddy 私有目录和 `/usr/bin`。

## 执行流程

### 0. 自动判断是否需要第一步

检查当前聊天工作区根目录（会话 workspace folder）：

- 存在产出文件/目录（排除 `.workbuddy`、`.DS_Store` 等隐藏配置）→ **先执行第一步**。
- 工作区已清空，且 `~/Desktop/agent/` 下已有同名文件夹 → **跳过第一步**，直接做第二步。
- 用户明确指定了源目录，以用户指定为准。

不要碰 `.workbuddy`：那是工作区记忆，不是产物。

### 1. 归档（条件触发）

脚本默认演练，先跑一遍给用户看计划：

```bash
python3 ~/.workbuddy/skills/桌面整理助手/scripts/organize.py \
  --workspace "<聊天工作区根目录>" \
  --name "<作品名>"
```

确认后加 `--apply` 才执行。脚本移动全部可见产出、校验文件数和总字节数、删掉已清空的源目录。

**冲突防护**：目标里已有同名条目时，移动前一次性列出全部冲突并拒绝执行（不加 `--force` 也能保证不吞用户文件）。遇到冲突先让用户移走或改名，再重跑。

**扁平化**：唯一产出是与作品名同名的目录时，直接把它的内容搬进作品根，不生成 `<name>/<name>/` 双层壳。

### 2. 生成自包含文件与启动器

同一个脚本紧接着做这步。只需第二步时（工作区留空）：

```bash
python3 ~/.workbuddy/skills/桌面整理助手/scripts/organize.py \
  --name "<作品名>" \
  --html "index.html" \
  --apply
```

- 入口 HTML 默认 `index.html`，可用 `--html` 指定相对路径。
- 已存在的文件默认跳过、不覆盖；确认要重写加 `--force`。
- 找不到项目目录时脚本会在 `~/Desktop/agent/` 下搜同名候选并中止，先确认位置再重跑。
- 需要额外 HTML 副本时加 `--with-html`。
- `command/` 里不想放入口时加 `--no-desktop-launcher`，用户直接进项目用 `_启动器`。
- 会话侧路标默认不写；加 `--with-signpost` 才在工作区生成 `已归档.md`。
- 命令入口平台默认按当前系统判断，可用 `--platform macos|windows|linux` 强制指定。

### 3. 验证（必做）

验证脚本 `verify.cjs` 两档可用：只用 Node 自带模块跑基础档（入口可达、资源无 404、file:// 防白屏提示），任何机器都能跑；机器上恰好有 playwright + Chrome 时自动升级完整档（截图、console error、交互）。硬编码路径已移除，换台机器不用改脚本。

用作品文件夹作为 HTTP 根，打开入口页面：

```bash
python3 -m http.server 8099 --bind 127.0.0.1 --directory "<作品文件夹>" &
node ~/.workbuddy/skills/桌面整理助手/scripts/verify.cjs \
  "http://127.0.0.1:8099/index.html?preview=1" /tmp/verify.png
```

检查：

1. 无 console error、无 404
2. canvas / 主视觉正常渲染
3. 至少点开一个交互按钮看是否响应
4. 涉及摄像头、Web Audio 的页面，确认是权限提示而不是资源 404

若用了 `--with-html`，还要验证桌面副本在 `file://` 下显示中文提示而非白屏：

```bash
node ~/.workbuddy/skills/桌面整理助手/scripts/verify.cjs \
  "file://$HOME/Desktop/<urlencode 后的作品名>.html"
```

只能走 HTTP(S)，不能双击 `file://`：ES Module 会被浏览器拦掉，页面白屏。

## 硬性约束

- **不删除**任何用户文件；移动/覆盖前校验目标不存在，覆盖已有文件必须 `--force` 且先告知用户。
- **不碰** `.workbuddy`、`~/.workbuddy`、系统目录。
- 归档后核对文件数量和字节数，不一致就停下来报告。
- 验证失败不要交付，先修。
- 中文路径用 `urllib.parse.quote` 编码，不要手工拼。

## 常见情况

- **项目文件夹被挪到别处** → 文件夹内的三套启动器按自身位置找依赖，永远有效；`command/` 里的转发入口默认指向 `~/Desktop/agent/<项目名>/`，挪走后需要在 `agent/` 下搜索兜底，或直接进文件夹用里面的启动器。
- **页面里用 `location.href` / `document.currentScript` 拼资源路径** → 因为启动器直接 serve 作品根，这类路径通常正常；若发现 404，检查脚本里的入口路径常量。
- **单文件诉求** → 不做内联。说明 MediaPipe/wasm 之类的二进制资源不适合内联，建议保持启动器 + 依赖文件夹的布局。
- **旧服务还在跑** → 移走目录后旧服务会 404；移动前提醒用户，移动后从新路径重启。
- **跨平台分发** → 整个 `agent/<项目名>/` 拷到 Windows/Mac/Linux 都能开，用各自 `_启动器` 里同名的脚本；`command/` 里的转发入口只按当前系统生成一份，拷到别的系统直接用项目内的。
- **白屏排查** → 先读 `manifest.json` 的 `entry`：值为 `index.html` 是资源 404（用 `verify.cjs` 查），值为 `<项目名>/index.html` 是套娃。后者按 README「七、坏了怎么修」把内层内容提到根层、空壳进废纸篓、加 `--force` 重跑脚本重算入口。
