<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md" lang="en">English</a>
</p>

<p align="center">
  <img src="assets/readme/hero.svg" width="100%" alt="owl-delegate 将指定范围的任务交给已授权的 Claude Code、Codex 或 Antigravity，再收回结果。">
</p>

用 **owl-delegate** 把一项任务交给已授权的 **Claude Code、Codex 或 Antigravity**，在当前对话中查看结果、继续追问。支持 Agent Skill 和命令行两种用法，默认只读，无需任务看板。

> 请用 owl-delegate 让 Codex 只读检查 `pyproject.toml`。这个项目最低支持哪个 Python 版本？请引用配置原文。

**Python 3.9**。依据是 [pyproject.toml](pyproject.toml) 中的 `requires-python = ">=3.9"`。

## 快速开始

在 macOS 或 Linux 上准备 Python 3.9+，用 CC Switch 全局安装 `owl-owo/owl-delegate`。如果已通过 NPX 或 curl 把 Skill 放在[支持的目录](docs/guide.md#安装与卸载)，可以直接继续。

**首次使用**，在任意目录运行一条命令。它下载并执行固定版本的[初始化脚本](init.sh)，使用本机已安装的 Skill。

```sh
curl -fsSL https://raw.githubusercontent.com/owl-owo/owl-delegate/5c7e7834b495c5e047cf02116f4fcc969abab23d/init.sh | sh
```

脚本会注册 `owl-delegate`、列出可发现的模型，并在首次运行时创建空路由表。若脚本提示已更新 Bash 或 Zsh 的 PATH，请打开新终端。以后运行 `owl-delegate init` 即可重新探测，已有配置会保留。

委派前请登录至少一个目标 CLI。Claude Code 的模型 ID 需手动提供。[离线初始化、升级与卸载](docs/guide.md#安装与卸载)

**在对话中试用**　让当前 Agent 加载 [SKILL.md](SKILL.md)，再发送上面的示例，并附上可用的模型 ID。指定目标时无需填写路由表。也可以把 Codex 换成你已登录的其他 CLI。

<details>
<summary><strong>在终端直接试一次</strong></summary>

把 `your-model` 换成账号可用的 Codex 模型 ID。在含有可分享的 `pyproject.toml` 的项目根目录运行，命令会将任务和指定文件的内容发给模型，可能消耗额度。

```sh
owl-delegate run --target codex/your-model <<EOF
{
  "version": 1,
  "task": "最低支持哪个 Python 版本？请引用配置原文。",
  "workspace": "$PWD",
  "scope": ["pyproject.toml"],
  "permission": "read-only",
  "hosts": ["codex"]
}
EOF
```

返回的 JSON 中，`status` 为 `completed` 时查看 `result`，对照原文件核实答案。

</details>

## 如何选择模型

- **指定目标**　用 `--target` 指定一个宿主和模型，只尝试这一个目标。
- **按难度选择**　用 `--tier` 选择 `low`、`medium` 或 `high`，按个人路由表中的顺序尝试已授权的候选。

用 `owl-delegate route --path` 找到配置文件。将示例中的模型 ID 换成实际可用的 ID，保存后运行 `owl-delegate route` 核对顺序。

```yaml
low:
  - codex/your-model
  - claude/your-model
medium: []
high: []
```

路由表只决定顺序，每次委派都要明确授权。只有候选未获授权，或确认不可用且尚未启动，才会尝试下一项。宿主启动后遇到错误或超时，工具会停止自动重派。

## 继续追问

> 继续刚才的会话。这个版本要求适用于项目本身，还是只适用于开发依赖？请说明依据。

发起委派的 Agent 负责核对结果和实际改动。任务、目标、工作区、文件范围和权限不变时，可以用返回的 `resume` 续接原会话，避免重发未变化的文件。需要独立评审时，请另开会话。

三个 CLI 均已通过[只读任务和原会话续接测试](docs/guide.md#真实宿主冒烟测试)。实际可用的模型取决于本机配置和账号权限。

<details>
<summary>接入 CLI 时的 JSON 示例</summary>

**只读请求** · 以评审示例文件 `a.txt` 为例。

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

**成功返回** · 保存 `resume` 供后续追问使用。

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

**空档位** · 该档没有候选，未启动任何宿主。

```json
{"version":1,"status":"unavailable","started":false,"stopped":true,"actual_model":null,"changed":[],"skipped":[],"error":"no eligible target"}
```

</details>

[完整使用指南](docs/guide.md) · [请求与返回示例](docs/guide.md#委派一次任务) · [Skill 交接说明](SKILL.md)
