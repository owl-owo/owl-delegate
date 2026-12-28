<p align="center">
  <a href="README.md" lang="zh-CN">简体中文</a> · <strong>English</strong>
</p>

<p align="center">
  <img src="assets/readme/hero-en.svg" width="100%" alt="owl-delegate sends a scoped task to an authorized Claude Code, Codex, or Antigravity CLI and returns the result.">
</p>

Use **owl-delegate** to send one task to **Claude Code, Codex, or Antigravity** and follow up in the same conversation. It works as an agent skill or CLI. Tasks are read-only by default and need no task board.

> Use owl-delegate to have Codex read only `pyproject.toml`. What’s the minimum supported Python version? Quote the setting.

**Python 3.9**, as specified by `requires-python = ">=3.9"` in [pyproject.toml](pyproject.toml).

## Quick start

On macOS or Linux, install Python 3.9+ and sign in to at least one supported CLI. From the repository root, run these commands to install `owl-delegate`. If the command link already exists, check the [upgrade instructions](docs/guide.md#已有安装如何升级) first.

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/scripts/owl_delegate.py" "$HOME/.local/bin/owl-delegate"
export PATH="$HOME/.local/bin:$PATH"
owl-delegate init
```

`init` lists the models it can discover locally. It creates an empty routing table on first use and preserves existing settings. Supply Claude Code model IDs manually.

**In a conversation**, have your agent load [SKILL.md](SKILL.md) and try the prompt above with a model ID you can use. Naming a target lets you skip route setup. If you use a different CLI, replace Codex with its name.

<details>
<summary><strong>Try it directly in the terminal</strong></summary>

Replace `your-model` with a Codex model ID available to your account. Run this from the repository root. It sends the task and the specified file contents to the model and may use paid credits.

```sh
owl-delegate run --target codex/your-model <<EOF
{
  "version": 1,
  "task": "What is the minimum Python version? Quote the setting.",
  "workspace": "$PWD",
  "scope": ["pyproject.toml"],
  "permission": "read-only",
  "hosts": ["codex"]
}
EOF
```

When the JSON response has `status` set to `completed`, check `result` against the original file. For persistent setup, see [installation and removal](docs/guide.md#安装与卸载) (Chinese).

</details>

## Choose a model

- **Direct target** — Use `--target` to try exactly one host and model.
- **By difficulty** — Use `--tier` with `low`, `medium`, or `high` to try authorized candidates in the order you set.

Find the configuration file with `owl-delegate route --path`. Replace the example model IDs with ones you can use, save the file, and run `owl-delegate route` to check the order.

```yaml
low:
  - codex/your-model
  - claude/your-model
medium: []
high: []
```

Each task needs its own authorization. The CLI tries the next candidate only if the current one lacks authorization or is unavailable and has not started. After launch, errors and timeouts stop automatic retries.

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
  "permission": "read-only",
  "hosts": ["codex", "claude"]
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
