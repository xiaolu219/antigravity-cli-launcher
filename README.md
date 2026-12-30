# 🚀 Antigravity CLI 快捷面板（全平台通用版）

> 喜欢图形化界面、不想天天背命令和切目录，又想吃透 **Antigravity CLI (`agy`)** 更新极快 + **`--hub` 网页工作台** 的红利？  
> 这是一个 **零第三方依赖、纯本地运行、Windows / macOS / Linux 三端通用** 的图形化快捷启动面板，安装即用。

![界面预览](docs/preview.png)

---

## ✨ 核心亮点

- **🖥️ 全平台开箱即用**：完整支持 **Windows 10/11**、**macOS（Intel / Apple Silicon）** 和 **Linux**，自动适配系统目录、终端、文件选择器与快捷键（`Ctrl` / `⌘ Cmd`）。
- **🌐 Web 工作台（`--hub`）多开防冲突**：实时检测 `4400~4405` 端口状态，忙时自动顺延到空闲端口，支持多项目同时开多个 Web 工作台；支持 **`--add-dir`** 挂载多个目录跨项目协同。
- **⚡ 一键高频预设 + 报错快查**：内置 5 个只读安全常用任务（审查 Git 改动查 Bug、生成中文 Commit、速览项目结构、电脑性能体检、排查端口占用），支持按「全部 / 代码开发 / 电脑维护 / 自定义」分类，随时增删专属按钮，不污染桌面端/Web 工作台对话列表。
- **💾 控制台实时流式输出 + 一键导出 Markdown**：支持 Markdown 渲染、原文切换、一键复制、以及调用原生保存窗口导出 `.md` 报告。
- **🎨 护眼暗黑/浅色主题 + 内置速查指南**：主题偏好自动持久化；右上角自带「💡 速查指南」弹窗（模型选择 / 4 档权限 / Web 工作台技巧 / 高频命令）。
- **🎁 附赠全局中文 & Codex 风格汇报规则**：安装时可选一键写入 `templates/GEMINI.md`（简体中文默认回复 + “动手前一句话说明、执行中遇卡点及时同步”），并自动将 CLI 默认模型对齐到 `Orchestrator (Neon)`。

---

## 📦 3 种安装方式（挑最顺手的一种）

### 方式一：给已经在用 Antigravity 的朋友（最懒）
直接把本仓库链接丢给你的 Antigravity：

`https://github.com/xiaolu219/antigravity-cli-launcher`

并说一句：

> 帮我把这个仓库下载并安装到我电脑上，按当前系统（Windows / macOS / Linux）完成配置并打开面板。

### 方式二：小白解压双击安装（无需懂 Git / 无需装依赖）
1. 下载本仓库 ZIP（或 `Code → Download ZIP`）并解压到任意目录。
2. 按你的系统操作：
   - **Windows**：双击 **`一键安装_Windows.bat`**  
     *(自动检测/安装 Python 与 `agy` CLI、在桌面生成快捷方式、添加资源管理器右键菜单「在此处用 Antigravity CLI 打开」)*
   - **macOS**：双击 **`一键安装_macOS.command`**  
     *(若系统提示“无法打开”，请右键该文件 →「打开」，或终端执行 `bash install.sh`；自动在桌面生成可双击的 `Antigravity CLI 快捷面板.app`)*
   - **Linux**：在解压目录终端执行 `bash install.sh`  
     *(自动生成桌面图标、应用菜单入口与 `agy-panel` 命令)*

### 方式三：极客一行命令（复制即装，免懂 Git）

- **Windows (PowerShell)**：
  ```powershell
  irm https://raw.githubusercontent.com/xiaolu219/antigravity-cli-launcher/main/install.ps1 | iex
  ```
- **macOS / Linux**：
  ```bash
  curl -fsSL https://raw.githubusercontent.com/xiaolu219/antigravity-cli-launcher/main/install.sh | bash
  ```

> **无损升级**：以后面板更新了，重新跑一遍安装脚本即可——**你自定义的按钮、常用目录和主题偏好（`presets.json`）会自动保留**。

---

## 🛠️ 卸载方式

- **Windows**：双击 **`一键卸载_Windows.bat`**（或运行 `uninstall.ps1`）
- **macOS / Linux**：终端运行 `bash uninstall.sh`

*(卸载默认保留你的 `presets.json` 与 `agy` CLI 本体，安全不误删。)*

---

## 🔒 隐私与安全说明

- **100% 本地运行**：后台服务仅监听 `127.0.0.1:18440`，所有 `/api/*` 接口均强制校验 `Host` 与 `Origin`（防止跨站请求伪造）。
- **零联网上报、零遥测、零第三方 Python 包**：仅使用 Python 3 标准库。
- **不收集账号或凭证**：直接复用你本机官方 `agy` CLI 的登录态与配置。

---

## 📄 开源协议

基于 [MIT License](LICENSE) 开源，欢迎 Fork、魔改与分享给身边的小伙伴。
