<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md" lang="en">English</a> · <a href="https://github.com/owl-owo/owl-delegate/releases/tag/v0.1.0">v0.1.0 首个公开试用版</a>
</p>

<p align="center">
  <img src="assets/readme/hero.svg" width="100%" alt="owl-delegate 将指定范围的任务交给已授权的 Claude Code、Codex 或 Antigravity，再收回结果。">
</p>

用 **owl-delegate** 把一项任务交给已授权的 **Claude Code、Codex 或 Antigravity**，在当前对话中查看结果、继续追问。支持 Agent Skill 和命令行两种用法，默认只读，无需任务看板。

> 请用 owl-delegate 让 Codex 只读检查 `pyproject.toml`。这个项目最低支持哪个 Python 版本？请引用配置原文。

**Python 3.9**。依据是 [pyproject.toml](pyproject.toml) 中的 `requires-python = ">=3.9"`。

## 快速开始

在 macOS 或 Linux 上准备 Python 3.9+，通过 CC Switch 全局安装 `owl-owo/owl-delegate`，然后在任意目录运行一次。

```sh
curl -fsSL https://raw.githubusercontent.com/owl-owo/owl-delegate/main/init.sh | sh
```

脚本会核对本机 Skill 版本。若提示版本不符，请先在 CC Switch 更新 Skill，再运行上面的命令。用 `owl-delegate --version` 查看版本。

首次初始化或三档全空时，Agent 会用一次请求生成路由，可能消耗额度。已有分档会保留。若提示 PATH 已更新，请打开新终端。[其他安装目录与离线用法](docs/guide.md#安装与卸载)

## 在终端直接试一次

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

## 如何选择模型

查看默认模型、各档候选顺序和配置文件路径。自动分档时，每档从每个有候选的宿主选一个模型。首选宿主无法启动时，`--tier` 会按顺序尝试其他宿主。

```sh
owl-delegate route
```

需要手动选模型时，以下两种参数选一个，方括号内换成实际值。

```text
owl-delegate run (--target [宿主/模型] | --tier [low|medium|high]) < request.json
```

`--target` 直接点名模型，`--tier` 按难度查表。[填写路由表](docs/guide.md#配置) · [request.json 示例](docs/guide.md#委派一次任务)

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
  "permission": "read-only"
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
