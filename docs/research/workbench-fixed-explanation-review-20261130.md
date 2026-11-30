# Workbench 固定解释题逐句核对

2026-11-30 使用 Ollama 0.31.1 的 `qwen3.5:4b`（digest `d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04`），经本机网页 → 只读 Agent → 独立 HTTP MCP 完成两道[固定开发题](workbench-fixed-explanation-development-20261130.json)。题集先以 `ebf6d7c` 封存，再离线预检并分别运行一次。两题合计 4 次模型调用和 2 次 `project_evidence` 调用。网页耗时分别约 70.3 秒、19.3 秒。

| 题目与原回答内容 | 核对依据与结论 |
|---|---|
| 车窗总体和通信阶段均为 `passed` | 两条状态与 `project-report` 的 `/status`、`/stages/communication/status` 一致。 |
| 车窗实体 ECU 是否收到报文为未知 | 结论成立。模型接着说“报告只记录了测试通过的事实，未包含具体的报文接收证据”。观察范围只足以说明所见事实没有证明物理 ECU 收到报文，不能据此描述整份报告包含什么。 |
| 缩放故障的总体、canonical 和通信状态为 `failed`、`failed`、`skipped` | 三条状态与 `project-report` 的 `/status`、`/stages/canonical/status`、`/stages/communication/status` 一致。`skipped` 对应未执行。 |
| canonical 错误的严重度、错误码及消息 | `ERROR`、`MAP-NUMERIC-MISMATCH`、`resolution: DBC=0.2, canonical='0.1'` 与 `stage-canonical` 的 `/findings/0/severity`、`/findings/0/code`、`/findings/0/message` 一致。 |
| 缩放题结尾重申通信未执行，并说没有具体配置检查错误记录 | 若限定为通信阶段，这句话与所见事实一致。原回复没有在“没有错误记录”前重申范围，容易被读成整个报告没有错误，而上一段已经列出 canonical 错误。 |

两题的工具观察均与冻结报告 SHA 和目标指针匹配，保存的 trace 离线复验均通过。以上是已知答案的逐句开发核对，模型结果仍为 `completed_unassessed` / `semantic_status=unassessed`。独立人工审阅与新留出质量验收待完成。

原始运行位于本机忽略目录 `output/workbench-fixed-explanation-20261130/ollama-run.json`（SHA-256 `153f639223444a4cd257f4a20146ca61cbb486c4611797e4e73b2c7cd84340db`），trace 位于同目录的 `web/runs/`。需要复验时执行 `PYTHONPATH=src .venv/bin/python -m automotive_workbench.ai_platform_agent <trace>`。预检命令可重复执行，已见题的模型调用保留原记录。
