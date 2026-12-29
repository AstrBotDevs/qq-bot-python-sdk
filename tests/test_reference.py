"""Keep the event reference, examples and maintenance checks aligned with the package."""

import ast
import re
from pathlib import Path

from qqbot import EventType, Intents, parse_event
from tools.check_reference import Content, inventory, parameter_names, table_fields

ROOT = Path(__file__).resolve().parents[1]


def test_event_reference_types_intents_and_public_imports():
    import qqbot

    text = (ROOT / "docs/events.md").read_text(encoding="utf-8")
    documented = set()
    intent = None
    for line in text.splitlines():
        if match := re.match(r"\x60Intents\.(\w+)\x60", line):
            intent = Intents[match[1]]
        if match := re.match(r"\| \[\x60(\w+)\x60\].+? \| \x60(\w+)\x60 \|", line):
            name, model = match.groups()
            assert name not in documented
            documented.add(name)
            assert EventType[name].intent == intent
            instance = parse_event({"op": 0, "t": name, "d": {}})
            assert type(instance) is getattr(qqbot, model)
    assert documented == set(EventType)


def test_code_blocks_and_document_links():
    for doc in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
        text = doc.read_text(encoding="utf-8")
        for source in re.findall(r"\x60{3}python\n(.*?)\x60{3}", text, flags=re.S):
            compile(source, str(doc), "exec", ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        for target in re.findall(r"\]\(([^)]+)\)", text):
            if not target.startswith(("https://", "http://", "#")):
                assert (doc.parent / target.split("#")[0]).is_file(), (doc, target)


def test_document_scanner_skips_sunset_routes_and_nested_parameters():
    page = Content("""
        <p>obsolete navigation link</p>
        <div class="theme-default-content">
            <h1>Send</h1>
            <table><tr><td>HTTP Method</td><td>POST</td></tr>
            <tr><td>HTTP URL</td><td>/v2/users/{user_openid}/messages</td></tr></table>
            <h3>路径参数</h3><table><tr><td>user_openid</td><td>string</td></tr></table>
            <h3>请求体</h3><table><tr><td>markdown</td><td>MessageMarkdown</td></tr></table>
            <h3>MessageMarkdown</h3><table><tr><td>content</td><td>string</td></tr></table>
        </div>
    """).text
    assert parameter_names(table_fields(page)) == {"user_openid", "markdown"}
    routes, events = inventory(
        {
            "autogen/api/send.html": page,
            "server-inter/gone.html": "公告【已下线】\nDELETE /removed/{id}",
            "server-inter/current.html": "test\nGET /users/@me",
            "dev-prepare/event-emit/payload.html": "INTERACTION (1 << 26)\n - INTERACTION_CREATE",
            "autogen/event/join.html": "入群\n事件名 | GROUP_JOIN_REQUEST\nIntent | GROUP_MEMBER_EVENT (1<<24)",
        }
    )
    assert routes == {"POST /v2/users/{user_openid}/messages", "GET /users/@me"}
    assert events == {"INTERACTION_CREATE": 1 << 26, "GROUP_JOIN_REQUEST": 1 << 24}


def test_checker_detects_new_upstream_arguments_and_return_fields():
    from tools.check_reference import check_parameters

    docs = (
        "[用户](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/user.html) | `users.get`"
    )
    page = """
    # 路径参数
    user_openid | string | 是
    # 响应体
    id | string | 用户 ID
    username | string | 名称
    Action
    type | integer | 按钮类型
    click_limit | integer | 【已废弃】
    """
    check = check_parameters(docs, {"autogen/api/user.html": page})
    assert check.arguments == 1
    assert check.responses == 2
    assert check.nested == {("Action", "type")}
    assert not check.problems
    changed = (
        page
        + """
    new_action | string | 值
    # 请求体
    extra | boolean | 是
    # 响应体
    new_profile | string | 值
    """
    )
    failed = check_parameters(docs, {"autogen/api/user.html": changed})
    assert len(failed.problems) == 3
    for name in ("new_action", "extra", "new_profile"):
        assert any("users.get" in reason and name in reason for reason in failed.problems)


def test_type_metadata_matches_optional_keys_and_nested_responses():
    from typing import get_args, get_type_hints

    from qqbot import types

    assert types.ButtonAction.__required_keys__ == {"type"}
    assert types.MenuItem.__required_keys__ == {"name", "type"}
    assert "version" in types.MenuResult.__optional_keys__
    assert get_type_hints(types.JoinRequest)["verify_info"] is types.VerifyInfo
    assert get_args(get_type_hints(types.VerifyInfo)["review_qa_list"]) == (types.ReviewQA,)
    assert get_type_hints(types.MuteSettings)["global_rule"] is types.GlobalMuteRule
