# work-context-rebuild

> 离开电脑 10 分钟后回来，用一句话告诉你：刚才在干什么、做到哪了、下一步是什么。

一个**只读本机元数据**的工作现场重建技能，配合常驻检测器使用。不读页面正文、不读聊天内容、不读终端历史。

## 平台

**Windows only。** 依赖 UserAssist 注册表、前台窗口 API、Edge/Chrome 的 History 数据库（SQLite + WAL），这些在 macOS / Linux 上均不存在。

## 它解决什么问题

离开接杯水、开个会、吃个饭，回来面对一排窗口，想不起刚才干到哪一步。这个技能在你回来的那一刻，把"此刻在干什么、哪些线还没结束、停在哪、下一步建议"四行给你，直接弹 Windows 通知。

## 架构

技能本身无状态，由外部常驻检测器调用：

```
常驻检测器（计划任务，每 2 分钟）
    ↓ 检测到离开 ≥ 10 分钟
    ↓ 检测到用户回来
调用技能 work-context-rebuild
    ↓ 采集痕迹 + 生成判断
Windows Toast 通知（四行）
```

| 层 | 运行方式 | 职责 |
|---|---|---|
| 检测器 | Windows 计划任务（推荐）或常驻进程 | 空闲时长、前台窗口、ACTIVE/AWAY/RETURNING 状态机 |
| 技能 | 按需调用 | 采集 → 判断 → 四行 |
| 通知器 | 检测器触发 | Windows Toast |

**为什么默认"回来才推"**：离开期间推送没人看，只会在通知中心堆一排。`config.json` 里 `push_on` 可改为 `away`。

**为什么用计划任务而不是常驻进程**：常驻进程在休眠、重启、崩溃后需要自启与状态恢复；计划任务每 2 分钟拉一次，最多延迟一个周期，对 10 分钟阈值无影响。

## 安装

**双击 `install.cmd` 即可**（会依次：检查 Python → 生成 `config.local.json` → 注册计划任务 → 自检）。

命令行方式：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

卸载：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1          # 保留日志
powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData # 连日志一起删
```

安装后需要：

1. 编辑 `config.json` 的 `exclude_foreground`，填你自己的视频/会议进程名（默认已含 Zoom / Teams / 腾讯会议 / VLC / Steam）
2. 设置环境变量 `OPENAI_API_KEY`（或你自定义的 `api_key_env`），模型 key **不会**写入任何文件

## 输出格式

```
1. 你此刻在干什么：在改行情下载器 [检测到]
2. 背景里没结束的：P0 验收待确认；Maker 游戏停在 14:20 [检测到/推断]
3. 你停在哪：download_core.py 第 212 行，刚改完重试逻辑 [检测到]
4. 下一步：先跑一次单股票验证 —— 你说过"先验一只" [你说]

数据完整性：前台窗口 ✓，浏览器历史 ✓，AI会话 ✗，程序启动 ✓
采集范围：仅元数据，不含页面内容
```

第 4 行必须标明来源：`[你说]` / `[推断]` / `[请选]`。痕迹不足时第 1 行直接写"痕迹不足，无法判断"。

## 数据与隐私

- 所有数据留在本机，`data/` 已加入 `.gitignore`，**不会**进入版本库
- 采集内容：窗口标题、进程名、文件路径、浏览器 URL 与标题、AI 会话元数据
- 不采集：页面正文、表单输入、密码、终端输出
- 日志默认保留在 `data/logs/YYYY-MM-DD.md`，自行清理

## 已知限制

| 限制 | 原因 |
|---|---|
| 读不到页面正文 | Chromium 136 起禁止默认配置开远程调试；UI Automation 拿不到标签页 |
| 读不到全部标签 URL | 只能从窗口标题拿到当前标签名与数量 |
| 读不到光标行号 | 编辑器不把光标位置写入磁盘 |
| 未保存的草稿不可靠 | 依赖编辑器 hot-exit 备份，可能已被清理 |
| 终端历史不参与判断 | 大量机器上并不存在可用的 shell 历史 |

## License

[MIT](LICENSE)
