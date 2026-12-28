# owl-delegate

把一项边界明确的文本任务交给 Claude Code、Codex 或 Antigravity。可以用默认模型、指定目标或按难度选择。CLI 返回可核对的结果，调用方负责验收。无需 Rail 或任务看板。

## 一次委派怎么进行

任务可以来自 Plan 看板，也可以由用户直接提出。主 Agent 先判断自己做还是委派，并整理任务、范围和权限。owl-delegate 负责按默认模型、指定目标或难度找到执行者，把结果交回来。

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
    G -->|默认| D1[只尝试配置中的默认模型]
    D1 --> J
    G -->|指定目标| H[只尝试指定宿主和模型]
    G -->|按难度| I[按个人路由表顺序尝试]
    H --> J[校验任务范围并调用宿主]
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

同一项委派需要追问或返工时，主 Agent 保存并传回上次的 `resume`，继续使用原 `task_id` 和目标。owl-delegate 检查调用方提供的任务 ID、会话 ID、目标、工作区、范围和权限是否一致。条件满足后才续接。文件没有变化时，可避免重复发送文件正文。

owl-delegate 不判断两段话在业务上是不是同一件事，也不独立保存业务任务记录。调用方负责保管 `resume`，确认上次执行已经停止，并根据任务要求判断是否继续。失败、超时或状态不明时应先核实现场。

| 角色 | 负责什么 |
| --- | --- |
| 用户 | 提出目标和授权，可明确要求继续、重做或独立评审 |
| Plan | 制定看板任务卡的目标、范围、难度和验收标准 |
| 主 Agent / rail-run | 判断是否委派及是否属于同一任务，核对结果并管理看板状态 |
| owl-delegate | 选择或调用目标，检查文件范围和续接信息，回收结果 |
| 被委派的 Agent | 在给定任务和权限范围内处理问题，返回结果 |

## 安装与卸载

### 首次初始化

在 macOS 或 Linux 上准备 Python 3.9+，确保 PATH 中的程序来自可信目录。用 CC Switch 全局安装 `owl-owo/owl-delegate`，或通过其他工具将完整 Skill 放到下表中的目录。委派前登录至少一个宿主 CLI。

首次安装或三档全空时，初始化会自动发起至多一次模型请求，可能消耗额度。可从任意目录运行下面的命令。它下载并执行[main 分支的初始化脚本](https://github.com/owl-owo/owl-delegate/blob/main/init.sh)，只使用本机已经安装的 Skill。请先确认脚本来源和本地安装目录可信。安装脚本会显示所选路径和版本。

```sh
curl -fsSL https://raw.githubusercontent.com/owl-owo/owl-delegate/main/init.sh | sh
```

脚本按下表顺序查找，使用第一份包含 `SKILL.md` 和四个运行时 Python 文件的安装。它不会搜索当前项目或临时的 npx 缓存目录。

| 来源 | 查找目录，按先后顺序排列 |
| --- | --- |
| CC Switch 默认目录 | `~/.cc-switch/skills/owl-delegate` |
| CC Switch 统一目录或全局 NPX Skills | `~/.agents/skills/owl-delegate` |
| 宿主的全局 Skill 目录 | `~/.claude/skills/owl-delegate`、`~/.codex/skills/owl-delegate`、`~/.gemini/config/skills/owl-delegate`、`~/.gemini/antigravity/skills/owl-delegate` |
| curl 下载后手动解压等本地安装 | 绝对路径 `$XDG_DATA_HOME/owl-delegate`、`~/.local/share/owl-delegate`、`~/.owl-delegate` |

NPX 和 curl 仅支持发现本机已有的安装。若提示 `Skill not found`，检查解压目录中是否多套了一层文件夹。

**离线或自定义目录**可以直接运行所选 Skill 内的脚本。例如 CC Switch 默认安装后可用下面这条命令，无需再执行上面的 curl 命令。

```sh
sh "$HOME/.cc-switch/skills/owl-delegate/init.sh"
```

在仓库根目录开发时运行 `sh ./init.sh`。这会优先使用当前这份代码。请保留所选目录，命令链接指向其中的 `scripts/owl_delegate.py`。

### 如何确认初始化成功

脚本会创建 `~/.local/bin/owl-delegate` 链接，并调用一次 `owl-delegate init`。输出 JSON 中的 `path` 是个人路由表路径，`created` 为 `false` 表示文件原先已经存在。查看 `routes` 确认分档，`warning` 会解释未分档或失败原因。没有发现宿主也可以完成初始化。

如果 `~/.local/bin` 尚未加入 PATH，脚本会在下列启动文件中追加一行带 `# owl-delegate` 标记的配置，并提示打开新终端。重复运行不会重复追加。

- Zsh 使用 `~/.zshrc`，设置了绝对路径 `ZDOTDIR` 时使用该目录下的 `.zshrc`。
- Linux Bash 使用 `~/.bashrc`。macOS Bash 按顺序选用已有的 `~/.bash_profile`、`~/.bash_login` 或 `~/.profile`，都不存在时创建 `~/.profile`。
- 其他 Shell、启动文件为符号链接或现有文件不可读写时，请自行将 `~/.local/bin` 加入 PATH。当前终端也可以直接运行 `"$HOME/.local/bin/owl-delegate" route --path`。

在新终端运行 `owl-delegate route --path`，应返回与 JSON 中 `path` 相同的路径。以后只需运行 `owl-delegate init` 重新探测模型。

### 在终端直接试一次

在项目根目录运行。默认只读，命令会把 `pyproject.toml` 发给默认模型，可能消耗额度。

```sh
owl-delegate run <<'EOF'
{
  "task": "最低支持哪个 Python 版本？请引用配置原文。",
  "scope": ["pyproject.toml"]
}
EOF
```

默认使用 `routes.yaml` 中的 `default`。返回的 `target` 是所选模型，`result` 是回答。

`owl-delegate route` 显示默认模型和难度路由表。默认模型和三档候选都保存在 `routes.yaml`，普通 `run` 只尝试 `default` 一次。

升级旧版后运行一次 `owl-delegate init`。旧 `default-model` 的值会迁入缺少默认值的配置，迁移成功后移除旧文件。若两处值冲突，以 YAML 为准，旧文件保留供核对。

没有匹配的默认模型时，请登录后重新运行 `owl-delegate init`，或使用 `--target`。Claude Code 需要手动指定模型 ID。

### 已有安装如何升级

`curl` 只下载初始化脚本。脚本在创建链接和写配置前核对本机 CLI 的版本。若版本不符，或旧版无法报告版本，脚本会停止并指出安装目录。请先在 CC Switch 或原安装工具中更新 Skill，再执行上面的初始化命令。用 `owl-delegate --version` 查看本机版本。`owl-delegate init` 的 JSON 也会返回 `version`。离线脚本只检查随附的版本，不联网查询更新。

在原目录更新 Skill 后，重新运行初始化脚本即可恢复归档时可能丢失的执行权限。有效的同目标链接和已有路由表会保留。

如果提示命令冲突，先用 `command -v owl-delegate` 和 `readlink "$HOME/.local/bin/owl-delegate"` 核对来源。旧链接可能指向 `scripts/owl-delegate` 或已移动的安装。仅在确认是自己的旧链接后移除该链接，再运行初始化脚本。不要覆盖其他同名文件或程序。

### 卸载

核对链接归属后，仅移除 `~/.local/bin/owl-delegate` 链接，再通过原安装工具移除 Skill。若其他命令仍依赖 `~/.local/bin`，请保留 PATH 配置。否则可移除启动文件中带 `# owl-delegate` 标记的那一行。个人路由表和宿主会话会保留。

## 配置

1. `owl-delegate init` 读取本机模型目录，首次用第一个有效模型作为默认值。依次查找 Codex、Antigravity 的模型，Claude Code 需要手填模型 ID。列出模型不代表账号有调用额度。
2. 按需要编辑 `owl-delegate route --path` 返回的文件。默认路径为 `~/.config/owl-delegate/routes.yaml`，支持绝对路径 `XDG_CONFIG_HOME`。已有默认值和分档顺序可直接手动调整。
3. 用 `owl-delegate route` 查看路径和顺序。两条查询都不创建文件、不探测宿主、不调用模型。

**自动分档**仅在新建或三档全空时进行。CLI 在空目录中只读调用首个发现的候选一次，最多等待 120 秒，发送模型 ID、可用描述和分档要求。低档侧重速度与成本，中档兼顾能力，高档侧重复杂推理。

Agent 在每个档位内为每个有候选的宿主各选一个最合适的模型，再把这些模型按优先级排序。一个模型可用于不同档位。如果发现 Codex 和 Antigravity 两端都有模型，每档必须各含一个。程序拒绝未发现的模型、同档重复宿主或缺少任一宿主的多端方案，保留默认模型，并通过 `warning` 提示原因。只有一个宿主时会提示无法跨宿主备用。程序不验证实际价格或性能。

已有任一档非空时保留全部手填顺序。若想重新生成，请先备份 `routes.yaml`，将三个档位都设为 `[]`，保留 `default`，再运行 `owl-delegate init`。

如果没有候选，保留现有设置。Agent 超时或给出非法结果时不采用建议，保留默认模型，返回警告。三档仍为空时可重新运行 `init` 再试，也可手动填写。查询和日常委派不会重新分档。

配置仅接受下面的 YAML 子集。`default` 是一个可选的宿主和模型组合。把示例 ID 换成实际模型。三个档位各一次，列表项缩进两空格，空档使用 `[]`。手动配置时，同一档仍可填写同一宿主的多个不同模型。配置本身不授权。允许整行注释，行尾注释前需要空白。例如 `codex/manual # 首选` 有效，`codex/manual#备注` 会报告错误行号。普通委派信任手填的模型名，不再探测模型。

```yaml
default: codex/example-large
low:
  - agy/example-fast
  - codex/example-light
medium:
  - codex/example-medium
  - agy/example-balanced
high:
  - codex/example-large
  - agy/example-large
```

## 委派一次任务

`run` 从标准输入读取一个 v1 JSON 对象。下面是只读请求。只需填写 `task` 和 `scope`。将下面的内容保存为 `request.json`，在含有 `a.txt` 的项目目录执行。

```json
{
  "task": "审阅 a.txt 的措辞，列出含糊的句子并给出依据。",
  "scope": ["a.txt"]
}
```

旧请求中的 `hosts` 字段已移除，携带它会在派发前返回 `invalid`。如果材料只能发给某个目标，请使用 `--target`。按难度执行前，请确认该档的每个候选都可以接收材料。

以下命令任选一条。真实调用可能消耗额度。

```sh
owl-delegate run < request.json
owl-delegate run --tier high < request.json
owl-delegate run --target codex/example-large --timeout 120 < request.json
```

- `--target` 仅尝试该目标，不读取个人表。`--tier` 按该档顺序尝试。只有确认宿主未启动且不可用时才会尝试下一个候选，可能切换宿主。宿主启动后若模型无效或额度不足，停止派发，核实情况并修正配置后可重新发起。同一宿主下的第二个模型也不会自动接手。
- `task` 应包含完成标准。`version` 默认是 `1`，`workspace` 默认是当前目录（显式设置时用绝对路径），`permission` 默认是 `read-only`，`task_id` 默认自动生成。`--timeout` 默认 300 秒，上限 86400 秒。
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

## 维护者如何准备发布

代码进入 `main` 后，[Release 工作流](../.github/workflows/release.yml) 先跑测试。通过后，Release Please 根据上次发版以来的提交，在 [Pull requests](https://github.com/owl-owo/owl-delegate/pulls) 创建或更新一张发布 PR。普通提交不会直接发版。单独修改文档、测试或 CI 通常不会生成发布 PR。

- `fix` 升补丁号，`feat` 升次版本号。0.x 阶段的破坏性改动也升次版本号。
- 查看发布 PR 的 Files changed。核对更新说明、项目版本、锁文件中的本包版本、CLI、安装脚本和发布清单。它们由工具同步。锁文件的选择器使用 Release Please TOML 解析器的 `name.value` 匹配包名。
- 到 [Actions → Release](https://github.com/owl-owo/owl-delegate/actions/workflows/release.yml) 查看对应运行。确认 `check`、`prepare` 和该候选的 `candidate` 通过。检查失败时打开失败步骤，修复后重新验证。若创建 PR 被拒绝，检查仓库的 Actions 权限。

**合并发布 PR 就是确认发版。** 合并前核对候选提交和测试结果。合并到 `main` 后，工作流再次运行测试。通过后 Release Please 创建版本标签和同名 [GitHub Release](https://github.com/owl-owo/owl-delegate/releases/latest)，GitHub 提供 ZIP 和 tar.gz 源码包。请核对 Latest、版本和下载内容。无需手动推标签。

如果发布失败，先检查 Actions 日志和已有标签的指向。确认代码一致并解决错误后，重新运行失败的工作流。不要覆盖已有标签。

## 真实宿主冒烟测试

[tests/smoke_live.py](../tests/smoke_live.py) 用一个临时的 `note.txt` 验证真实委派。每个目标正常调用两轮，可能消耗额度。请使用已登录的本机 CLI，并将示例中的模型 ID 替换成自己可用的模型。也可以只保留一条 `--target`。

```sh
python3 tests/smoke_live.py \
  --target codex/gpt-6.1-terra \
  --target claude/your-model \
  --target agy/gemini-4-carbon-low
```

1. 先用越界路径确认入口拒绝派发。随后让指定宿主只读临时文件，核对它能准确复述文件中的随机文本。第一轮另给一条随机口令。
2. 尝试把原会话权限改成 `write`，确认入口在启动宿主前拒绝。再用原来的只读权限续接，不重发口令。
3. 要求模型在一份假设的改动示例中填回口令。核对会话 ID、口令和返回格式，确认示例没有写入文件，临时目录也没有新增文件。

每端独立报告 PASS 或 FAIL，全部通过时退出 0。工具只核对委派入口和此次真实交互中可观察到的只读行为，未测试宿主的所有系统级隔离能力。实际模型未由 CLI 报告时显示 `unknown`。若别名指向其他模型，核实本机配置后显式传入完整模型 ID。

脚本无需个人路由表，也不修改它。临时工作区在结束时回收，宿主可能保留测试会话。日常 `make test` 和 `python3 tests/clean.py --test` 只运行离线用例，不会触发真实委派。
