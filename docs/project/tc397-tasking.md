# TC397 Tasking 工程验收

2026-12-18 核对。当前工程为 `tc397/tc397.dpa`，声明 TC397X_StepB、Tasking、CFG 5.22.45 SP3。以 DPA 中的 SIP ID 核对原生日志。相同芯片名称下还有不同编译器和配置包的工程，不能共用验收结论。

## 架构审查与改动

| 之前的缺口 | 实现与验收边界 |
|---|---|
| 追踪只绑定 DPA 文件，拆分的 ECUC 文件变化可能不改变展示字段 | 追踪 0.2 同时绑定读取的文件清单、哈希和工程声明。复验时从源文件重算。比较时拒绝版本混用和不相容的 DPA 声明。旧报告可按 0.1 复验。 |
| 一条映射产生多条路径时无法审查候选内容 | 每个候选都保留方向、I-PDU 映射、ComSignal、ComIPdu、PduR、CanIf 和缺口。歧义保留，候选变化可参与差异比较。两份空追踪不能通过无变化判定。 |
| CFG 汇总信息无法直接定位配置，生成器失败可能被总状态掩盖 | [原生回读与定位命令](davinci-mapping-bridge.md#从原生结果定位到工程文件)核对命令路径、版本与包 ID，用对象类型、完整路径和定义引用定位文件与 XPath。单个 generator 失败触发复查。复验成功只表示证据可重建。 |

继续使用项目声明、CLI 与离线证据包。Windows 工具在隔离副本中运行，Workbench 只读取结果。记录运行前后的输入哈希，以便区分原生工具写入的变化和人工选择的配置变化。日志内的路径无法单独证明运行时文件内容。

## 基线与单参数对照

本机证据在 `output/tc397-audit-20261212/tasking/`，原生文件与代码均不随文档发布。原工程 68 份输入对照 `original.sha256`。回退时继续使用原工程，所有实验变更只保留在副本。

- 基线原生校验退出 1，0 fatal、139 errors、25 warnings。错误中 110 条完整定位、6 条部分定位、23 条未定位。Developer 的 ECUProject 和 ComponentType 导出均退出 0。导出物缺少可追踪的显式映射，活动 ECUC 的通信状态为 `no-paths`。源工程内的 ECUProject ARXML 另有 9 条 S/R 映射，需核对其 SystemSignal 和活动配置。
- 只将 EthIf 收发器数量从 0 改到 1 后报 129 errors、25 warnings。越界错误变成数量与物理收发器配置不符的 `ETHIF01009`。本轮少报 10 条 `RTE54002`，没有对应的映射修复证据，不采纳此参数改动。
- 用 GCC 在本机运行工程自带的 SetOperation 测试，响应字节、状态更新、错误操作值、方法和长度检查通过。没有据此认定 TASKING 编译、UDP 联调、CAN 或板上执行通过。
- 单独更新 ECUC 时，CFG 拒绝将 DBC 作为 `--extract` 输入。换成 `--input` 以及单输入 DPA 后均明确要求完整更新。三次退出码均为 11。后续在独立副本中验证完整更新。

## 2026-12-18 信号核对与独立通信验证

选择 Developer 的 ECUProject 源文件、PortInterfaces 和 CFG 的 FlatExtract 作为另一组输入。按来源分别统计，Developer 和 FlatExtract 各有 9 条显式映射。两边的端口身份不同，均为 5 Rx、4 Tx。两边均能解析端口与数据元素，但都缺少对应的 SystemSignal 定义。按 DBC 信号名构造的 `/Signal/<name>` 候选和方向在每侧各命中一次，9 个完整引用各有一条原生 `RTE54002` 错误。第 10 条涉及另一组服务调用和返回引用，单独保留。名称与方向核对只用于定位问题，不能代替已解析的 ECUC 路径。

两份原生报告和追踪均已复验。基线 XML SHA-256 为 `80d5eb0f4bc684fe968f4b640615a41f3c4f62721fc81bb5b664a1e1e2537fa7`。两份基于导出物的空追踪对比返回 `attention-required`。原工程、基线及待更新副本的 68 份输入哈希一致。目录内的 `audit-source.py` 和 `tasking-receipt.json` 保存本机复核方法与证据。另有 30 项相关单元测试通过。

用工程自带 DBC 独立运行 `run-declared-communication`。测试值由本轮选择，意图文件未声称任何供应商 BSW 绑定。两个进程内 virtual 端点逐帧交换，分别核对预期字节和实际解码。

| 本地方向 | 帧 ID | 实际数据（十六进制） | 结果 |
|---|---|---|---|
| Rx | 0x100 | 01 2F 01 0D 02 00 00 00 | 通过 |
| Tx | 0x101 | 01 5F 01 0D 00 00 00 00 | 通过，原始值 95 对应 47.5% |

仅反转请求帧方向后，预检退出 1，无运行目录。原始报告在 `virtual/declared-runtime-report.json`，正负例命令和哈希在 `virtual-receipt.json`。两帧独立注入，未测 ECU 应答、物理网络或板端程序。

## 下一验收步骤

原生完整更新的调用在服务重启时中断，未留下启动命令、日志或退出码。先复核隔离副本，再用 `--updateProject` 与 `--input <DBC>:ecu=VCCM` 完整更新该副本，不带 `--onlyEcuc`。本机已准备 `complete.sh`。成功后记录更新前后文件差异、重新导出并校验，逐条复核 9 个 SystemSignal、I-Signal/PDU、ComSignal、PduR 和 CanIf 的显式引用与方向。服务映射和以太网配置单独复核，防止单输入更新丢失已有配置。当前原生验收仍未通过，未在 TC397 上执行显式生成。
