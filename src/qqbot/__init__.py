"""Async Python SDK for QQ Bot."""

from importlib.metadata import version

from ._http import Credentials
from .api.messages import C2CStream
from .builders import article_card, button, keyboard
from .client import Client
from .errors import (
    APIError,
    AuthenticationError,
    GatewayError,
    ProtocolError,
    QQError,
    RateLimitError,
    RegistrationError,
    RegistrationExpired,
    TransportError,
    UploadError,
)
from .events import (
    Attachment,
    Author,
    C2CMessage,
    ChannelMessage,
    DirectMessage,
    Event,
    GroupMessage,
    Interaction,
    Message,
    MessageReference,
    parse_event,
)
from .intents import EventType, Intents
from .registration import BindResult, BindStatus, BindTask, BotRegistration, BoundBot
from .types import (
    AudioStatus,
    FileType,
    InteractionCode,
    MessageType,
    StreamState,
    ThreadFormat,
)
from .webhook import Webhook, WebhookResponse, verify_signature
from .websocket import ReconnectInfo, WebSocket, WebSocketOptions

__version__ = version("qq-bot-python-sdk")

__all__ = [
    "APIError",
    "Attachment",
    "AudioStatus",
    "AuthenticationError",
    "Author",
    "BindResult",
    "BindStatus",
    "BindTask",
    "BotRegistration",
    "BoundBot",
    "C2CMessage",
    "C2CStream",
    "ChannelMessage",
    "Client",
    "Credentials",
    "DirectMessage",
    "Event",
    "EventType",
    "FileType",
    "GatewayError",
    "GroupMessage",
    "Intents",
    "Interaction",
    "InteractionCode",
    "Message",
    "MessageReference",
    "MessageType",
    "ProtocolError",
    "QQError",
    "RateLimitError",
    "ReconnectInfo",
    "RegistrationError",
    "RegistrationExpired",
    "StreamState",
    "ThreadFormat",
    "TransportError",
    "UploadError",
    "WebSocket",
    "WebSocketOptions",
    "Webhook",
    "WebhookResponse",
    "__version__",
    "article_card",
    "button",
    "keyboard",
    "parse_event",
    "verify_signature",
]
