# DaVinci 显式信号映射只读接入

`audit-signal-mappings` 消费 AUTOSAR 4 ARXML 中显式的 `SENDER-RECEIVER-TO-SIGNAL-MAPPING`。输入可以是 Developer 导出的 ECUProject ARXML，再加上定义数据元素的 PortInterface ARXML。每份输入记录路径、字节数和 SHA-256；每条映射输出端口、数据元素、SystemSignal 的完整引用、由端口类型确定的 Rx/Tx 和未解析引用。零映射及悬空引用返回 `attention-required`（退出码 2）。

```sh
workbench audit-signal-mappings --source exported-ecu-project.arxml \
  --source port-interfaces.arxml --output mapping-audit.json
```

这项检查证明输入文件内的三类对象引用可解析，并不证明 COM/PduR/CanIf 配置、DBC 导入、任务映射、CFG 生成或 CAN 总线运行。供应商 CFG 的原生校验结果应单独保存，与本报告并列审查。运行时只读，不调用商业工具或修改工程；工具导出应先在隔离副本上完成。公开回归使用合成 ARXML，不包含本地商业工程和 SIP。

CFG 原生 XML 报告现在可由 `inspect-cfg-validation` 读取，核对声明计数与实际条目，输出按 ID/来源聚合的严重度、各 generator 状态与输入 SHA-256。`verify-cfg-validation` 重新读取源文件并验证摘要；报告依赖本地源文件，不是可脱离商业输入迁移的证据胶囊。XML 不含工具版本时，版本须由实际执行记录单独提供。

CFG 5.18.37 SP1 的原生 XML 也会报告 `WARNING` 和 `FATAL_ERROR`。Workbench 保留原生状态。零 fatal、零 error 的 `WARNING` 摘要为 `passed`，警告及数量仍在报告中。若原生状态为 `ERROR` 或 `FATAL_ERROR`，或任一 generator 为 `FAILED`，摘要为 `attention-required`。是否执行了显式生成由运行命令、退出码和产物共同证明。

```sh
workbench inspect-cfg-validation validation.xml --output cfg-summary.json
workbench verify-cfg-validation cfg-summary.json
```

### 从原生结果定位到工程文件

```sh
workbench locate-cfg-findings --project snapshot/demo.dpa --report validation.xml \
  --log validation.log --output validation-findings.json
workbench verify-cfg-findings validation-findings.json
```

`cfg-finding-locations-0.1` 支持日志中按 `--project <DPA> --validate --reportFile <XML> --logfile <LOG>` 顺序记录的命令，也支持同位置的 `--generate`。用运行时的文件路径复验，WSL 下会将 `/mnt/d/…` 转换成 Windows 路径核对。版本、包 ID、执行操作和路径必须与输入相符。输出写在工程目录外。原生结果需处理时定位命令退出 2，输入不匹配退出 1。复验命令退出 0 表示报告可以重建，原生结论另见 `cfg_status`。

- `findings` 和 `warnings` 分列错误（含 fatal）和警告。用类型、完整对象路径和定义引用匹配选中的 ECUC 模块、容器和唯一的零号参数或引用。每条记录为 `located`、`partial` 或 `unresolved`。缺失、重复或证据不足时保留空来源。
- `project_identity` 保存 DPA 声明，`mcal.resources` 和 `mcal.peripheral_clocks` 保留实际选中的资源参数和外设时钟容器，含条件标记和来源。按 `setting` 分组核对时钟数量。实物封装、加载的插件和原生执行时的输入内容仍需独立证据。
- 复验重新读取日志、原生报告、DPA 与拆分文件并核对完整结果。原生工具使用相同路径多次运行时，应另外保存运行前哈希、退出码及每次的原始产物。

统一能力评估入口消费四份已经产生的报告，并在组合前各自复验原始输入或快照。输出保留每层结论与报告 SHA-256；CAN 总线层固定 `unassessed`，直到另有实际运行证据接入。它不会因为 Developer 映射闭合或 ECUC 路径存在就推断 CFG 可生成。

```sh
workbench assess-davinci-workflow --mapping mapping-audit.json \
  --cfg cfg-summary.json --communication ecuc-communication.json \
  --review ecuc-review.json --output workflow-assessment.json
workbench verify-davinci-workflow workflow-assessment.json
```

| 能力层 | 目前可验证的对象 | 本地隔离工程结果 |
|---|---|---|
| Developer 显式映射 | 端口、数据元素、SystemSignal 完整引用 | 2/2 resolved |
| ECUC 通信 | 配置范围内的通信对象路径 | 73 条，resolved-in-scope |
| ECUC 工程审查 | 应用、任务及结构发现 | 102 项发现，attention-required |
| CFG 原生校验 | 严重度计数与 generation 状态 | 25 errors，generation ERROR |
| CAN 总线/ECU | 实际收发和运行效果 | unassessed |

### 跨工具变更

`cross-tool-trace-0.2` 记录 DPA 声明、ECUC 来源哈希、通信状态和所有候选路径。即使只有一个候选能走到 CanIf，存在多个 ComSignal 时仍标记歧义。`cross-tool-impact-0.2` 拒绝比较不同的工具版本、衍生型号、编译器、目标类型或 SIP ID 声明。相同或缺失的声明无法证明两个安装包字节一致。两侧没有可见变化但任一侧未完整解析时，结果为 `attention-required`。0.1 旧报告仍可按原契约重放，跨版本比较需先重建两侧。

跨工具追踪使用 Developer 已核对的 SystemSignal 映射、System ARXML 的 `I-SIGNAL` 与 `I-SIGNAL-TO-I-PDU-MAPPING`、ECUC `ComSystemTemplateSystemSignalRef` 的完整引用，再接现有 COM/PduR/CanIf 路径。候选必须唯一且方向一致才标记 `resolved`；缺引用、多候选、方向冲突和 ECUC 局部路径分别保留原因。它不会按短名或字串相似度配对。两版追踪按端口与数据元素身份比较，报告 SystemSignal、COM、路由和 CanIf 的实际字段变化；追踪与比较都可从原输入重算复验。

```sh
workbench trace-cross-tool --mapping mapping-audit.json --system communication.arxml \
  --project project.dpa --output cross-tool-trace.json
workbench verify-cross-tool cross-tool-trace.json
workbench compare-cross-tool before.json after.json --output cross-tool-impact.json
workbench verify-cross-tool-impact cross-tool-impact.json
```

本地隔离工程的 1 条 Rx、1 条 Tx 跨工具链均为 `resolved-in-scope`，只证明这些显式引用与方向在输入范围内闭合。CFG 原生校验仍有 25 个错误，生成与 CAN 实测未通过本项证明。公开回归从两个结构不同的合成 ECUC 项目构造 Developer/System 输入，覆盖正常链、断引用、方向冲突和 SystemSignal 变化。

跨工具变更到验收项使用显式绑定表。每条绑定含 Developer 端口、数据元素、已解析的 ECUC ComSignal 完整路径和已有项目报告中的验收 ID；平台核验 ComSignal 来自变更前或后的已解析追踪，验收 ID 存在，且其上一轮 evidence 文件的哈希、JSON 指针与记录的 actual 值一致。受影响项输出 `rerun_required=true` 和 `previous_status`，不把上一轮通过解释为变更后通过。无绑定的变化保留为 `unbound`。绑定由工程人员声明，关系语义仍需审阅。

```json
{"schema_version":"cross-tool-acceptance-bindings-0.1","project_name":"Demo acceptance","links":[{"port":"/Components/Node/Out","data_element":"/Interfaces/State/Ready","com_signal":"/Demo/Com/ValueA","acceptance_ids":["TX_VECTOR"]}]}
```

```sh
workbench assess-cross-tool-acceptance --impact cross-tool-impact.json \
  --bindings bindings.json --project-report bundle/project-report.json \
  --output acceptance-impact.json
workbench verify-cross-tool-acceptance acceptance-impact.json
```

这项能力已用公开合成项目的真实跨工具变更和项目验收证据做正负例。隔离商业工程的同源 Workbench 项目验收基线在随后建立；公开示例绑定只用于说明契约，不指代该商业工程。

严格来源门可选用 `--require-project-provenance`。它保留旧 0.1 调用，输出新 `cross-tool-acceptance-impact-0.2`，先重放完整 ECUC 项目验收包，再要求跨工具前/后追踪的 DPA SHA-256 分别等于项目包前/后 DPA 快照。它验证的是 **ECUC DPA 同源**；Developer 导出 ARXML 的语义一致性仍需单独检查。严格结果的离线 verifier 会重复这些核验。

```sh
workbench assess-cross-tool-acceptance --impact cross-tool-impact.json \
  --bindings bindings.json --project-report bundle/project-report.json \
  --require-project-provenance --output acceptance-impact.json
```

新增 `--require-semantic-snapshot` 输出 `cross-tool-acceptance-impact-0.3`，保留 0.1/0.2 读取和复验。它重放完整项目包，并把跨工具追踪读取的 DPA、collection 和所有受选 ECUC 模块文件逐一与项目前后快照的 SHA-256 对照；同一 DPA 引用的模块若已变更，直接拒绝。随后将 Developer 导出的端口/数据元素/SystemSignal 与 System ARXML 的 I-Signal/PDU、ECUC ComSignal/ComIPdu/PduR/CanIf 显式关系及方向逐侧列入 `semantic_consistency`。存在断引用、歧义或方向冲突时整体为 `attention-required`，不会把上一轮验收状态当作变化后通过。离线 verifier 会重算以上输入和结论。

```sh
workbench assess-cross-tool-acceptance --impact cross-tool-impact.json \
  --bindings bindings.json --project-report bundle/project-report.json \
  --require-semantic-snapshot --output semantic-impact.json
workbench verify-cross-tool-acceptance semantic-impact.json
```

可从源码运行专用合成测试工程：

```sh
PYTHONPATH=src:. .venv/bin/python scripts/run_cross_tool_semantic_snapshot_scenarios.py \
  --output output/p30-semantic-snapshot-demo
```

脚本在独立目录生成 Developer/System/ECUC 输入、真实 `workbench-project-0.6` 项目包与三种结果：闭合映射得到 `rerun-required`，断开的 SystemSignal 关联得到 `attention-required`，DPA 不变而 ECUC 模块漂移被拒绝。`semantic-positive.json` 在原始工程目录中可重放；负例使用各自的工程副本。此门只证明**提供的 Developer/System 文件与已快照 ECUC 配置在受支持引用范围内语义一致**。Developer/System 文件作为追踪输入独立哈希绑定，尚未成为 ECUC 项目包的内置快照；项目包也不证明供应商生成、CAN 运行或物理 ECU。

隔离商业工程现已建立只要求通信结构的 Workbench 静态项目基线：项目报告 `passed`，项目包重放 `passed`。额外声明的影响覆盖检查为 `unassessed`，所以它没有被计入这个窄范围基线。受控演练仅在忽略目录复制 Developer 导出并改变一条映射；跨工具差异为 `changed`，严格来源门给出 `COMMUNICATION` 前次 `passed`、本次 `rerun_required=true`，结果离线复验通过。该演练不是新的实际 CFG 配置，也不是 CAN 总线运行。

本地能力复核：Developer 导出的两条显式映射均解析；现有 ECUC 通信 trace 形成 73 条范围内路径且离线复验通过；现有工程审查离线复验通过，但审查状态为 `attention-required`。CFG 原生 XML 摘要则明确为 25 errors、59 warnings、生成阶段 `ERROR`（6 个 generator failed）。这些是不同层次的结论：引用闭合只覆盖输入文件内的结构，原生配置错误仍要在 CFG 中处理；CAN 总线收发和物理 ECU 尚无本工程实测。

七周实操计划与平台的接点：先用 Developer 导出验证现有 Rx/Tx data mapping；随后在 CFG 配置 COM/PduR/CanIf 时使用既有 ECUC 审查和通信 trace；Week 6 的候选建议只能引用本审计的已解析映射，Week 7 的写回仍需在隔离工程执行并由 CFG 重新校验。当前基础设施不把学习练习完成情况当成配置链已验收。计划标称每周 18 小时，若连续两周执行则为 36 小时，超过路线图原每两周总计 20–30 小时预算；应在实际排期中明确新预算或减少并行平台工作。计划中的测试 DBC 是经典 CAN 8 字节帧，CAN FD 仍需另备样本与配置证据。

## 2026-11-30 隔离工程原生基线

复制现有 TC397 工程到本机忽略目录 `output/workbench-davinci-probe-20261130/`，保持 DPA 与 Developer 工作区的相对目录，只在副本中将 BSW Package 引用解析到现有安装。Developer 2.12.13 返回 `No valid license found`，改用现有获许可的 2.8.4。单独复制 DCF 无法找到相对 DPA，改以完整 DPA 副本为输入后，`ECUProject` 和 `ComponentType` 导出均退出 0，导出前后 DCF SHA 一致，组件产物含两个应用 SWC。

| 检查 | 实际结果 |
|---|---|
| CFG 5.22.45 SP3 `--validate` | 退出 1；0 fatal、139 errors、25 warnings；原生 XML 记录状态 `ERROR`，Workbench 摘要 `attention-required`。本轮未使用 `--generate`。 |
| Workbench CFG 摘要复验 | `passed`；源 XML SHA-256 `2a5f224da6be34b01c466c02ec8ff86462cc22d0213fb3cea5f29b7b6a58c24a`。 |
| Developer 显式信号映射审计 | `attention-required`；导出物及接口文件中无桥接器支持的显式 S/R 信号映射。 |
| ECUC 通信追踪 | 27 份源文件，离线复验 `passed`；通信状态 `no-paths`。 |

命令、原生 XML、ARXML 与原始日志均保存在上述忽略目录。这个工程副本与前述 25 错误工程属于不同输入。下一步用具备显式 S/R 映射的同源工程副本建立闭合链，再做受控前后对照。

## 2026-12-02 同源 Rx 映射变更

从已有显式 S/R 映射的隔离工程复制基线和候选。工具运行前，两个副本的 73 份文件中只有候选的 Developer ECUProject ARXML 不同，该文件移除一条 Rx 映射。两次 DVImEx 2.8.4 `ECUProject` 导出均退出 0。Workbench 对实际导出物的审计从 2/2 变为 1/1，Tx 链保留。对比按完整端口和数据元素身份检出一处 `removed`，基线可沿 SystemSignal、I-Signal/PDU、ComSignal、ComIPdu、PduR 到 CanIf。

| 证据 | 实测结果 |
|---|---|
| CFG 5.18.37 SP1，匹配的 BSW Package | 两侧 `--validate` 均退出 1。基线和候选都是 0 fatal、25 errors、59 warnings，改进项从 641 增至 642。原生 XML 的生成状态均为 `ERROR`。 |
| CFG 原生 XML 逐条差异 | 同一 Rx ComSignal 的 `COM02325` 由警告变为改进项；对应数据元素新增未映射警告 `RTE53002`。两条变化在警告总数中相抵。 |
| Workbench 严格语义快照 | 两侧分别核对 16 个 ECUC 输入哈希，项目静态通信报告 `passed`。以被移除的 Rx 路径显式绑定 `COMMUNICATION` 后，影响报告记录此前 `passed` 和 `rerun_required=true`。该结果要求复查这条 SWC 映射，项目静态检查的通过范围仅为 ECUC 通信结构。 |
| 离线复验 | 两侧 CFG 摘要、两侧追踪、差异报告、ECUC 项目包和验收影响均 `passed`，相关公开回归 15 项通过。 |

本机证据在 `output/workbench-davinci-mapping-20261202/`。`receipt.json` 固定关键产物哈希，`cfg-diff.json` 保存原生变更条目，`acceptance-impact.json` 保存验收绑定。原生工具在副本内写入用户状态与 RTE 缓存；复核确认既有 DPA 和 Config 文件符合运行前哈希，原隔离工程也保持原哈希。本轮执行了 `--validate`，显式生成与 CAN 运行均待验收。

另外试跑了同一 BSW Package、同一 MCU 的厂商参考工程。副本只调整了 DPA 的 SIP 路径，参考工程选用的编译器与目标工程不同。CFG 退出 1，原生 XML 报告 0 fatal、507 errors、88 warnings，其中 474 项为 `RTE01008`；Workbench 摘要复验通过。参考工程未达到零错误门，结果保存在 `reference-cfg.xml` 和 `reference-cfg-summary.json`。

下一门是取得匹配 BSW Package 下零 fatal、零 error 的最小原生基线。以映射基线的 25 个错误为起点，先核对 MCU/OS 必填配置与 CAN 时钟、位时序的目标依据，再处理 EcuM 引用和 RTE runnable-to-task 映射并分批重跑。原生校验通过后执行显式生成并归档日志及产物。

## 2026-12-03 原生校验和生成

在同一 BSW Package 和 S32K148 下找到有历史零错误记录的启动工程，DPA 选用 IAR。以仅包含工程配置和 DPA 的新副本复跑 CFG 5.18.37 SP1。在独立英文路径先执行 `--validate` 再执行 `--generate`，两步均退出 0，原生报告均为 0 fatal、0 errors、50 warnings，22 个 generator 状态为 `SUCCESSFUL`。本机归档 349 个生成文件，其中 109 个 C 文件、215 个头文件。该参考工程的编译、CAN 和物理 ECU 验收待完成。

旧版 Workbench 会拒读实测 `WARNING`，也会拒读历史 `FATAL_ERROR`。修复后的 CLI 分别返回 `passed` 和 `attention-required`，两个报告和本轮原生结果均可离线重放，既有摘要契约保持兼容。

目标工程副本沿用参考工程的同 MCU 时钟、单核 OS 和 CAN0 配置依据，并按目标工程的引用路径、事件身份和周期配置。CFG 原生验证从 25 个错误降至 1 个。通过对照试验，确认两项 OS 栈名取决于任务是否绑定事件，并补齐 BswM internal behavior 的定时事件和 RTE 调度绑定。最终副本的 76 个警告待审查。一条 Rx 和一条 Tx 映射在原始与候选配置中的离线追踪相同，两侧 Developer、System 输入和原工程哈希均已核对。

Arm 副本剩余错误为 `Tresos79001`，EB tresos 校验子进程退出 1。在英文路径替换整个参考 MCU 模块并重接引用后，该错误仍然存在，并新增 `Cfg95350`（EcuC 初始化函数未接入）。随后仅关闭诊断副本的 tresos 批量模式，取得 76 条 `MCU01803`。这些条目均指向同一个原因，当前安装无法为目标 `ARM` 和衍生型号 `S32K14X` 加载资源文件（`35016`）。

在新副本中仅将 DPA 编译器选为 IAR，批量校验仍退出 1，逐模块仍报相同的 76 条 `ARM/S32K14X` 资源错误。参考工程的生成门已通过。目标工程的显式生成仍待零错误门。下一步在 1 错误候选副本中核对 tresos 实际获得的目标、MCU 插件与资源路径，并与已通过的同包参考工程对照。

本机原生 XML、执行命令、输入与生成文件哈希在 `output/workbench-cfg-baseline-20261203/`。`reference-receipt.json` 记录参考工程的生成结果，`receipt.json` 记录目标工程各阶段的原生错误差异。
