# owl-delegate 测试总纲

从下面的表格找到要看的行为，再打开对应文件。每个测试函数开头都写了它要防什么错误、在什么情况下运行、预期看到什么。也可以直接让 pytest 列出这些说明。

## 查看和运行

在仓库根目录执行。首次准备环境用 `uv sync --frozen`。日常测试使用临时目录、临时配置和模拟宿主，无需登录模型账号。

| 想做什么 | 命令 |
| --- | --- |
| 浏览全部测试的中文说明，不执行测试 | `uv run pytest --collect-only -vv` |
| 只查看用例标识和数量 | `uv run pytest --collect-only -q` |
| 只看文件范围相关的说明 | `uv run pytest --collect-only -vv tests/test_file_scope.py` |
| 跑一组续接授权对照 | `uv run pytest -q tests/test_file_scope.py::test_resume_digest_path_must_be_in_scope` |
| 运行全部离线测试 | `make test` |

同一个函数可以用多组输入运行。用例名末尾的方括号标出本次输入，所以收集到的用例数通常比函数数多。

## 按行为查找

| 场景 | 测试要发现什么错误 | 从哪里看 |
| --- | --- | --- |
| 独立安装 | 装错目录、覆盖已有命令、重复修改启动文件，或者脱离开发工具和看板后无法运行 | [安装脚本](test_init.py) · [独立运行](test_dispatch.py) |
| 发现与配置 | 一个宿主探测失败拖累其他宿主，自动分档漏掉候选宿主，或初始化覆盖手填顺序 | [模型发现与配置](test_routes.py) · [分档与迁移](test_init_routing.py) · [配置语法与顺序](test_route_contract.py) |
| 路由与派发 | 默认目标被替换、点名仍依赖个人表，或宿主已经启动却又派发一次 | [默认目标](test_default_run.py) · [按档与点名](test_dispatch.py) · [手填备用顺序](test_route_contract.py) |
| 文件权限 | 发出隐藏文件、链接内容或超限材料，目录获得写权限，或只读请求改了文件 | [路径与目录](test_dispatch.py) · [文件范围与只读保护](test_file_scope.py) |
| 宿主适配 | 正文进入命令行参数，调用缺少预期限制，或把不完整的响应当作成功 | [三个宿主的模拟调用](test_runners.py) · [Codex 续接参数](test_codex_resume.py) |
| 结果与写回 | 写入未授权文件、覆盖本地改动、采用混杂的结果，或漏报中断前已写的文件 | [写入与冲突](test_dispatch.py) · [回执与部分写入](test_result_integrity.py) |
| 会话续接 | 换任务仍沿用旧会话、重复发送未变文件、漏报移除路径，或让摘要扩大授权 | [会话条件](test_dispatch.py) · [增量与旧会话](test_resume.py) · [摘要范围](test_file_scope.py) |
| 异常与并发 | 超时后继续重派、同一任务重复启动，或某个任务留下的文件影响其他任务 | [派发次数](test_dispatch.py) · [异常状态](test_runners.py) · [工作区与任务隔离](test_task_isolation.py) |

测试工具本身也有保护。[清理脚本测试](test_clean.py) 检查重复清理、链接和陌生文件保护、临时目录回收及测试退出码。

## 怎样读一条测试

想知道超时后会不会重复派发，可以查找 `test_no_retry_after_start`。这个名字出现在两个文件中，两处检查的环节不同。

- [宿主适配测试](test_runners.py) 检查单次调用返回什么状态。超时应返回 `unknown`。
- [派发测试](test_dispatch.py) 检查调用记录。即使有备用目标，启动后超时也只应调用一次。

如果想确认是否发生二次派发，直接看调用次数。仅靠返回状态无法回答这个问题。

新增测试时，尽量只改变一个会影响结果的条件。函数说明写清场景、目的和可观察的结果，新文件在表格中补上入口。公开行为约定见[使用指南](../docs/guide.md)。

离线测试可以检查发出的参数和程序如何处理模拟回执。真实账号权限、模型可用性和提示词效果需要另行验证。[真实宿主冒烟脚本](smoke_live.py) 可能消耗额度，不由 pytest 自动运行。
