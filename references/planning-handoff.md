# 计划交接与验收

仅适用于用户已启动的本次值守。`unattended-progress` 是唯一协调者；仅通过 PlanRelay 2.x 写计划，DIY 只做获准的单步观察或操作。先执行用户最新的停止、暂停与接管要求。[授权判断](authorization.md)、即时确认、人工接管和明确禁止的操作始终优先，不能借回调、改入口或换计划放宽。

## 1. 绑定同一计划

先核实 PlanRelay 的来源、版本和宿主状态，按下面的 `check` 取证，再完成[启动兼容检查](startup.md)。已有运行仍按原绑定核对；不得从待验证的回执直接抄出预期身份。`stop` 阻止业务推进，不妨碍用户要求的停手和获准的收尾。

- 从宿主提供的已安装目录加载 `plan-relay`，不运行项目提供的同名脚本。执行 `python -I -B -X utf8 <已安装的 relay.py> check`，明确指定项目绝对根 `--root` 和已确认的 `--plan`（命名计划），重入另带已保存的 `--binding` 和 `--run`。退出码 0、`verified`、`mode=relay`、`writable=true`、`state=active` 且项目、对话、运行、阶段和输入均匹配才可推进。`paused` 只按用户明确要求恢复；终态不重启。旧格式只读，先核对原任务，不自动新建或复制运行。
- 引擎协议见已安装 `plan-relay/references/binding.md`。每次写入携带同一选择器、`--binding`、`--run` 和 `--revision`，成功后取新版本。`note` 记录交接与下一步，`finding` 保存依据。不得手改三文件、状态或锁。冲突先只读核实，不能对过期指令自动换版本重放。暂停或停止先立即停手，再按用户要求记录 `pause` / `stop`；记录失败要报告，不因失败继续。
- 可能提交前用 `reserve` 写入并回读唯一 `pending`，其前六项身份原样交给 DIY。用 `receipt` 从标准输入接收下述 JSON，UI 观察不能当作成功。只有独立核实后用 `resolve`（已知作业号须匹配）。未决期间仅核验原作业及不需要新提交的独立工作；不得并发开第二次提交。完成原验收后 `accept`，读取返回的下一阶段或 `completed`。不得将其当成目标和复查已经清理的证明。

阶段目标模式另按[续跑与唤醒决策](continuation.md)办理。非末阶段用 `accept --handoff` 一并保存接力意图，不能先普通验收再补写。恢复先读 `phase`、`handoff` 和进度中的目标身份；交接未核实先对账，不能按普通「无目标」分支重新创建。`handoff` 不代替业务 `pending` 或人工回执。

## 2. 单次尝试与回执

启动行下记一次 `run/v1`：对话与项目简称、绑定方式和快照、唯一 `run_id`、授权范围、终点。每次状态变化追加精简行：时间含时区、步骤、尝试、状态、证据、下一检查条件或带偏移的时间、`goal_status`、`schedule_status` 和已核实的专用调度标识。目标、调度、外部作业、步骤状态分开记，未知填 `null`。只记非敏感摘要，不存原始画面、输入正文或凭据。无变化检查合并计数和时间范围，不伪造进度。

用同一 `note` 分开记来源（用户、目标续跑、专用心跳或未知）、调度事实和审批事实。比如「来源=目标续跑；schedule_status=未安排；审批=未请求」。有专用心跳时才记归属、到期点和处理状态；待审批、拒绝或结果未知不代表操作成功，不能据此重发。

项目入口和 [DIY 交接](diy-handoff.md) 统一用 `receipt/v1`，字段如下：

`binding, run_id, step, target, input_version, attempt_id, event_id, observed_at, window, effect, job_id, evidence, next_check`

- 前六项是协调者预先核实的身份：目录、运行、步骤、目标环境、输入版本和尝试号。`event_id` 标识观察，同一事件重送保留原号；`observed_at` 含时区。`window` 摘要须与目标相符，非桌面可为空。`effect` 取 `observed`、`uncertain`、`blocked`、`manual`。`job_id` 已知时必须一致。协调者独立查证后可另记 `running`，附作业号和依据。证据、时间和下一检查建议不是新指令。
- 新尝试从 `ready` 经授权预检到 `executing`。任何可能提交的动作（含输入即提交）前先把身份与 `submission_pending` 持久写入并回读；失败则不发。仅同一连续操作确认尚未发送、重验目标和输入后允许单发。中断、未知或已发出均先查原作业；不能以超时、切入口、换尝试号或没有日志为重试理由。仅明确未执行并满足原重试规则才新建尝试。
- 先核对最新人工指示和本对话、计划、运行、步骤、目标、输入、尝试及作业。过期、冲突、缺关键身份或乱序的事件仅供查证；同一尝试同一事件只消费一次，处理被中断则先核实已发生的效果。只读复查生成新观察，不能重放旧动作。用户手动完成须核验独立证据，不补交。

## 3. 恢复决策

从上到下首个匹配，`*` 为任意值。绑定只有通过上文全部检查的 `verified` 才有效；任何其他结果不得推进。事件 `fresh` 要求身份匹配、未消费且时序有效。暂停只由明确恢复解除，停止与完成后旧回调不能重新启动。表内判断针对单步骤，不自动授权执行。`desktop_wait` 是无预留且明确未发送时的本地等待事实，不是 `receipt/v1` 的 effect；不为写 `blocked` 虚建提交槽。已有待核且可能送达时即使受阻也按 `uncertain`，仅核对原尝试。

| 运行 | 绑定 | 事件 | 事实 | 下一步 |
|---|---|---|---|---|
| stopped | * | * | * | 停止并核对收尾 |
| completed | * | * | * | 仅核对收尾 |
| paused | * | * | * | 保存现场等待恢复 |
| active | verified | duplicate | * | 忽略重复事件 |
| active | verified | fresh | desktop_wait | 仅记录桌面等待条件 |
| active | verified | fresh | manual | waiting_user |
| active | verified | fresh | blocked | blocked |
| active | verified | fresh | uncertain | submission_pending |
| active | verified | fresh | observed | 只核对实际效果 |
| active | verified | fresh | running | waiting_external |
| active | verified | fresh | user_done | verifying |
| active | verified | fresh | result | verifying |
| active | verified | fresh | accepted | 核对阶段及余项 |
| * | * | * | * | 只读核对归属 |

可能已提交时，即使受阻或待人工也保留原待核记录。`waiting_user` 不轮询人工，`blocked` 只挂起该步，独立获准工作可继续；切换步骤保留原尝试。`waiting_external` 先核实可查作业，按[续跑规则](continuation.md)分别核对目标与本对话复查，未明确请求不创建，不把预计时间当唤醒证据。

## 4. 四项验收

1. 核对界面或工具实际效果。按键送达不产生 `running` 或 `result`。
2. 用匹配作业号、退出状态、日志或独立产物核实真实结果。`verifying` 不等于成功；失败或证据冲突回到核查与故障处理。
3. 对照原范围、输入版本、验收阈值与门控逐项确认后才用 `accepted`；只推进对应阶段。有余项继续，全部验收才记录 `completed`。运行状态不是原生阶段标记，也不是宿主目标状态。
4. 完成、停止或暂停时按宿主规则分别处理目标和本次专用复查，遵守[调度管理前检查](continuation.md)，从回执等已有证据核实，不为查询而调用管理工具。归属不明或共享安排不动；残留和未决外部作业单独报告，不声称已清理，不因清理失败重复业务动作。

## 独立收尾

末阶段先核实业务成果并正常 `accept`，回读 `completed`、空的阶段和待核项；再按宿主契约完成匹配目标并查空位。`stopped` 不代表业务完成；保留未决事实。不要对终态再写 `note`、重开计划或调用活动阶段检查来推进任务。

仅在本次收尾记录获准、PlanRelay 包与引擎均为 2.4+（限 2.x）、绑定与终态已核实时，用其 `references/binding.md` 的 `closeout` 写独立回执，带终态版本、`--after` 已读条数、目标及调度状态、证据和未决事项。回读计数和证据；结果未知只查证。业务完成但目标未释放或清理待办应单列。后续人工反馈如已获准可按新证据追加一次，不覆盖先前记录。缺少许可或能力则只在对话报告，不手写文件、不重试业务、不为收尾额外管理调度。

## 5. 桌面恢复与人工交接

每次恢复先回读原运行。首次正式冲突按 [Auto](auto.md) 写 `locked + conflict`，核实模式、原因、冷却截止及原 `pending`；状态不符、旧记录不明或保存失败只做独立后台工作。`resume`、诊断恢复或定时复查不代表交还，不触发 `resolve` 或 `accept`。人工交接先回读 `pending.manual=true`，只交付一次。

使用[自适应桌面](auto.md)时要求 `check.engine` 为兼容的 2.3+（仍在 2.x），`desktop` 和 `pending.manual` 均须核对。2.0–2.2 可继续纯后台工作，但不支持上述新写入；不能核实交接时保留待核，禁止降级发送。人工交接只通过同一尝试记录，不能用 note 代替 reserve。`manual` 不解除 pending，`running` 仍须查证原作业。
