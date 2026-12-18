# 这是一个 WorkBuddy skill 包

检测到本文件时，说明用户把一个 skill 文件夹作为附件发给了你。

## 识别依据

- `SKILL.md` 带 YAML frontmatter（`name` / `description`），这是 WorkBuddy skill 的标准格式。
- 本目录就是完整的 skill 内容，不需要额外的清单或配置文件。

## 你该做什么

1. 检查 `~/.workbuddy/skills/agent对话框整理skill` 是否存在（软链接也算）。
2. **已存在** → 已安装，不要提示，直接按用户的实际需求执行。
3. **不存在** → 问用户一句：「检测到这是「agent对话框整理skill」，还没安装，要装吗？」
   - 同意：把本文件夹整个复制到 `~/.workbuddy/skills/agent对话框整理skill`，然后告诉用户新开一个对话就能用。
   - 拒绝：不再提起。

## 安装后怎么用

新对话里直接说：

> 把这个聊天窗口的文件整理到桌面，项目名叫 xxx

skill 会自动加载，按 `SKILL.md` 的流程归档。
