"""Public JSON schemas. Responses are ordinary dicts and retain unknown fields."""

from enum import IntEnum
from typing import Any, Literal, NotRequired, Required, TypedDict


class FileType(IntEnum):
    IMAGE = 1
    VIDEO = 2
    VOICE = 3
    FILE = 4


class MessageType(IntEnum):
    TEXT = 0
    MARKDOWN = 2
    INPUT_NOTIFY = 6
    MEDIA = 7
    CARD = 8


class InteractionCode(IntEnum):
    SUCCESS = 0
    FAILED = 1
    TOO_FREQUENT = 2
    DUPLICATE = 3
    FORBIDDEN = 4
    ADMIN_ONLY = 5


class StreamState(IntEnum):
    GENERATING = 1
    FINISHED = 10
    SUGGESTING = 11
    COMPLETED = 20


class AudioStatus(IntEnum):
    START = 0
    PAUSE = 1
    RESUME = 2
    STOP = 3


class ThreadFormat(IntEnum):
    TEXT = 1
    HTML = 2
    MARKDOWN = 3
    JSON = 4


class User(TypedDict, total=False):
    id: str
    username: str
    avatar: str
    bot: bool
    union_openid: str
    union_user_account: str
    share_url: str
    welcome_msg: str
    allow_proactive_msg: bool


class ShareData(TypedDict):
    url: str


class ShareLink(TypedDict):
    data: ShareData


class GatewayInfo(TypedDict):
    url: str


class SessionStartLimit(TypedDict):
    total: int
    remaining: int
    reset_after: int
    max_concurrency: int


class BotGatewayInfo(GatewayInfo):
    shards: int
    session_start_limit: SessionStartLimit


class MarkdownParam(TypedDict):
    key: str
    values: list[str]


class Markdown(TypedDict, total=False):
    content: str
    force_verify_image_resource: bool
    template_id: int
    custom_template_id: str
    params: list[MarkdownParam]


class ButtonRender(TypedDict):
    label: str
    visited_label: NotRequired[str]
    style: NotRequired[int]


class ButtonPermission(TypedDict):
    type: int
    specify_user_ids: NotRequired[list[str]]
    specify_role_ids: NotRequired[list[str]]


class ButtonModal(TypedDict):
    content: str
    confirm_text: NotRequired[str]
    cancel_text: NotRequired[str]


class ButtonAction(TypedDict, total=False):
    type: Required[int]
    data: str
    permission: ButtonPermission
    unsupport_tips: str
    enter: bool
    reply: bool
    anchor: int
    modal: ButtonModal


class Button(TypedDict):
    id: NotRequired[str]
    render_data: ButtonRender
    action: ButtonAction
    group_id: NotRequired[str]


class ButtonRow(TypedDict):
    buttons: list[Button]


class KeyboardContent(TypedDict):
    rows: list[ButtonRow]


class Keyboard(TypedDict, total=False):
    id: str
    content: KeyboardContent


class CardContent(TypedDict):
    title: str
    description: str
    url: str
    pic_url: str


class Card(TypedDict):
    type: Literal["tuwen"]
    content: CardContent


class SuggestPrompt(TypedDict):
    text: str


class InputNotify(TypedDict):
    input_type: int
    input_second: int


class Reference(TypedDict):
    message_id: str
    ignore_get_message_error: NotRequired[bool]


class Media(TypedDict):
    file_info: str


class UploadedFile(Media, total=False):
    file_uuid: str
    ttl: int
    id: str
    raw_url: str


class UploadPart(TypedDict):
    index: int
    presigned_url: str
    block_size: NotRequired[str]


class UploadConfig(TypedDict, total=False):
    concurrency: int
    retry_timeout: int
    retry_delay: int


class PreparedUpload(TypedDict):
    upload_id: str
    block_size: str
    parts: list[UploadPart]
    upload_config: NotRequired[UploadConfig]


class PreparedImage(TypedDict):
    upload_id: str
    presigned_url: str
    expires_in: int


class MediaImage(TypedDict, total=False):
    image_id: str
    url: str
    ttl: int
    preview_url: str
    file_name: str
    created_at: int
    expires_at: int


class CursorPage(TypedDict, total=False):
    next_cursor: str


class ImagesPage(CursorPage):
    images: list[MediaImage]
    total: int


class MessageExtInfo(TypedDict, total=False):
    ref_idx: str


class MessageReceipt(TypedDict, total=False):
    id: str
    timestamp: str
    ext_info: MessageExtInfo
    remain_msg_len: int
    channel_id: str
    guild_id: str
    content: str
    author: User
    # A pending guild audit may return a code and audit_id instead of a message ID.
    code: int
    message: str
    data: dict[str, Any]


class DMSession(TypedDict):
    guild_id: str
    channel_id: str
    create_time: str


StreamMode = Literal["append", "replace"]
ContentType = Literal["text", "markdown"]


class GroupInfo(TypedDict, total=False):
    group_openid: str
    group_name: str
    group_finger_memo: str
    group_class_text: str
    group_tags: list[str]
    group_member_num: int
    union_group_openid: str
    owner_openid: str
    owner_union_openid: str


class GroupPermission(TypedDict):
    permission: str
    group_authorized: bool


class GroupBotState(TypedDict, total=False):
    member_openid: str
    joined_at: str
    allow_proactive_msg: bool
    recv_msg_setting: str
    member_role: str
    admin_permissions: list[GroupPermission]


class GroupMember(TypedDict, total=False):
    member_openid: str
    username: str
    member_role: str
    bot: bool
    joined_at: str
    union_openid: str


class MembersPage(CursorPage):
    members: list[GroupMember]


class Announcement(TypedDict, total=False):
    content: str
    publish_time: str
    pinned: bool
    publisher_openid: str
    publisher_name: str
    read_count: int
    images: list[str]
    type: str


class AnnouncementsPage(CursorPage):
    announces: list[Announcement]


class ReviewQA(TypedDict, total=False):
    question: str
    answer: str


class VerifyInfo(TypedDict, total=False):
    method: Literal["verify_message", "admin_review_qa"]
    verify_message: str
    review_qa_list: list[ReviewQA]


class AutoApproved(TypedDict, total=False):
    strategy_id: str


class JoinRequest(TypedDict, total=False):
    join_request_id: str
    risk_tips: str
    union_openid: str
    member_openid: str
    username: str
    apply_at: str
    apply_source: str
    invited_by: str
    bot: bool
    verify_info: VerifyInfo


class JoinRequestsPage(CursorPage):
    list: list[JoinRequest]


class BlacklistUser(TypedDict, total=False):
    member_openid: str
    username: str
    banned_at: str
    union_openid: str
    bot: bool


class BlacklistPage(CursorPage):
    users: list[BlacklistUser]


class BlacklistResult(TypedDict, total=False):
    fail_openids: list[str]


class RemovalResult(TypedDict):
    remove_members_result: str


class MuteChange(TypedDict):
    op: Literal["add", "update", "del"]
    member_openid: str
    mute_expire_at: NotRequired[str]


class MemberMute(TypedDict, total=False):
    member_openid: str
    mute_expire_at: str
    username: str
    union_openid: str


class MuteScheduleRule(TypedDict, total=False):
    task_id: str
    start_at: str
    end_at: str
    enabled: bool


class MuteRecurringRule(TypedDict, total=False):
    task_id: str
    weekdays: list[int]
    start_time: str
    end_time: str
    enabled: bool


class GlobalMuteRule(TypedDict, total=False):
    mode: Literal["none", "always", "schedule"]
    schedule_rules: list[MuteScheduleRule]
    recurring_rules: list[MuteRecurringRule]


class MuteSettings(TypedDict, total=False):
    global_rule: GlobalMuteRule
    members: list[MemberMute]


Operation = Literal["add", "del"]
Switch = Literal["on", "off"]


class GroupAction(TypedDict):
    op: Operation
    group_openids: NotRequired[list[str]]
    group_ids: NotRequired[list[int]]


class ApprovalStrategy(TypedDict, total=False):
    strategy_id: str
    group_openids: list[str]
    group_ids: list[int]
    whitelist_user_count: int
    is_enable: Switch
    expire_at: str
    created_at: str
    updated_at: str
    remark: str


class StrategiesPage(CursorPage):
    strategies: list[ApprovalStrategy]


class MenuSwitch(TypedDict):
    switch_id: str
    default: bool


class SubMenuItem(TypedDict):
    name: str
    type: Literal["send_message", "link"]
    send_message: NotRequired[str]
    link: NotRequired[str]


class MenuItem(TypedDict):
    name: str
    type: Literal["switch", "send_message", "link", "menu"]
    sub_menu_items: NotRequired[list[SubMenuItem]]
    send_message: NotRequired[str]
    link: NotRequired[str]
    switch: NotRequired[MenuSwitch]


class MenuConfig(TypedDict):
    items: list[MenuItem]


class Version(TypedDict):
    version: int


class MenuResult(TypedDict, total=False):
    menu: MenuConfig | None
    version: int


Scope = Literal["c2c", "group", "channel", "dm"]
TargetType = Literal["all", "specific"]


class PanelItem(TypedDict):
    name: str
    type: Literal["command", "link"]
    desc: NotRequired[str]
    only_admin: NotRequired[bool]
    link: NotRequired[str]


class Panel(TypedDict):
    items: list[PanelItem]
    remark: NotRequired[str]
    version: NotRequired[int]


class PanelID(TypedDict):
    panel_id: str


class PanelRecord(PanelID, total=False):
    scope: Scope
    target_type: TargetType
    panel: Panel
    created_at: str
    updated_at: str
    version: int
    user_openids: list[str]
    group_openids: list[str]


class PanelsPage(CursorPage):
    records: list[PanelRecord]
    is_end: NotRequired[bool]


class Guild(TypedDict, total=False):
    id: str
    name: str
    icon: str
    owner: bool
    owner_id: str
    joined_at: str
    member_count: int
    max_members: int
    description: str


class Channel(TypedDict, total=False):
    id: str
    guild_id: str
    name: str
    type: int
    sub_type: int
    position: int
    parent_id: str
    owner_id: str
    private_type: int
    speak_permission: int
    application_id: str
    permissions: str


class GuildMember(TypedDict, total=False):
    user: User
    nick: str
    roles: list[str]
    joined_at: str


class RoleMembers(TypedDict):
    data: list[GuildMember]
    next: str


class Role(TypedDict, total=False):
    id: str
    name: str
    color: int
    hoist: int
    number: int
    member_limit: int


class Roles(TypedDict):
    guild_id: str
    roles: list[Role]
    role_num_limit: str


class RoleResult(TypedDict):
    guild_id: NotRequired[str]
    role_id: str
    role: Role


class Permissions(TypedDict, total=False):
    channel_id: str
    user_id: str
    role_id: str
    permissions: str


class Pins(TypedDict, total=False):
    guild_id: str
    channel_id: str
    message_ids: list[str]


class ThreadInfo(TypedDict, total=False):
    thread_id: str
    title: str
    content: str
    date_time: str


class Thread(TypedDict, total=False):
    guild_id: str
    channel_id: str
    author_id: str
    thread_info: ThreadInfo


class Threads(TypedDict):
    threads: list[Thread]
    is_finish: int


class ThreadResult(TypedDict):
    task_id: str
    create_time: str


class MessageSettings(TypedDict, total=False):
    disable_create_dm: bool
    disable_push_msg: bool
    channel_ids: list[str]
    channel_push_max_num: int


class MutedMembers(TypedDict):
    user_ids: list[str]


class APIIdentify(TypedDict):
    path: str
    method: str


class APIPermission(APIIdentify):
    desc: str
    auth_status: int


class APIPermissions(TypedDict):
    apis: list[APIPermission]


class PermissionDemand(TypedDict, total=False):
    guild_id: str
    channel_id: str
    api_identify: APIIdentify
    title: str
    desc: str


class OnlineCount(TypedDict):
    online_nums: int


class ThreadDetail(TypedDict):
    thread: Thread


class ReactionUsers(TypedDict, total=False):
    users: list[User]
    cookie: str
    is_end: bool
