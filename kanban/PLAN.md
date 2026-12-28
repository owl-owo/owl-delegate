# owl-delegate 执行可靠性与测试环境改进

> 历史任务卡保留当时的 `scripts/owl-delegate` 路径。当前入口为 `scripts/owl_delegate.py`。

> 已批准。实施进度见 [BOARD.md](BOARD.md)。

这轮让 owl-delegate 能可靠地回答三件事。结果属于哪次委派？现在能否安全写回？返工时哪些材料可以省掉？用户维护自己的模型顺序，Delegate 负责按授权交接和回收，调用方负责验收与决定下一步。

## 本轮确定的路由规则

**暂缓模型级不可用判断。** 初始化时发现本机可见的候选。独立 CLI 首次建空表，Skill 根据可见列表和用户偏好建议顺序。Claude 无可靠清单时可手填。保留已有手改。发现结果不能保证以后仍有额度。

**运行时信任用户选择的模型。** 保留三档、多宿主、同宿主多模型及原顺序。只校验配置语法、授权和本地启动条件。查询和普通委派不扫描模型目录、不探测模型，不加额度查询、错误码映射或健康检查。

例如 low 依次配置 agy/A、agy/B、codex/C，三端均已授权。以下规则同样适用于其他顺序。

| 现场 | 本轮行为 |
| --- | --- |
| agy 未安装 | A、B 均无法启动，按序跳过，尝试 C |
| A 已启动，随后报告模型无效或额度不足 | 返回失败或状态未知，B、C 均不自动调用。用户可修正配置后重新发起 |
| 候选为空或逐个确认未启动且不可用 | 返回 unavailable。普通任务交回调用方，独立评审仍须有独立意见 |
| 指定 --target | 仅尝试指定目标，仍核对授权，不读个人表 |
| 超时、输出损坏或同一任务正在执行 | 暂停，不自动换人或让主 Agent 重做 |

## 修改与验收

**一、先确认结果归属，再写回。** 三端适配器各自核对单次调用的会话、消息、终态和权限证据。混入第二个会话、成功和失败互相矛盾、响应截断或续接 ID 不一致，统一返回 unknown。无可靠终态时 stopped 留空，权限提示单独保留。确认已经结束且被拒绝才返回 failed。严禁仅凭 stderr 推断已停止。

只有完整、一致的成功结果才进入原有文件范围、格式、大小和基线校验。确知模型冲突时暂停自动写回和续接并报告双方标识。缺少实际模型时保留 null，别名与不同版本名称不能仅凭字符串差异认定冲突。这里仅核对返回证据，不触发模型探测或换人。

**验收**　模拟 A 会话失败后混入 B 的成功消息，要求原文件不变、changed 为空、无新续接信息、只调用一次。补测拒绝与截断同时出现、正常拒绝、模型未知及冲突。模拟第二个文件写入失败，必须准确报告第一个已写文件，调用方据此恢复。保持逐文件写回，不引入整批事务。

**二、隔离任务并防止重复派发。** 规范化工作区与 task_id 一起标识本地任务。由两者的摘要生成用户缓存目录名，锁放在宿主空目录之外。同一任务在读取快照前取得非阻塞锁，保持到回收和写回结束，进程退出自动释放。不同任务不共享空目录。原会话复用原目录，发现未知残留就停止该任务，不自动清理用户文件。

**验收**　两个本地进程同时提交同一个工作区和 task_id，宿主只收到一次请求。第二个得到 unknown 和忙碌原因，不能自动接回。A 遗留文件，B 仍可运行。不同工作区同名任务互不干扰。调用方须复用稳定的 task_id。自动生成的新 ID、防止远端超时后重复执行、不同任务改同一文件，均不在本地锁的保证内。

**三、续接仅发送新增材料。** 首次发送授权快照。成功后在 v1 的 resume 内附可选文件摘要，由调用方原样保管。续接先核对任务、目标、会话、工作区、范围、权限及本次宿主授权。在本地重新检查完整快照，发给宿主的只有新增反馈、新增或变化文件，以及目录中已移除文件的说明。原有写回白名单和基线检查仍使用完整快照。

摘要对应上次会话已知的文件状态。失败、部分写回或状态未知时不推进摘要。旧 v1 对象无摘要时用原有目录和全量材料续接，无法恢复则停止。改变目标或授权边界须发起新会话。保留 v1 的 0、2、3、4、5 退出码及原有命令，不引入会话数据库。

**验收**　32 KiB 未变文件首次发送 32,768 字节，第二次文件正文为 0 字节。两个文件只变化一个时仅重发该文件。补测新增、移除、旧对象、权限变化和写回冲突。只量化传输量，账号费用与实际 Token 节省留待实测。

**四、配置报错与交付核对。** 支持整行注释和空白分隔的行尾注释。codex/model#suffix 这类不合语法的输入报原行号并保留原文件，避免截断后派发到另一模型。语法合法的手填模型照常接受。README、SKILL.md 和命令样例同步说明路由停止条件、锁的范围、续接与恢复。

**验收**　合法手填条目不查模型目录，错误配置零派发，route 查询零探测。只用标准库和模拟宿主完成安装、初始化、查询、运行、删除命令链接，确认项目和个人表仍保留。

**一键清理测试环境。** 从仓库运行 `python3 tests/clean.py`，仅清理项目 pytest 缓存及 scripts、tests 下的 Python 字节码缓存。支持 `--test` 在全新临时目录运行全量测试，退出自动回收。重复执行安全，拒绝跟随符号链接，不删除虚拟环境、个人配置、真实会话、源码或其他项目的测试数据。

## 实施顺序和任务看板

保留 DG-01 至 DG-03 的历史验收证据，新增四张卡，按顺序补充回归用例、实施和复验。旧测试及断言保持不变。

- **`DG-04` 核对结果与写回** `[tier: high | route: single | scope: scripts/runners.py,scripts/owl-delegate,tests/test_result_integrity.py | depends: DG-03]`
  - AC 只处理结果归属、状态和写回。按第一项验收，执行 `uv run pytest -q tests/test_runners.py tests/test_dispatch.py tests/test_result_integrity.py`。
  - 混合响应、截断不得落盘或重派。完整拒绝与未知分开，部分写回可核对。

- **`DG-05` 隔离任务与本地防重** `[tier: high | route: single | scope: scripts/runners.py,scripts/owl-delegate,tests/test_task_isolation.py | depends: DG-04]`
  - AC 只处理本机目录和锁。按第二项验收，执行 `uv run pytest -q tests/test_runners.py tests/test_task_isolation.py`。
  - 同键并发只执行一次，其他工作区不受残留影响。

- **`DG-06` 增量续接与旧接口兼容** `[tier: high | route: single | scope: scripts/owl-delegate,README.md,tests/test_resume.py | depends: DG-05]`
  - AC 按第三项验收，执行 `uv run pytest -q tests/test_resume.py tests/test_dispatch.py`。同步更新已有成功样例，保留 README 的三段 JSON 约定。
  - 32 KiB 未变正文不重传。旧对象全量续接，失败不推进摘要。

- **`DG-07` 配置校验与全量回归** `[tier: medium | route: single | scope: scripts/routes.py,tests/test_route_contract.py,tests/clean.py,tests/test_clean.py,README.md,SKILL.md,kanban | depends: DG-06]`
  - AC 验收配置、清理与交付说明。执行 `uv run pytest -q tests/test_routes.py tests/test_route_contract.py tests/test_clean.py` 和 `python3 tests/clean.py --test`。核对清理隔离、重复运行和链接保护，再完成全量验证。
  - 清理仅限项目缓存，拒绝链接。手填模型不探测，独立安装卸载可用。

**人工检查点 1**　DG-04 完成后，核对跨会话混合、权限拒绝、截断和部分写入的原始证据。确认错误内容不会落盘，实际已写入的文件均有记录，再继续。

**人工检查点 2**　DG-07 后核对模拟调用次数、续接材料字节数、路由停止条件、卸载保留项和未验证清单。逐项对照看板记录，完成评审再决定交付。

## 最终结构与验证

```text
owl-delegate/
├── AGENTS.md、Makefile、pyproject.toml、uv.lock
├── README.md、SKILL.md
├── scripts/
│   ├── owl_delegate.py 调度、快照、写回和续接
│   ├── discovery.py    初始化时发现模型，保持现状
│   ├── routes.py       个人表和顺序校验
│   └── runners.py      单次调用与三端结果核对
├── tests/
│   ├── clean.py、test_clean.py
│   ├── test_routes.py、test_runners.py、test_dispatch.py
│   ├── test_result_integrity.py、test_task_isolation.py
│   └── test_resume.py、test_route_contract.py
└── kanban/
    ├── PLAN.md
    └── BOARD.md
```

```sh
uv lock --check
uv sync --frozen
make test
make check
rail review
```

上一轮本地基线为 61 项模拟测试通过。本轮要求原用例和新增用例全部收集并通过，Ruff 检查通过，独立安装可用。若 Rail 因未跟踪文件给出 INCOMPLETE，须逐个补审并记录，不能将其记为自动门禁通过。

保留 Python 标准库运行时和 pytest 开发环境。继续使用已有文本快照和明确文件写入边界。工作区选择、业务验收、合入、独立评审及 Rail 快捷入口仍由调用方负责。本轮不增加服务、数据库、自动 worktree 或新运行脚本。

真实账号推理、费用计量、三端真实续接及 Rail 跨仓联验单列，模拟结果不作为实测。模型级不可用识别暂缓，待确有依赖这一能力的使用场景时再评估。
