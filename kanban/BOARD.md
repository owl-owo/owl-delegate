# owl-delegate 任务看板

> 历史任务卡保留当时的 `scripts/owl-delegate` 路径。当前入口为 `scripts/owl_delegate.py`。

[本轮计划](PLAN.md) · DG-08 已完成三端真实冒烟，尚未提交。运行时无需看板。

### 三端真实冒烟（DG-08）

使用 [独立脚本](../tests/smoke_live.py)，复跑方法见 [使用指南](../docs/guide.md#真实宿主冒烟测试)。每端核对随机文本、拒绝未授权宿主及只读会话提权、原会话 ID 和首轮随机口令。第二轮返回的改动示例没有落盘，文件内容、修改时间和目录清单保持不变。

| 宿主版本 | 最终请求目标 | 结果与证据 |
| --- | --- | --- |
| Codex 0.180.0 | `codex/gpt-6.1-terra` | 通过。CLI 结果未报模型，测试线程本地记录确认两轮模型和只读沙箱，续接未重传文件正文 |
| Claude Code 2.1.358 | `claude/deepseek-v4.1-flash-1214` | 通过。本机配置将 haiku 映射到此模型，首次名称不符被拦截，显式使用完整名称后两轮返回一致 |
| Antigravity 1.6.4 | `agy/gemini-4-carbon-low` | 通过。CLI 结果未报告实际模型，只能确认请求目标 |

测试范围为委派入口和本次交互可观察的只读行为。未穷举宿主系统权限，未做费用统计及 Rail 跨仓联验。个人路由表保持原状。此前各轮记录描述当时的验证范围。

### 前次交付核对（DG-04 至 DG-07）

- 本仓工作树，Python 3.15.2。四次单卡调度校验、`uv lock --check`、`uv sync --frozen` 均返回 0。原 61 项测试源码未改，新增 31 项。各卡预期红灯单列，唯一额外修正为 DG-06 的测试行长。
- `python3 tests/clean.py --test`、`make test`、`make check` 各通过 92 项，均返回 0。Ruff 检查和格式通过。清理验证包含重复执行、符号链接保护、保留陌生文件、测试退出码和临时目录回收。
- `rail review` 的前置检查通过 92 项。因仓库无首次提交，文件均未跟踪，评审包返回 2（INCOMPLETE）。按清单对照首版副本补审，包括 7 个变更文件、6 个新增文件、8 个未变文件和 Rail 临时空状态。未把自动评审标成通过。
- 系统 Python 3.9.6 临时独立安装验证退出 0。无开发工具依赖，查表、初始化、宿主未安装时切换模拟目标、仅卸载命令链接并保留代码与个人表均通过。
- 模型级不可用判断暂缓。三端真实账号、额度、实际上下文续接与 Rail 跨仓联验未执行。只计量模拟发送的文件字节数，真实 Token 和费用未知。任务锁只保护同机同用户、同工作区和同 ID 的并发请求。

### 首版交付核对（DG-01 至 DG-03，未提交）

- 开发环境使用 Python 3.15.2、pytest 9.2.0。锁文件检查、冻结同步、Ruff 和 61 项测试均通过。额外的 Rail 检查使用本机已有的 Ruff。
- 独立安装在临时目录使用系统 Python 3.9.6，未加载 uv、pytest、Rail 或看板。验证初始化、两条查询、模拟首选缺失后切换到 Codex、卸载链接后保留用户表。
- 三端使用模拟 CLI 验证，真实 CLI 只核对参数帮助，未向真实账号发起推理。真实权限、额度与续接尚未实测，Rail 快捷入口跨仓联验未执行。成本及 Token 未计量。
- 首版委派只传授权文本快照，写入仅限逐个点名的文件。实际改动和验收由发起者复核。

同一错误连续 3 次或累计失败 8 次，立即停止，将卡片、错误摘要和指纹移入 Blocked，等待人工处理。

## Todo

## In Progress

## Blocked

## Done

- **`DG-08` 三端真实只读冒烟与原会话续接** `[tier: medium | route: single | scope: tests/smoke_live.py,scripts/runners.py,tests/test_codex_resume.py,README.md,kanban/BOARD.md | depends: DG-07]`
  - 用临时文本和随机记号显式点名宿主。每端先读再续接，核对原会话、上下文、只读文件不变和提权拒绝。真实调用不加入 pytest。保留模拟测试和用户配置，不做 Rail 跨仓联验。
  - 实测发现 Codex 0.180.0 仅新会话允许两个启动参数。修正续接参数并补离线测试，保持沙箱和工具限制。
  - AC 运行 `python3 tests/smoke_live.py --target 宿主/模型`，逐端记录实测或阻碍。运行 `python3 tests/clean.py --test` 验证日常回归不会自动调用真实宿主。
  - 三端分次实测通过，未提交。首轮合并命令退出 1（10ca48d2fb23），Antigravity 当次通过。Claude Code 使用完整模型名、Codex 修正启动参数后各自单独重测，均退出 0。没有自动切换模型。
  - 新增离线测试先复现 Codex 参数错误，修复后通过。`python3 tests/clean.py --test` 收集并通过 93 项，Ruff 检查及变更脚本格式检查均退出 0。原有测试无改动。

- **`DG-07` 配置校验与全量回归** `[tier: medium | route: single | scope: scripts/routes.py,tests/test_route_contract.py,tests/clean.py,tests/test_clean.py,README.md,SKILL.md,kanban | depends: DG-06]`
  - AC 验收配置、清理与交付说明。执行 `uv run pytest -q tests/test_routes.py tests/test_route_contract.py tests/test_clean.py` 和 `python3 tests/clean.py --test`。核对清理隔离、重复运行和链接保护，再完成全量验证。
  - 清理仅限项目缓存，拒绝链接。手填模型不探测，独立安装卸载可用。
  - 已验收（未提交）。配置和清理共 20 项通过。清理两次、独立安装卸载、常规测试与隔离全量测试通过。检查点 2 已完成，Rail 材料缺口与人工补审见顶部。

- **`DG-06` 增量续接与旧接口兼容** `[tier: high | route: single | scope: scripts/owl-delegate,README.md,tests/test_resume.py | depends: DG-05]`
  - AC 按第三项验收，执行 `uv run pytest -q tests/test_resume.py tests/test_dispatch.py`。同步更新已有成功样例，保留 README 的三段 JSON 约定。
  - 32 KiB 未变正文不重传。旧对象全量续接，失败不推进摘要。
  - 已验收（未提交）。续接和分发 34 项通过，Ruff 复验通过，退出码均为 0。未变文件正文 32768 → 0 字节。新增测试行长首检失败一次（01188e550bcc），拆行后复验通过。

- **`DG-05` 隔离任务与本地防重** `[tier: high | route: single | scope: scripts/runners.py,scripts/owl-delegate,tests/test_task_isolation.py | depends: DG-04]`
  - AC 只处理本机目录和锁。按第二项验收，执行 `uv run pytest -q tests/test_runners.py tests/test_task_isolation.py`。
  - 同键并发只执行一次，其他工作区不受残留影响。
  - 已验收（未提交）。两组共 26 项通过，Ruff 通过，退出码均为 0。同一任务并发仅派发一次，不同工作区并行及同目录续接通过，脏目录仅阻断原任务。

- **`DG-04` 核对结果与写回** `[tier: high | route: single | scope: scripts/runners.py,scripts/owl-delegate,tests/test_result_integrity.py | depends: DG-03]`
  - AC 只处理结果归属、状态和写回。按第一项验收，执行 `uv run pytest -q tests/test_runners.py tests/test_dispatch.py tests/test_result_integrity.py`。
  - 混合响应、截断不得落盘或重派。完整拒绝与未知分开，部分写回可核对。
  - 已验收（未提交）。新增 12 项，三组共 61 项通过，Ruff 通过，退出码均为 0。检查点 1 已核对混合会话零写回、截断与完整拒绝的区别、第二个文件中断后仅报告首个写入。

- **`DG-01` 配齐 pytest 开发环境，分开模型发现和路由配置** `[tier: medium | route: single | scope: pyproject.toml,uv.lock,AGENTS.md,scripts/owl-delegate,scripts/discovery.py,scripts/routes.py,tests/test_routes.py | depends: none | executor: main | workspace: current]`
  - 新增 `pyproject.toml`，用 uv 生成 `uv.lock`。运行依赖为空，pytest 仅放在 dev 组。沿用现有 Makefile，同步 `AGENTS.md` 的验收命令和目录说明。
  - `discovery.py` 只探测三端和可见模型，`routes.py` 只管理个人表和有序候选。命令入口串联 `init`、`route`、`route --path`，本卡不派发任务。
  - AC 运行 `uv lock --check`、`uv sync --frozen` 和 `uv run pytest -q tests/test_routes.py`。分别测试发现和配置，覆盖单端缺失、空表、手改保留、用户隔离与错误行号。查询不扫描宿主、不写配置，空目录可用。
  - 已验收（未提交）。`uv lock --check`、`uv sync --frozen` 均成功，路由与发现测试 12 项通过。运行依赖为空。

- **`DG-02` 实现三端单次调用与结果回收** `[tier: high | route: single | scope: scripts/runners.py,tests/test_runners.py | depends: DG-01 | executor: main | workspace: isolated]`
  - 在 `runners.py` 中分别处理 Claude Code、Codex、Antigravity 的模型、权限、工作目录、会话与结果。只调用给定目标一次，不读路由表、不决定换人。
  - AC 运行 `uv run pytest -q tests/test_runners.py`。模拟每个宿主，覆盖明确未启动、工具被拒但退出 0、超时、部分写入与原会话续接。无法落实只读或范围限制时不发送任务。
  - 人工检查点 1 核对三端授权和停止证据，确保状态未知时不会被误判为尚未开工。
  - 已验收（未提交）。隔离副本及主工作区各 24 项模拟测试通过。首次 Ruff 检查发现别名和 import 顺序问题，已修正复验。检查点 1 已报告，超时、部分写入和权限拒绝均不自动换人。未发起真实推理。

- **`DG-03` 串联委派流程并验收独立安装** `[tier: high | route: single | scope: scripts/owl-delegate,SKILL.md,README.md,tests/test_dispatch.py | depends: DG-02 | executor: main | workspace: current]`
  - 通过 `run` 统一处理授权、指定目标、按档路由、切换、续接与结果返回。在 README 中说明安装、卸载及 v1 输入输出。Skill 复用同一入口，不依赖 Rail。
  - AC 运行 `uv run pytest -q tests/test_dispatch.py` 和 `make test`。三组测试实际收集且全部通过。覆盖无卡请求、接口不兼容、越权拒绝、指定目标绕过查表、按序切换、空表零调用、候选耗尽、断连防重派、同端续接与跨端新会话。
  - 在没有 uv、pytest、Rail 和看板的环境验证已安装的 `owl-delegate route --path`、`owl-delegate route` 和使用模拟宿主的 `owl-delegate run`。不得依赖开发环境才能启动。
  - 人工检查点 2 核对 v1 样例、独立安装与卸载及未验证项。真实账号演练和跨仓联验单列，不把模拟结果当作实测。
  - 已验收（未提交）。入口与接口 25 项通过。`make test` 与 `make check` 各收集并通过 61 项。Ruff 行长、未使用导入已修复并复验。检查点 2 已报告。
