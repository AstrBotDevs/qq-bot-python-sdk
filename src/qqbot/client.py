"""One bot identity, one HTTP pool and one dispatch registry."""

from __future__ import annotations

import inspect
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any, Self, TypeVar

import aiohttp

from ._http import API_BASE, HTTP, Credentials, Payload, Result
from .api.channels import Channels
from .api.files import Files, Images
from .api.groups import Groups, Strategies
from .api.guilds import Guilds
from .api.messages import Messages
from .api.platform import Gateway, Interactions, Menu, Panels, Users
from .events import Event, Interaction, Message, parse_event
from .intents import Intents
from .websocket import WebSocket, WebSocketOptions

_Handler = Callable[[Any], Awaitable[None]]
_H = TypeVar("_H", bound=_Handler)


class Client:
    """Async QQ bot client. Use one instance per bot and event loop.

    An injected aiohttp session remains owned by its caller. Entering the
    context does not contact QQ, and the first authenticated request obtains
    a token. No global state, implicit background scheduler or event loop.
    """

    def __init__(
        self,
        app_id: str,
        secret: str,
        *,
        session: aiohttp.ClientSession | None = None,
        base_url: str = API_BASE,
        token_url: str | None = None,
        timeout: float = 30,
        max_retries: int = 2,
    ) -> None:
        self._http = HTTP(
            Credentials(app_id, secret),
            base_url=base_url,
            token_url=token_url,
            session=session,
            timeout=timeout,
            max_retries=max_retries,
        )
        self._handlers: dict[str, list[_Handler]] = defaultdict(list)
        self.users = Users(self._http)
        self.messages = Messages(self._http)
        self.files = Files(self._http)
        self.images = Images(self._http)
        self.groups = Groups(self._http)
        self.strategies = Strategies(self._http)
        self.guilds = Guilds(self._http)
        self.channels = Channels(self._http)
        self.interactions = Interactions(self._http)
        self.menu = Menu(self._http)
        self.panels = Panels(self._http)
        self.gateway = Gateway(self._http)
        self.websocket = WebSocket(self)

    @property
    def app_id(self) -> str:
        return self._http.credentials.app_id

    @property
    def closed(self) -> bool:
        return self._http.closed

    async def __aenter__(self) -> Self:
        if self.closed:
            raise RuntimeError("This client is closed")
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        """Release resources. Calling close more than once is safe."""
        self.stop()
        await self.websocket.wait_closed()
        await self._http.close()

    async def start(
        self,
        intents: Intents | int = Intents.GROUP_AND_C2C_EVENT,
        *,
        shard: tuple[int, int] | None = None,
        options: WebSocketOptions | None = None,
    ) -> None:
        """Connect to the QQ WebSocket gateway in the current event loop."""
        await self.websocket.start(intents, shard=shard, options=options)

    def stop(self) -> None:
        """Signal the WebSocket supervisor to stop. Safe inside an event handler."""
        self.websocket.stop()

    async def get_access_token(self) -> str:
        """Get the cached token, refreshing as necessary. Do not expose it to users."""
        return await self._http.token()

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Payload | None = None,
        json: Payload | None = None,
    ) -> Result:
        """Make an authenticated request to a relative OpenAPI path for new platform features."""
        return await self._http.request(method, path, params=params, json=json)

    def on(self, name: str) -> Callable[[_H], _H]:
        """Register an async event handler by wire name or '*' for all events."""

        def register(handler: _H) -> _H:
            if not inspect.iscoroutinefunction(handler) and not inspect.iscoroutinefunction(
                type(handler).__call__
            ):
                raise TypeError("QQ event handlers must be async functions")
            self._handlers[name].append(handler)
            return handler

        return register

    def on_message(
        self, handler: Callable[[Message], Awaitable[None]]
    ) -> Callable[[Message], Awaitable[None]]:
        """Handle group, C2C, channel and guild direct messages."""
        return self.on("message")(handler)

    def on_interaction(
        self, handler: Callable[[Interaction], Awaitable[None]]
    ) -> Callable[[Interaction], Awaitable[None]]:
        """Handle button, menu, feedback and other interactions."""
        return self.on("INTERACTION_CREATE")(handler)

    def off(self, name: str, handler: _Handler) -> None:
        """Unregister a named handler. Use 'message' for on_message handlers."""
        if handler in self._handlers.get(name, ()):
            self._handlers[name].remove(handler)

    async def dispatch(self, payload: Payload) -> Event:
        """Decode and deliver a trusted event. For HTTP requests use Webhook.handle()."""
        event = parse_event(payload, client=self)
        await self._deliver(event)
        return event

    async def _deliver(self, event: Event) -> None:
        names = [event.name, "*"]
        if isinstance(event, Message):
            names.insert(1, "message")
        for name in names:
            for handler in tuple(self._handlers.get(name, ())):
                await handler(event)
