# owl-delegate

![owl-delegate：把任务交给已授权的 Claude Code、Codex 或 Antigravity，再回收结果](assets/readme/hero.svg)

**把一件边界清楚的事，交给合适的 Agent。**

用自然语言提出委派，或从任务看板交接一张卡。owl-delegate 将任务发给已授权的 Claude Code、Codex 或 Antigravity，再把结果交还给你。独立安装即可使用，无需任务看板。

```mermaid
flowchart LR
    A[任务与授权范围] --> B[选择目标或难度]
    B --> C[委派给 Agent]
    C --> D[收回结果]
    D --> E[调用方验收]
```

三端已用简单只读任务做过真实冒烟测试，覆盖结果返回和原会话续接。真实模型可用性取决于本机账号和配置。

## 快速开始

需要 Python 3.9 或更新版本，以及至少一个已安装并登录的宿主 CLI。以下命令适用于 macOS 和 Linux，在仓库根目录运行。

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/scripts/owl-delegate" "$HOME/.local/bin/owl-delegate"
export PATH="$HOME/.local/bin:$PATH"
owl-delegate init
owl-delegate route
```

首次初始化会发现可见的候选并创建空路由表，已有配置会保留。让当前 Agent 根据发现结果协助填写，或按 `owl-delegate route --path` 显示的路径自行编辑。Claude Code 的模型需手填。

使用 Skill 时，让宿主加载仓库根目录的 [SKILL.md](SKILL.md)。保留仓库及脚本的相对位置。

## 交给谁做

向当前 Agent 提出具体要求，例如：

> 请用 Claude Code 只读评审登录模块，列出问题和依据。

主 Agent 整理任务目标、授权宿主、工作区和文件范围，再调用 owl-delegate。也可以由主 Agent 按任务难度查个人路由表。指定目标时只尝试该目标。

```yaml
low:
  - claude/your-small-model
  - codex/your-light-model
medium: []
high:
  - codex/your-large-model
```

将示例换成你实际可用的模型 ID。确认候选没有启动且不可用时，可以尝试下一项。宿主启动后遇到模型错误、超时或状态不明时，系统停止自动重派并交回调用方核实。

## 结果回来以后

主 Agent 核对结果和实际改动。同一任务需要追问时，可以续接原会话，避免重复发送没有变化的文件。是否属于同一任务由发起委派的主 Agent 根据任务卡或用户对话判断，owl-delegate 校验续接信息和权限。

看板任务和直接要求都可以交给 owl-delegate。Rail 看板与 owl-delegate 的跨仓自动联动尚未完成验证，不能假定每张卡都会自动委派。

[查看完整使用指南 →](docs/guide.md)　·　[查看 Skill 交接说明 →](SKILL.md)

<details>
<summary>命令行接口示例</summary>

以下示例展示只读请求、成功返回和空路由返回。完整的调用方式、权限及续接说明见[使用指南](docs/guide.md#委派一次任务)。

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

```json
{"version":1,"status":"unavailable","started":false,"stopped":true,"actual_model":null,"changed":[],"skipped":[],"error":"no eligible target"}
```

</details>
