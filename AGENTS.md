# owl-delegate 仓库路由（AGENTS.md）

> owl-delegate 是可独立安装的 Agent 委派 Skill 与 CLI。运行时仅使用 Python 3 标准库和已授权的宿主 CLI，无需 Rail 或看板。

| 路径 | 职责 |
| :--- | :--- |
| `SKILL.md` | 单次委派入口和交接约定 |
| `scripts/` | 模型发现、用户配置、路由与宿主命令适配 |
| `README.md` | 项目介绍和快速开始 |
| `docs/guide.md` | 完整使用说明和 v1 输入输出样例 |
| `pyproject.toml` 与 `uv.lock` | 开发环境与 pytest 配置 |
| `tests/` | 自动化单元测试 |
| `kanban/PLAN.md` & `kanban/BOARD.md` | 当前里程碑最新方案与任务看板 |
| `Makefile` | 本地极薄命令入口（`make check` / `make review`） |

## 安全红线（[SAFETY-LOCK]）
- 严禁未授权删改既有测试断言或注入 `skip`/`only`。
- 同错连续 3 次或累计失败 8 次由调度者熔断写入 `kanban/BOARD.md` 的 `Blocked` 列。

## 验收命令

- 运行 `uv sync --frozen` 后用 `make test`（`uv run pytest`），核对实际用例数。模拟 CLI 使用临时配置，避免调用真实模型。
- 使用 Rail 的开发环境可额外运行 `rail check --lang py` 和 `rail review --lang py`。
