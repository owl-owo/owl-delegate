"""Codex exec 0.180 rejects fresh-thread options on resume."""

import runners


def test_codex_fresh_and_resume_use_compatible_restrictions():
    """区分 Codex 新会话和续接参数，避免续接报错或丢失限制。

    两种调用均保留只读和工具限制。续接应禁用记忆及多代理，并携带原会话号。
    """
    fresh, _ = runners._codex("sample", "read", "")
    resumed, _ = runners._codex("sample", "recall", "abc123")
    for flag in ("--no-subagents", "--no-read-memories"):
        assert flag in fresh and flag not in resumed
    for args in (fresh, resumed):
        assert args[args.index("--sandbox") + 1] == "read-only"
        assert "--ignore-user-config" in args and 'web_search="disabled"' in args
        assert ("--disable", "shell_tool") in list(zip(args, args[1:]))
    disabled = {resumed[i + 1] for i, arg in enumerate(resumed) if arg == "--disable"}
    assert {"memories", "multi_agent", "multi_agent_v2"} <= disabled
    assert resumed[-3:] == ["resume", "abc123", "-"]
