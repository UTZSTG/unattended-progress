# unattended-progress · 无人值守推进

`unattended-progress` 是一个 Codex 技能，用于在当前对话中按项目计划继续处理已授权的任务。它会核对任务状态、读取日志和回执、处理可自行解决的报错，并把进度写回项目计划。适用于需要运行、等待、验收，再继续下一步的项目。

## 安装

1. 按 [planning-with-files 的说明](https://github.com/OthmanAdi/planning-with-files)安装这个必需依赖。
2. 将本仓库克隆到 Codex 的用户技能目录。使用默认目录时，macOS、Linux 或 Git Bash 可运行：

   ```bash
   git clone https://github.com/UTZSTG/unattended-progress.git ~/.codex/skills/unattended-progress
   ```

   Windows PowerShell 可运行：

   ```powershell
   git clone https://github.com/UTZSTG/unattended-progress.git "$env:USERPROFILE/.codex/skills/unattended-progress"
   ```

   若使用自定义 `CODEX_HOME`，将目标改为该目录下的 `skills/unattended-progress`。如果目标目录已有技能，请先核对现有内容，不要直接覆盖。
3. 在 Codex 中打开目标项目。若当前对话尚未识别技能，可在新对话中调用，或提供本地 `SKILL.md` 的绝对路径。

## 使用

明确指定任务和结束条件，例如：

```text
$unattended-progress 启动。按当前项目计划推进：运行已有的验证脚本，
读取日志和退出码，汇总结果后结束。仅允许写入项目的结果和计划文件。
```

如果需要参考项目专用流程，可在请求中指定已安装的技能或项目文档路径。未指定时，技能按当前项目规则和已验证、已授权的入口推进。说「暂停」会保存进度并等待恢复；说「停止无人值守」会停止新的操作，已提交的后台任务需另行指示才会中止。

## 运行时会做什么

- **绑定计划。** 使用 `planning-with-files` 读取和维护 `task_plan.md`、`progress.md` 与 `findings.md`。若必需依赖无法加载，会给出安装地址并询问是否安装或修复，确认可用后才启动或恢复。
- **自行接续。** 启动后默认尝试启用当前对话可用的续跑机制。接续前先核对任务、进程和回执，避免重复提交。宿主不支持自动唤醒时，会记录恢复点并如实说明。
- **每个检查点继续推进。** 核验、记录后，立即执行下一项已授权且可做的工作。阶段汇报后继续执行；只剩等待时，记录下次检查的条件，并核实当前对话是否真的会恢复。
- **核对结果。** 优先从日志、退出码或回执确认状态。仅在需要时通过获准的桌面工具操作窗口。Windows 截图需要回退时，可选用 [snipaste-screenshot-fallback](https://github.com/UTZSTG/snipaste-screenshot-fallback)；若未安装，会建议安装，并继续能独立开展的工作。
- **首次回复时汇报。** 收到你启动后的第一条人工消息时，说明运行期间完成了什么、改了哪些文件、遇到什么问题，以及哪些工作仍在进行。

技能遵循当前项目规则、宿主工具和用户授权。安装或调用技能不会额外授予删除、发布或访问权限。外部进程仍在运行，也不意味着 Codex 正在后台监控。

完整规则见 [SKILL.md](SKILL.md)。
