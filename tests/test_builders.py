"""Local validation of QQ keyboard permissions, button actions and article cards."""

import pytest

from qqbot import article_card, button, keyboard


def test_grouped_callbacks_confirmation_and_restricted_audience():
    target = {"type": 0, "specify_user_ids": ["owner"]}
    confirm = button(
        "继续",
        "next",
        id="next",
        permission=target,
        group_id="choice",
        modal={"content": "确认继续？", "confirm_text": "确定", "cancel_text": "取消"},
        visited_label="已继续",
    )
    assert confirm["render_data"] == {"label": "继续", "visited_label": "已继续", "style": 1}
    assert confirm["group_id"] == "choice"
    assert confirm["action"]["permission"] == target
    assert confirm["action"]["modal"]["content"] == "确认继续？"
    assert confirm["action"]["unsupport_tips"]
    picker = button("选图", "/image", action="command", anchor=1, reply=False)
    assert picker["action"]["anchor"] == 1
    assert picker["action"]["reply"] is False
    assert picker["render_data"]["visited_label"] == "选图"
    link = button(
        "打开",
        "https://example.org",
        action="link",
        permission={"type": 3, "specify_role_ids": ["5"]},
    )
    assert link["action"]["type"] == 0
    assert link["action"]["permission"]["specify_role_ids"] == ["5"]
    assert len(keyboard([confirm], [picker, link])["content"]["rows"]) == 2


@pytest.mark.parametrize(
    "params",
    [
        {"label": ""},
        {"label": "x" * 11},
        {"data": ""},
        {"permission": {}},
        {"permission": {"type": True}},
        {"permission": {"type": 0, "specify_user_ids": []}},
        {"permission": {"type": 3}},
        {"action": "unknown"},
        {"action": "link", "group_id": "choice"},
        {"enter": True},
        {"action": "command", "anchor": 1, "enter": True},
        {"modal": {"content": "x" * 41}},
        {"modal": {"content": "ok", "cancel_text": "x" * 5}},
        {"modal": {"content": "ok", "confirm_text": "x" * 5}},
    ],
)
def test_builder_rejects_malformed_actions_and_never_broadens_permissions(params):
    with pytest.raises(ValueError):
        button(**{"label": "开始", "data": "start", **params})


def test_keyboard_requires_unique_ids_and_bounded_rows():
    item = button("开始", "start", id="start")
    for rows in [(), ([],), ([item], [item]), ([item] * 6,), ([item],) * 6]:
        with pytest.raises(ValueError):
            keyboard(*rows)


def test_article_card_limits_apply_to_text_and_both_links():
    url = "https://example.org"
    for title, description, link, image in [
        ("", "a", url, url),
        ("ok", "a" * 201, url, url),
        ("ok", "a", "http://example.org", url),
        ("ok", "a", url, url + "/" + "x" * 1024),
    ]:
        with pytest.raises(ValueError):
            article_card(title, description, url=link, pic_url=image)
