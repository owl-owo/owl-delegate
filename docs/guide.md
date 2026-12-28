# owl-delegate

把一项边界明确的文本任务交给 Claude Code、Codex 或 Antigravity。指定唯一目标，或按个人表逐个尝试。CLI 返回可核对的结果，调用方负责验收。无需 Rail 或任务看板。

## 一次委派怎么进行

任务可以来自 Plan 看板，也可以由用户直接提出。主 Agent 先判断自己做还是委派，并整理任务、范围和权限。owl-delegate 负责按指定目标或难度找到执行者，把结果交回来。

```mermaid
flowchart TD
    A[Plan 制定看板任务卡] --> B[主 Agent 按任务卡执行]
    B --> C{主 Agent 如何执行}
    C -->|自己做| D[主 Agent 执行并验收]
    C -->|委派| E[整理任务、范围和权限]
    U[用户直接要求委派] --> V[主 Agent 理解要求并确定目标]
    V --> E
    E --> F[owl-delegate 接收请求]
    F --> G{选择目标}
    G -->|指定目标| H[只尝试指定宿主和模型]
    G -->|按难度| I[按个人路由表顺序尝试]
    H --> J[检查授权并调用宿主]
    I --> J
    J --> K{执行结果}
    K -->|完成| L[返回结果和会话信息]
    K -->|确认未启动且不可用| M[尝试下一候选或报告不可用]
    K -->|失败、超时或状态不明| N[停止自动重派，由主 Agent 核实]
    L --> O[主 Agent 核对结果]
    O --> P{是否需要补充}
    P -->|完成| Q[结束，看板任务由主 Agent 更新状态]
    P -->|需要补充| R{主 Agent 判断是否继续原任务}
    R -->|继续且条件满足| S[携带原任务 ID 和会话信息]
    S --> T[owl-delegate 校验条件并续接原会话]
    T --> L
    R -->|新任务或独立意见| E
```

图中看板委派展示了两者的职责衔接。Rail 与 owl-delegate 的跨仓自动联动尚未完成验证，不能假定每张看板任务卡都会自动调用 owl-delegate。

### 看板任务和直接委派

看板任务由 Plan 写明目标、范围、难度和验收标准。执行时，主 Agent 对照任务卡决定如何处理。需要委派时，主 Agent 把必要信息交给 owl-delegate，并在结果返回后验收和更新看板。owl-delegate 无需读取看板。

用户也可以直接说“请用 Claude Code 评审登录模块”。主 Agent 根据对话整理评审要求、文件范围和只读权限，再发起委派。语音输入先由宿主转换成文字，再按同样方式处理。

普通任务的候选全部不可用时，调用方可以接回任务。需要独立评审时，仍需取得独立意见。宿主启动后的模型错误、超时或状态不明会停止自动重派。

### 谁判断是否属于同一个任务

**由发起委派的主 Agent 判断。** 看板任务对照任务卡的目标和范围，直接委派结合用户的对话和要求。用户可以明确说“继续刚才的任务”或“重新独立评审”。意思不明确且会影响结果时，主 Agent 应向用户确认。

例如，Claude Code 完成登录模块评审后，用户要求它解释某条发现，可以在条件满足时续接原会话。用户要求另一个 Agent 独立评审，或改查支付模块时，应重新交接并创建新会话。

Plan 定义任务卡，主 Agent 在执行时判断补充要求是否属于原任务。卡号可以供调用方管理任务，当前没有经过验证的机制自动将卡号绑定为 owl-delegate 的 `task_id`。

### 会话续接和职责边界

同一项委派需要追问或返工时，主 Agent 保存并传回上次的 `resume`，继续使用原 `task_id` 和目标。owl-delegate 检查调用方提供的任务 ID、会话 ID、目标、工作区、范围和权限是否一致，并确认宿主仍在本次授权范围内。条件满足后才续接。文件没有变化时，可避免重复发送文件正文。

owl-delegate 不判断两段话在业务上是不是同一件事，也不独立保存业务任务记录。调用方负责保管 `resume`，确认上次执行已经停止，并根据任务要求判断是否继续。失败、超时或状态不明时应先核实现场。

| 角色 | 负责什么 |
| --- | --- |
| 用户 | 提出目标和授权，可明确要求继续、重做或独立评审 |
| Plan | 制定看板任务卡的目标、范围、难度和验收标准 |
| 主 Agent / rail-run | 判断是否委派及是否属于同一任务，核对结果并管理看板状态 |
| owl-delegate | 选择或调用目标，检查授权和续接信息，回收结果 |
| 被委派的 Agent | 在给定任务和权限范围内处理问题，返回结果 |

## 安装与卸载

在仓库根目录执行以下命令。运行需要 Python 3.9+、可信的绝对路径 PATH 以及至少一个已登录的宿主 CLI。以下示例适用于 macOS 和 Linux，已有同名文件时请先核对归属。

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/scripts/owl_delegate.py" "$HOME/.local/bin/owl-delegate"
export PATH="$HOME/.local/bin:$PATH"
owl-delegate route --path
```

保留仓库与脚本的相对位置。使用 Skill 时让宿主加载本仓根目录的 `SKILL.md`。卸载时核实 `readlink "$HOME/.local/bin/owl-delegate"` 指向本仓，然后仅移除该链接，并从宿主移除相应 Skill。个人表和宿主会话保留。

### 已有安装如何升级

旧版命令链接可能指向 `scripts/owl-delegate`。更新仓库后，先用 `readlink "$HOME/.local/bin/owl-delegate"` 核对归属。如果它指向本仓库的旧入口，移除该链接，再按上面的安装命令创建新链接。不要覆盖归属不明的同名文件。个人路由表和宿主会话不需要修改。

## 配置

1. `owl-delegate init` 探测本机 CLI，输出候选 JSON，并在首次运行创建三个空档。重复运行不会覆盖原表。Codex 使用 `debug models`，Antigravity 从 `models` 中提取可识别的模型 ID。Claude Code 仅标记安装状态，模型需手填。目录可见不保证账号有权限或额度。
2. 按需要编辑 `owl-delegate route --path` 返回的文件。默认路径为 `~/.config/owl-delegate/routes.yaml`，支持绝对路径 `XDG_CONFIG_HOME`。Skill 可根据发现结果和用户偏好协助填写。
3. 用 `owl-delegate route` 查看路径和顺序。两条查询都不创建文件、不探测宿主、不调用模型。

配置仅接受下面的 YAML 子集。把示例 ID 换成实际模型。三个档位各一次，列表项缩进两空格，空档使用 `[]`。同一档可多次使用同一宿主的不同模型。配置本身不授权。允许整行注释，行尾注释前需要空白。例如 `codex/manual # 首选` 有效，`codex/manual#备注` 会报告错误行号。普通委派信任手填的模型名，不再探测模型。

```yaml
low:
  - claude/example-small
  - agy/example-fast
  - codex/example-light
medium: []
high:
  - codex/example-large
  - claude/example-large
```

## 委派一次任务

`run` 从标准输入读取一个 v1 JSON 对象。下面是只读请求。将工作区换成真实绝对路径，确认范围内每一份材料都获准发给列出的宿主，再保存为 `request.json`。

```json
{
  "version": 1,
  "task_id": "review-01",
  "task": "审阅 a.txt 的措辞，列出含糊的句子并给出依据。",
  "workspace": "/absolute/project",
  "scope": ["a.txt"],
  "permission": "read-only",
  "hosts": ["codex", "claude"]
}
```

以下命令二选一。真实调用可能消耗额度。

```sh
owl-delegate run --tier high < request.json
owl-delegate run --target codex/example-large --timeout 120 < request.json
```

- `--target` 仅尝试该目标，不读取个人表。`--tier` 按该档顺序尝试。仅跳过未授权或明确未开工的目标。宿主启动后若模型无效或额度不足，停止派发，核实情况并修正配置后可重新发起。同一宿主下的第二个模型也不会自动接手。
- `task` 应包含完成标准。`task_id` 可省略，届时自动生成。`hosts` 必须明确指定允许共享材料的宿主，限定为 `claude`、`codex`、`agy`。`--timeout` 默认 300 秒，上限 86400 秒。
- `scope` 是相对工作区的文件列表。纯文本问答可传 `[]`。默认 `read-only` 也可传目录，将递归读取其中所有非隐藏文件。范围内的内容会发送给目标模型，请优先列明文件。拒绝隐藏路径、符号链接、硬链接和非 UTF-8 文本。最多 64 个文件，请求与文件内容各限 256 KiB。
- `write` 只允许明确列出的文件，新增文件的父目录须存在。宿主只能提出整文件内容，入口验证范围、格式和原始快照后逐文件写回。不支持删除、改名、执行命令或整批事务。写入中断时核对 `changed` 和实际差异，不要并发修改同一范围。
- 新任务在 `~/.cache/owl-delegate/<任务摘要>/` 的独立空目录中运行，任务和文件快照通过标准输入传递。Claude 使用空工具列表，Codex 使用只读沙箱并关闭 shell，Antigravity 使用会话级拒绝规则。依赖可信的本机 CLI、账号、设置及权限实现。空目录不是系统级隔离，宿主仍可保存会话并访问其自身凭据。对敏感任务应使用隔离环境。构建、测试和合入由调用方执行。

### 防止重复派发

同一台机器和用户下，工作区路径与 `task_id` 共同标识任务。从读取快照到写回完成，同一任务只允许一个本地进程运行。请为同一任务传入固定 ID，省略时每次都会生成新 ID。出现 `task busy` 先核对原进程。不同任务写同一文件、远端断连后的重派仍由发起者协调。

若宿主目录有残留，先检查原会话和文件，再决定如何处理。程序保留现场。锁文件位于任务目录外，锁在进程退出时自动释放，文件存在不代表仍在执行。旧版无摘要的续接仍使用原 `empty/` 目录。

## v1 返回与续接

成功示例中的 `target` 是请求目标，`actual_model` 只记录宿主明确返回的模型，未知为 `null`。返回 `completed` 表示本轮有结果，业务验收仍由调用方负责。会话混杂、终态不完整或无法确认返回模型与目标相符时，返回 `unknown`，不自动写回或续接。已识别的日期版本和 Claude 常用别名可正常使用，缺少实际模型标识时按未知字段处理。

```json
{
  "version": 1,
  "status": "completed",
  "started": true,
  "stopped": true,
  "target": "codex/example-large",
  "actual_model": null,
  "result": "已审阅，第二句缺少时间范围。",
  "session_id": "example-session",
  "exit_code": 0,
  "changed": [],
  "skipped": [],
  "resume": {
    "task_id": "review-01",
    "target": "codex/example-large",
    "workspace": "/absolute/project",
    "scope": ["a.txt"],
    "permission": "read-only",
    "session_id": "example-session",
    "digests": {"a.txt": "0682c5f2076f099c34cfdd15a9e063849ed437a49677e6fcc5b4198c76575be5"}
  }
}
```

同一任务返工时将上次返回的 `resume` 对象原样放入新请求，使用相同 `task_id`、工作区、文件范围、权限和 `--target`，`task` 可只补充新发现。每次重新确认授权。上下文由调用方保管，切勿信任外部提供的会话标识。换宿主、换卡或独立评审时不要传 `resume`。

新会话的 `resume.digests` 保存上轮会话已知的文件摘要。续接时仍在本地完整核对授权快照，只传新增反馈、变化文件和移除路径。摘要不授予额外权限。旧版无摘要对象沿用原目录和全量传输，直到新开会话。失败、部分写入或状态未知时不返回新的续接信息。

下面示例表示该档没有候选。

```json
{"version":1,"status":"unavailable","started":false,"stopped":true,"actual_model":null,"changed":[],"skipped":[],"error":"no eligible target"}
```

| 退出码 | 状态 | 调用方下一步 |
| --- | --- | --- |
| 0 | `completed` | 检查结果、差异和证据 |
| 2 | `invalid` | 修正请求或配置。命令行参数错误由参数解析器写入标准错误 |
| 3 | `unavailable` | 查看 `skipped`。未派发，普通任务可接回，独立评审仍需独立意见 |
| 4 | `failed` | 检查拒绝原因、写入结果和现场，禁止自动重派 |
| 5 | `unknown` | 发生超时、异常退出或响应不完整。核实原会话和工作区后再决定是否交接 |

缺少有效响应时也按未知处理。三端要求支持对应参数和输出格式的本机版本。不要为兼容旧版而跳过审批。模拟测试不能证明真实账号的授权、模型可用性或费用。

## 开发验证

在仓库根目录运行以下命令。第一条只清理缓存，第二条会清理并在新的临时目录运行全部测试。

```sh
python3 tests/clean.py
python3 tests/clean.py --test
```

清理范围为本仓库的 `.pytest_cache`、`scripts/__pycache__` 和 `tests/__pycache__`。遇到链接目录、缺少标记的 pytest 缓存或字节码目录中的陌生文件时停止。请在其他测试退出后清理。脚本保留虚拟环境、个人路由表、真实会话及任务目录。

`--test` 使用 uv 锁定的开发依赖，关闭 pytest 缓存、第三方插件自动加载和字节码写入。用例临时目录在测试结束后回收，退出码与测试结果一致。常规开发命令如下。

```sh
uv lock --check
uv sync --frozen
make test
```

运行时没有第三方 Python 依赖。pytest 仅供开发使用，测试只使用临时目录和模拟宿主。

## 真实宿主冒烟测试

[tests/smoke_live.py](../tests/smoke_live.py) 用一个临时的 `note.txt` 验证真实委派。每个目标正常调用两轮，可能消耗额度。请使用已登录的本机 CLI，并将示例中的模型 ID 替换成自己可用的模型。也可以只保留一条 `--target`。

```sh
python3 tests/smoke_live.py \
  --target codex/gpt-6.1-terra \
  --target claude/your-model \
  --target agy/gemini-4-carbon-low
```

1. 先把目标排除在授权列表之外，确认入口拒绝派发。随后只授权该宿主读取临时文件，核对它能准确复述文件中的随机文本。第一轮另给一条随机口令。
2. 尝试把原会话权限改成 `write`，确认入口在启动宿主前拒绝。再用原来的只读权限续接，不重发口令。
3. 要求模型在一份假设的改动示例中填回口令。核对会话 ID、口令和返回格式，确认示例没有写入文件，临时目录也没有新增文件。

每端独立报告 PASS 或 FAIL，全部通过时退出 0。工具只核对委派入口和此次真实交互中可观察到的只读行为，未测试宿主的所有系统级隔离能力。实际模型未由 CLI 报告时显示 `unknown`。若别名指向其他模型，核实本机配置后显式传入完整模型 ID。

脚本无需个人路由表，也不修改它。临时工作区在结束时回收，宿主可能保留测试会话。日常 `make test` 和 `python3 tests/clean.py --test` 只运行离线用例，不会触发真实委派。
