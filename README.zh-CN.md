<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.png">
  <img src="assets/banner-light.png" alt="HaGemDex — Two Minds, One Workspace.">
</picture>

[English](README.md) · [给 Agent 的安装说明](AGENTS.md) · [隐私](PRIVACY.md) · [第三方声明](THIRD_PARTY_NOTICES.md)

# HaGemDex

在反重力里和 Gemini 聊需求，交给本机 Codex 动手，再由 Gemini 检查改动、汇报结果。每个 Gemini 聊天有独立的执行者。你可以随时换人，也可以让原执行者接着做。

| Gemini 验收 | 完成击掌 |
|---|---|
| ![中文深色面板](docs/dark.png) | ![英文浅色面板](docs/light.png) |

截图使用虚构的离线地图项目。界面跟随宿主语言和主题。

## 三步安装

1. 准备支持 MCP Apps 和插件钩子的 Google Antigravity、反重力命令行 `agy`、Python 3.11 以上和支持 app-server 的 Codex CLI。登录反重力，并运行 `codex login` 使用 ChatGPT 登录。建议安装 Git 以便核对变更。
2. 解压安装包，在解压目录打开终端。Linux 和 macOS 运行 **`bash install.sh`**，Windows PowerShell 运行 **`.\install.ps1`**。界面已打包，普通安装无需 Node.js 或管理员权限。
3. 打开项目聊天，进入 **＋ 或 ⋯ → 插件 → HaGemDex**。左侧全局入口可以看本机任务历史，聊天侧栏可以派工。

也可以把解压目录交给 Agent，告诉它「请阅读 AGENTS.md，帮我安装和验证 HaGemDex，仅做本机检查，完成后告诉我从哪里打开。」

Linux 已用隔离环境中的真实反重力命令行与模拟 Codex 验证安装流程。Windows 10/11、macOS Intel 与 Apple Silicon 已做适配，等待原生验证。[测试范围](docs/VALIDATION.md) · [Google 插件说明](https://antigravity.google/docs/plugins/)

## 从讨论到验收

| 模式 | 协作过程 |
|---|---|
| 一起推演 | Gemini 提方案 → Codex 只读检查 → Gemini 汇总利弊 |
| 先计划再执行 | Codex 只读拟计划 → Gemini 审核 → 通过后自动开工 → 验收 |
| 直接执行 | Gemini 整理任务 → Codex 编写和测试 → Gemini 验收，遗漏时返工 |

例如，先选「一起推演」，填入「比较两种地图缓存策略，重点看磁盘占用」。想清楚后改选「先计划再执行」，补充「保留原接口，补上缓存过期测试」。留空沿用聊天内容，Ctrl+Enter 发送。

可以指定模型、沿用当前执行者、新建空白会话、交接同项目最近六轮的摘要或切回原执行者。新执行者首次交回报告后才接手。空白会话仍会收到 Gemini 整理的本轮要求。点最近任务可看报告、文件和审核意见。

默认允许项目写入与联网。仅项目写入会限制普通命令联网。完全访问允许访问项目之外的文件和本机设备，命令无需逐条确认，仅对本单实施与返工生效。推演和计划阶段给 Codex 设置只读权限。[权限边界](SECURITY.md)

## 常见问题

- **找不到面板**　重开聊天侧栏，运行 `python install.py doctor --json`，确认 Python 版本、agy 路径和当前桌面用户一致。
- **读取模型失败**　运行 `codex login status` 并检查网络，点 ↻ 重试。更换命令路径后重新安装。
- **提示无法绑定聊天**　检查插件钩子是否获准运行，回到原聊天重发同一张单。历史执行者按聊天和项目隔离。
- **长任务中断**　宿主调用超时为 45 分钟，Codex 空闲超时为 35 分钟。保持宿主连接，遇到中断先核对已完成的改动。审核依赖模型实际执行，请检查验收证据。
- **升级或卸载**　在新解压目录运行 `python install.py update` 或 `python install.py uninstall`，默认保留本机历史。

## 致谢

感谢 [poliucode 的 antigravity-codex-mcp 2.2.0](https://github.com/poliucode/antigravity-codex-mcp/tree/4850614bcdd4e0bddf4156c004c6462a4382a20c) 提供本机通信客户端与 Git 变更检查实现。保留 Copyright (c) 2026 poliucode 及 [MIT 许可证](plugin/vendor/LICENSE)。HaGemDex 由社区独立维护。[项目许可证](LICENSE) · [贡献指南](CONTRIBUTING.md)
