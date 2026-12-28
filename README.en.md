<p align="center">
  <a href="README.md" lang="zh-CN">简体中文</a> · <strong>English</strong> · <a href="https://github.com/owl-owo/owl-delegate/releases/tag/v0.1.0">v0.1.0 First public preview</a>
</p>

<p align="center">
  <img src="assets/readme/hero-en.svg" width="100%" alt="owl-delegate sends a scoped task to an authorized Claude Code, Codex, or Antigravity CLI and returns the result.">
</p>

Use **owl-delegate** to send one task to **Claude Code, Codex, or Antigravity** and follow up in the same conversation. It works as an agent skill or CLI. Tasks are read-only by default and need no task board.

> Use owl-delegate to have Codex read only `pyproject.toml`. What’s the minimum supported Python version? Quote the setting.

**Python 3.9**, as specified by `requires-python = ">=3.9"` in [pyproject.toml](pyproject.toml).

## Quick start

On macOS or Linux, install Python 3.9+ and use CC Switch to install `owl-owo/owl-delegate` globally. Run this once from any directory.

```sh
curl -fsSL https://raw.githubusercontent.com/owl-owo/owl-delegate/main/init.sh | sh
```

The script checks the installed skill version. If it reports a mismatch, update the skill in CC Switch and rerun the command. Check the version with `owl-delegate --version`.

On first setup or when all tiers are empty, an agent suggests routes in one request that may use credits. Existing routes are preserved. If PATH changed, open a new terminal. [Other install locations and offline setup](docs/guide.md#安装与卸载) (Chinese)

## Try it in the terminal

Run this from the project root. This read-only request sends `pyproject.toml` to the default model and may use credits.

```sh
owl-delegate run <<'EOF'
{
  "task": "What is the minimum Python version? Quote the setting.",
  "scope": ["pyproject.toml"]
}
EOF
```

Look for the selected model in `target` and the answer in `result`. This request uses `default` in `routes.yaml`.

## Choose a model

Show the default model, ranked routes, and configuration path. Each generated tier picks one model per host with a listed candidate. If the preferred host cannot start, `--tier` tries the next host in order.

```sh
owl-delegate route
```

To override the default, choose one option and replace the bracketed value.

```text
owl-delegate run (--target [host/model] | --tier [low|medium|high]) < request.json
```

`--target` selects a model directly. `--tier` looks up a difficulty level in your routes. [Configure routes](docs/guide.md#配置) · [Sample request.json](docs/guide.md#委派一次任务) (Chinese)

## Ask a follow-up

> Continue the same session. Does that version requirement apply to the project itself or just its development dependencies? Show the evidence.

The agent that delegated the task checks the answer and any file changes. If the task, target, workspace, file scope, and permissions stay the same, it can use the returned `resume` object to continue the session without resending unchanged files. Start a fresh session for an independent review.

All three CLIs passed a [read-only task and session resume check](docs/guide.md#真实宿主冒烟测试) (Chinese). Model availability depends on your local configuration and account.

<details>
<summary>JSON examples for CLI integrations</summary>

**Read-only request** · Review a sample file named `a.txt`.

```json
{
  "version": 1,
  "task_id": "review-01",
  "task": "Review a.txt for ambiguous wording. Identify unclear sentences and explain why.",
  "workspace": "/absolute/project",
  "scope": ["a.txt"],
  "permission": "read-only"
}
```

**Successful response** · Save `resume` for a follow-up.

```json
{
  "version": 1,
  "status": "completed",
  "started": true,
  "stopped": true,
  "target": "codex/example-large",
  "actual_model": null,
  "result": "The second sentence does not specify a time frame.",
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

**Empty tier** · No candidate was available, so no host started.

```json
{"version":1,"status":"unavailable","started":false,"stopped":true,"actual_model":null,"changed":[],"skipped":[],"error":"no eligible target"}
```

</details>

Further reading in Chinese · [User guide](docs/guide.md) · [Request and response examples](docs/guide.md#委派一次任务) · [Skill instructions](SKILL.md)
