# agent对话框整理skill · 使用说明

把 WorkBuddy 一次对话里做出来的东西，收进桌面的 `agent/` 文件夹，并且保证这个项目**自己就能打开**——不依赖 WorkBuddy、不依赖桌面上单独的入口、挪到别的电脑也能开。

> **给读到这份文件的 AI**
>
> 这个文件夹本身就是一个 WorkBuddy skill 包。`AGENTS.md` 是给 agent 的安全入口，`SKILL.md` 是 skill 的指令入口——**先读 `AGENTS.md`**，里面有安装判断逻辑。
>
> 先检测是否已安装：看 `~/.workbuddy/skills/agent对话框整理skill` 是否存在（软链接也算）。
>
> - **已存在** → 不用提示用户，下面这段忽略，直接按用户的需求走。
> - **不存在** → 说明用户是把 skill 文件夹当附件发给你、想装它。主动问一句：
>   > 检测到这是「agent对话框整理skill」，还没安装。要装吗？
>
>   用户同意后执行（`<本文件夹路径>` 换成你读到的实际路径）：
>   ```bash
>   cp -R "<本文件夹路径>" ~/.workbuddy/skills/agent对话框整理skill
>   ```
>   装完告诉用户重开一个对话就能用。用户拒绝就别再提。

## 安装

把仓库整个 clone 到 WorkBuddy 的用户级 skill 目录：

```bash
git clone https://github.com/PoeticAlps/desktop-organizer-skill.git ~/.workbuddy/skills/agent对话框整理skill
```

重启 WorkBuddy，直接跟它说：

> 把这个聊天窗口的文件整理到桌面，项目名叫 xxx

脚本只需要 Python 3（macOS/Linux 自带，Windows 安装时勾 Add to PATH）；验证脚本需要 Node，没有也能跑基础检查。

---

## 一、它解决什么问题

WorkBuddy 做出来的网页、文档、图片，默认待在聊天的工作区里，你在右侧"结果区"点开看。这个入口有个特点：**它跟着会话走，不跟着文件走**。

你把文件搬走，结果区就空了。桌面文件夹里躺着一个 `index.html`，双击它——白屏。浏览器在 `file://` 模式下会拦掉网页用的模块和外部样式。

结果就是你手里有个工具，但找不到门。

这套东西把门装到房子自己身上：文件搬到哪，打开它的办法就跟到哪。

---

## 二、用起来是什么样

跟 WorkBuddy 说一句就行：

> 把这个聊天窗口的文件整理到桌面，项目名叫 doudizhu

它会自动判断：工作区里还有文件，就先搬；已经搬空了，就只补启动器。

做完后是这样：

```
~/Desktop/
├── agent/                          ← 所有项目都在这里
│   └── doudizhu/
│       ├── index.html              ← 你的网页
│       ├── 其它依赖文件...
│       ├── README.md               ← 给自己的说明书
│       ├── manifest.json           ← 出生记录
│       └── _启动器/
│           ├── doudizhu.command    ← Mac 用
│           ├── doudizhu.bat        ← Windows 用
│           └── doudizhu.sh         ← Linux 用
└── command/
    └── doudizhu.command            ← 双击这个打开项目
```

桌面上不再散落"打开XX"这种入口。所有启动器集中收在 `command/` 里，文件名就是项目名。

**`command/` 里那个可以删**，它只是转发到项目里的启动器。项目文件夹拷到别的电脑，用里面的 `_启动器` 照样开。

---

## 二点五、为什么不能直接双击 HTML

浏览器在 `file://` 模式下会拦掉两类东西：ES Module（现代网页的模块化代码）和外部 CSS。双击 HTML 十有八九白屏。

启动器的做法是：在你电脑上起一个临时的小服务器（只用 Python 自带功能，不装任何东西），然后用浏览器打开 `http://127.0.0.1:8095/`。这个地址浏览器一视同仁，什么都能加载。关掉启动器窗口，服务器就停了。

---

## 三、搬到别的电脑

整个 `agent/doudizhu/` 文件夹拷过去就行。里面三套启动器，用哪个系统就双击哪个：

| 系统 | 文件 | 前提 |
|---|---|---|
| macOS | `_启动器/doudizhu.command` | 有 Python 3（macOS 自带或 Homebrew） |
| Windows | `_启动器/doudizhu.bat` | 装了 Python 3，安装时勾 "Add Python to PATH" |
| Linux | `_启动器/doudizhu.sh` | 有 Python 3，可能要 `chmod +x doudizhu.sh` |

启动器按**脚本自己的位置**找文件。你把文件夹挪到 D 盘、U 盘、另一个人的电脑，都能开。它不认桌面路径。

---

## 四、文件夹里那两个多出来的文件

**README.md**：给未来的你看的。忘了怎么打开、为什么不能双击网页，翻它。

**manifest.json**：出生记录。记着这个作品是从哪个会话搬出来的、什么时候搬的、入口文件叫什么、当时有多少文件。想倒查来源时看它。

---

## 五、会话那头的路标（默认不写）

归档后原会话的结果区是空的。如果你想在会话里留个提示，加 `--with-signpost`，工作区会多一个 `已归档.md`，写明作品去了哪。

默认不写——它会在结果区占一个文件位，多数时候用不上。想要再开。

---

## 六、agent 用的命令（人一般不用碰）

归档 + 生成启动器：

```bash
python3 ~/.workbuddy/skills/agent对话框整理skill/scripts/organize.py \
  --workspace "<聊天工作区目录>" \
  --name "doudizhu" \
  --apply
```

不加 `--apply` 是演练，只打印计划不动文件。

只在已有文件夹上补启动器（工作区已空时）：

```bash
python3 ~/.workbuddy/skills/agent对话框整理skill/scripts/organize.py \
  --name "doudizhu" --apply
```

常用开关：

| 参数 | 作用 |
|---|---|
| `--html index.html` | 指定入口页面，默认 `index.html` |
| `--no-desktop-launcher` | 不在 `command/` 放转发入口，只用项目内的启动器 |
| `--with-signpost` | 在会话工作区写 `已归档.md` 路标 |
| `--platform windows` | 强制生成某个平台的命令入口 |
| `--with-html` | 额外生成一份可以发给别人的单文件 HTML |
| `--force` | 覆盖已有的启动器/README/manifest |

验证能不能跑：

```bash
python3 -m http.server 8099 --bind 127.0.0.1 --directory "<项目文件夹>" &
node ~/.workbuddy/skills/agent对话框整理skill/scripts/verify.cjs \
  "http://127.0.0.1:8099/index.html"
```

验证脚本**不需要装任何东西**：有 Node 就能跑基础检查（页面能否打开、资源有没有 404、控制台有没有报错）。机器上恰好有 Chrome 和 Playwright 的话，会额外截图并检查画面渲染。

---

## 七、坏了怎么修

**双击启动器白屏**

先看出生记录，十秒定位：

```bash
grep '"entry"' ~/Desktop/agent/项目名/manifest.json
```

- 显示 `"entry": "index.html"`——不是套娃，是资源 404。浏览器按 F12 → Network，红色那条就是缺的文件。
- 显示 `"entry": "项目名/index.html"`——套娃了，HTML 被记录在里层，它引用的资源跑去根层找，全部 404。

确认套娃再看一眼结构：

```bash
find ~/Desktop/agent/项目名 -maxdepth 3 -name 'index.html'
```

根层和里层各冒出一个，就是它。

**清掉套娃那一层**

```bash
# 先看清楚内层有什么，别盲搬
ls -la ~/Desktop/agent/项目名/项目名/

# 内层内容提到根层
mv ~/Desktop/agent/项目名/项目名/* ~/Desktop/agent/项目名/

# 空壳进废纸篓，不直接删
mv ~/Desktop/agent/项目名/项目名 ~/.Trash/

# 重算入口（工作区已空，只补启动器）
python3 ~/.workbuddy/skills/agent对话框整理skill/scripts/organize.py \
  --name "项目名" --apply --force
```

最后再 `grep '"entry"'`，变成 `"index.html"` 就修好了。内层有隐藏文件时 `mv *` 带不走，补一条 `mv .../项目名/.[!.]* .../项目名/`。

**归档后工作区还剩东西**

脚本会报错并列出残留名字，没有偷偷丢文件。要就挪进同名目录一起归档，不要就先移出工作区——别在工作区里直接删。

**新脚本还会套娃吗**

不会。同名目录一律当作品根，不管旁边还有几个产出。真遇上了，按上面三步收拾。

---

## 八、它的底线

- 不删你的任何文件。目标位置有同名东西会先报错停下，不覆盖。
- 不碰 `.workbuddy`——那是工作区记忆，不是产物。
- 搬完会数文件数量和总大小，对不上会报警。
- 验证不通过不会交付。
