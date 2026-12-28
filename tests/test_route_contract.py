from pathlib import Path

import routes
import test_dispatch as cli

env = cli.env


def test_comment_requires_separator(env):
    """模型名和注释之间缺少空格时，防止悄悄截断目标名称。

    应指出第二行配置错误，保留原表且不启动宿主。
    """
    config = Path(env["XDG_CONFIG_HOME"]) / "owl-delegate/routes.yaml"
    bad = "low:\n  - codex/model#suffix\nmedium: []\nhigh: []\n"
    config.write_text(bad)
    result = cli.invoke(env, cli.job(env), code=2)
    assert "line 2" in result["error"] and config.read_text() == bad
    assert not cli.calls(env)


def test_manual_order_comments_and_no_model_probe(env):
    """带注释的手填列表中有两个同端模型，防止重排或异常后擅自换人。

    解析应保留顺序。正常和异常两次都只调用首选，累计两次调用。
    """
    config = Path(env["XDG_CONFIG_HOME"]) / "owl-delegate/routes.yaml"
    config.write_text(
        "# full\nlow: # test\n  - codex/manual # first\n  - codex/other\nmedium: []\nhigh: []\n"
    )
    assert routes.load(config)["low"] == ["codex/manual", "codex/other"]
    result = cli.invoke(env, cli.job(env))
    assert result["target"] == "codex/manual"
    assert len(cli.calls(env)) == 1
    outcome = cli.invoke(dict(env, MODE="broken"), cli.job(env), code=5)
    assert outcome["target"] == "codex/manual" and len(cli.calls(env)) == 2
