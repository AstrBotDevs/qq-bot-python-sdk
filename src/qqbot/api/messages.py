"""Typed sends, recalls and stateful QQ C2C streams."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Self

from .._http import Object, Payload, segment
from ..errors import ProtocolError
from ..types import (
    Card,
    ContentType,
    DMSession,
    InputNotify,
    Keyboard,
    Markdown,
    Media,
    MessageReceipt,
    MessageType,
    Reference,
    StreamMode,
    StreamState,
    SuggestPrompt,
)
from ._base import Resource, batch

Suggestions = Sequence[str | SuggestPrompt]
ImageSource = bytes | Path | str


def _reply_ids(msg_id: str | None, event_id: str | None, msg_seq: int | None) -> Object:
    if msg_id is not None and event_id is not None:
        raise ValueError("msg_id and event_id are mutually exclusive")
    if msg_id == "" or event_id == "":
        raise ValueError("Reply IDs cannot be empty")
    if msg_seq is not None and msg_seq < 1:
        raise ValueError("msg_seq must be positive")
    return {"msg_id": msg_id, "event_id": event_id, "msg_seq": msg_seq}


def _suggestions(values: Suggestions | None) -> list[SuggestPrompt] | None:
    if values is None:
        return None
    result: list[SuggestPrompt] = []
    for item in batch(values, 3):
        text = item if isinstance(item, str) else item["text"]
        if not text.strip() or len(text) > 20:
            raise ValueError("Suggestions must contain 1–20 characters")
        result.append({"text": text})
    return result


def _reference(value: str | Reference | None) -> Reference | None:
    return {"message_id": value} if isinstance(value, str) else value


def _markdown(value: str | Markdown | None) -> Markdown | None:
    return {"content": value} if isinstance(value, str) else value


def _chat_body(
    content: str | None,
    markdown: str | Markdown | None,
    media: str | Media | None,
    card: Card | None,
    keyboard: Keyboard | None,
    message_reference: str | Reference | None,
    msg_id: str | None,
    event_id: str | None,
    msg_seq: int | None,
    msg_type: int | None,
    *,
    input_notify: InputNotify | None = None,
    is_wakeup: bool | None = None,
    suggest_prompt: Suggestions | None = None,
) -> Object:
    if is_wakeup and (msg_id or event_id):
        raise ValueError("is_wakeup cannot be combined with a reply")
    kinds = {
        MessageType.MARKDOWN: markdown,
        MessageType.MEDIA: media,
        MessageType.CARD: card,
        MessageType.INPUT_NOTIFY: input_notify,
    }
    supplied = [kind for kind, value in kinds.items() if value is not None]
    if len(supplied) > 1:
        raise ValueError("Specify only one of markdown, media, card and input_notify")
    kind = supplied[0] if supplied else MessageType.TEXT
    if msg_type is not None and kind != msg_type:
        raise ValueError("msg_type does not match the message content")
    if kind == MessageType.TEXT and not content:
        raise ValueError("A text message requires content")
    if content and kind not in {MessageType.TEXT, MessageType.MEDIA}:
        raise ValueError("Only text and media messages support content")
    if suggest_prompt is not None and kind not in {MessageType.TEXT, MessageType.MARKDOWN}:
        raise ValueError("Suggestions require text or markdown")
    if input_notify is not None and (
        input_notify["input_type"] != 1 or not 1 <= input_notify["input_second"] <= 60
    ):
        raise ValueError("Invalid typing indicator, expected type=1 and 1–60 seconds")
    if keyboard is not None and (("content" in keyboard) == ("id" in keyboard)):
        raise ValueError("Specify exactly one of keyboard.id and keyboard.content")
    file_info = (
        media
        if isinstance(media, str)
        else media.get("file_info")
        if media is not None
        else None
    )
    if media is not None and not file_info:
        raise ValueError("media requires a non-empty file_info")
    return {
        **_reply_ids(msg_id, event_id, msg_seq),
        "msg_type": kind,
        "content": content or None,
        "markdown": _markdown(markdown),
        "keyboard": keyboard,
        "media": {"file_info": file_info} if file_info else None,
        "message_reference": _reference(message_reference),
        "card": card,
        "is_wakeup": is_wakeup,
        "input_notify": input_notify,
        "suggest_prompt": _suggestions(suggest_prompt),
    }


class Messages(Resource):
    async def send_c2c(
        self,
        user_openid: str,
        content: str | None = None,
        *,
        markdown: str | Markdown | None = None,
        keyboard: Keyboard | None = None,
        media: str | Media | None = None,
        card: Card | None = None,
        input_notify: InputNotify | None = None,
        suggest_prompt: Suggestions | None = None,
        is_wakeup: bool | None = None,
        message_reference: str | Reference | None = None,
        msg_id: str | None = None,
        event_id: str | None = None,
        msg_seq: int | None = None,
        msg_type: int | None = None,
    ) -> MessageReceipt:
        """Send a C2C message. An uploaded file or its file_info can be passed as media."""
        body = _chat_body(
            content,
            markdown,
            media,
            card,
            keyboard,
            message_reference,
            msg_id,
            event_id,
            msg_seq,
            msg_type,
            input_notify=input_notify,
            is_wakeup=is_wakeup,
            suggest_prompt=suggest_prompt,
        )
        return await self._object(
            MessageReceipt, "POST", f"/v2/users/{segment(user_openid)}/messages", body=body
        )

    async def send_group(
        self,
        group_openid: str,
        content: str | None = None,
        *,
        markdown: str | Markdown | None = None,
        keyboard: Keyboard | None = None,
        media: str | Media | None = None,
        card: Card | None = None,
        message_reference: str | Reference | None = None,
        msg_id: str | None = None,
        event_id: str | None = None,
        msg_seq: int | None = None,
        msg_type: int | None = None,
    ) -> MessageReceipt:
        """Send to a QQ group. msg_type is inferred unless explicitly supplied."""
        body = _chat_body(
            content,
            markdown,
            media,
            card,
            keyboard,
            message_reference,
            msg_id,
            event_id,
            msg_seq,
            msg_type,
        )
        return await self._object(
            MessageReceipt, "POST", f"/v2/groups/{segment(group_openid)}/messages", body=body
        )

    async def recall_c2c(self, user_openid: str, message_id: str) -> None:
        await self._http.object(
            "DELETE", f"/v2/users/{segment(user_openid)}/messages/{segment(message_id)}"
        )

    async def recall_group(self, group_openid: str, message_id: str) -> None:
        await self._http.object(
            "DELETE", f"/v2/groups/{segment(group_openid)}/messages/{segment(message_id)}"
        )

    async def typing(
        self,
        user_openid: str,
        *,
        seconds: int = 10,
        msg_id: str | None = None,
        msg_seq: int | None = None,
    ) -> MessageReceipt:
        """Show an input indicator in a C2C conversation for at most 60 seconds."""
        return await self.send_c2c(
            user_openid,
            input_notify={"input_type": 1, "input_second": seconds},
            msg_id=msg_id,
            msg_seq=msg_seq,
        )

    async def send_stream(
        self,
        user_openid: str,
        content_raw: str,
        *,
        index: int,
        input_state: int,
        stream_msg_id: str | None = None,
        input_mode: StreamMode = "append",
        content_type: ContentType = "markdown",
        msg_id: str | None = None,
        event_id: str | None = None,
        msg_seq: int | None = None,
        is_wakeup: bool | None = None,
        suggest_prompt: Suggestions | None = None,
    ) -> MessageReceipt:
        """Send a single /stream_messages frame. For automatic indexing use stream_c2c()."""
        if input_mode not in ("append", "replace") or content_type not in ("text", "markdown"):
            raise ValueError("Unknown stream input_mode or content_type")
        if type(index) is not int or index < 0 or (index > 0 and not stream_msg_id):
            raise ValueError("Every frame after the first requires stream_msg_id")
        if index == 0 and stream_msg_id is not None:
            raise ValueError("The first frame cannot include stream_msg_id")
        if input_state not in (1, 10, 11, 20):
            raise ValueError("Unknown stream input_state")
        if suggest_prompt is not None and input_state != StreamState.COMPLETED:
            raise ValueError("Only state 20 supports suggestions")
        return await self._object(
            MessageReceipt,
            "POST",
            f"/v2/users/{segment(user_openid)}/stream_messages",
            body={
                **_reply_ids(msg_id, event_id, msg_seq),
                "input_mode": input_mode,
                "input_state": input_state,
                "content_type": content_type,
                "index": index,
                "content_raw": content_raw,
                "stream_msg_id": stream_msg_id,
                "suggest_prompt": _suggestions(suggest_prompt),
                "is_wakeup": is_wakeup,
            },
        )

    def stream_c2c(
        self,
        user_openid: str,
        *,
        msg_id: str | None = None,
        event_id: str | None = None,
        msg_seq: int | Callable[[], int] = 1,
        content_type: ContentType = "markdown",
        is_wakeup: bool | None = None,
    ) -> C2CStream:
        """Open an append-mode stream. A clean context exit sends the closing frame.

        msg_seq is the first sequence number, or a shared allocator for a reply
        containing multiple streams and ordinary messages.
        """
        return C2CStream(
            self,
            user_openid,
            msg_id=msg_id,
            event_id=event_id,
            msg_seq=msg_seq,
            content_type=content_type,
            is_wakeup=is_wakeup,
        )

    async def create_dm(self, recipient_id: str, source_guild_id: str) -> DMSession:
        """Open a guild DM. Send subsequent messages using the returned guild_id."""
        return await self._object(
            DMSession,
            "POST",
            "/users/@me/dms",
            body={"recipient_id": recipient_id, "source_guild_id": source_guild_id},
        )

    async def _send_guild(
        self,
        path: str,
        content: str | None,
        *,
        embed: Payload | None,
        ark: Payload | None,
        image: str | None,
        file_image: ImageSource | None,
        markdown: str | Markdown | None,
        message_reference: Reference | str | None,
        keyboard: Keyboard | None,
        msg_id: str | None,
        event_id: str | None,
    ) -> MessageReceipt:
        if image and file_image is not None:
            raise ValueError("Specify either image URL or file_image")
        if not any((content, embed, ark, image, file_image, markdown)):
            raise ValueError("Cannot send an empty guild message")
        if isinstance(file_image, (str, Path)):
            file_image = await asyncio.to_thread(Path(file_image).read_bytes)
        body = {
            **_reply_ids(msg_id, event_id, None),
            "content": content,
            "embed": embed,
            "ark": ark,
            "image": image,
            "markdown": _markdown(markdown),
            "keyboard": keyboard,
            "message_reference": _reference(message_reference),
        }
        return await self._object(
            MessageReceipt, "POST", path, body=body, file_image=file_image
        )

    async def send_channel(
        self,
        channel_id: str,
        content: str | None = None,
        *,
        embed: Payload | None = None,
        ark: Payload | None = None,
        image: str | None = None,
        file_image: ImageSource | None = None,
        markdown: str | Markdown | None = None,
        message_reference: Reference | str | None = None,
        keyboard: Keyboard | None = None,
        msg_id: str | None = None,
        event_id: str | None = None,
    ) -> MessageReceipt:
        """Send a channel message, using multipart for a local file or image bytes."""
        return await self._send_guild(
            f"/channels/{segment(channel_id)}/messages",
            content,
            embed=embed,
            ark=ark,
            image=image,
            file_image=file_image,
            markdown=markdown,
            keyboard=keyboard,
            message_reference=message_reference,
            msg_id=msg_id,
            event_id=event_id,
        )

    async def send_dm(
        self,
        guild_id: str,
        content: str | None = None,
        *,
        embed: Payload | None = None,
        ark: Payload | None = None,
        image: str | None = None,
        file_image: ImageSource | None = None,
        markdown: str | Markdown | None = None,
        message_reference: Reference | str | None = None,
        keyboard: Keyboard | None = None,
        msg_id: str | None = None,
        event_id: str | None = None,
    ) -> MessageReceipt:
        """Send a guild DM. guild_id is the virtual guild ID of the DM session."""
        return await self._send_guild(
            f"/dms/{segment(guild_id)}/messages",
            content,
            embed=embed,
            ark=ark,
            image=image,
            file_image=file_image,
            markdown=markdown,
            keyboard=keyboard,
            message_reference=message_reference,
            msg_id=msg_id,
            event_id=event_id,
        )

    async def recall_channel(
        self, channel_id: str, message_id: str, *, hidetip: bool = False
    ) -> None:
        await self._http.object(
            "DELETE",
            f"/channels/{segment(channel_id)}/messages/{segment(message_id)}",
            params={"hidetip": str(hidetip).lower()},
        )

    async def recall_dm(self, guild_id: str, message_id: str, *, hidetip: bool = False) -> None:
        await self._http.object(
            "DELETE",
            f"/dms/{segment(guild_id)}/messages/{segment(message_id)}",
            params={"hidetip": str(hidetip).lower()},
        )

    async def get_channel(self, channel_id: str, message_id: str) -> MessageReceipt:
        """Compatibility endpoint for reading a single channel message."""
        return await self._object(
            MessageReceipt,
            "GET",
            f"/channels/{segment(channel_id)}/messages/{segment(message_id)}",
        )


class C2CStream:
    """One logical reply. Writes are serialized and advance only after server acceptance."""

    def __init__(
        self,
        api: Messages,
        user_openid: str,
        *,
        msg_id: str | None,
        event_id: str | None,
        msg_seq: int | Callable[[], int],
        content_type: ContentType,
        is_wakeup: bool | None,
    ) -> None:
        self._api = api
        self._user_openid = user_openid
        self._msg_id = msg_id
        self._event_id = event_id
        self._msg_seq: int | Callable[[], int] = msg_seq
        self._content_type: ContentType = content_type
        self._is_wakeup = is_wakeup
        self._lock = asyncio.Lock()
        self._closed = False
        self._id: str | None = None
        self._index = 0
        self.last_receipt: MessageReceipt | None = None

    @property
    def id(self) -> str | None:
        """Stream ID returned by QQ after the first write."""
        return self._id

    @property
    def closed(self) -> bool:
        return self._closed

    async def __aenter__(self) -> Self:
        if self._closed:
            raise RuntimeError("Stream is already closed")
        return self

    async def __aexit__(self, exc_type: object, *_: object) -> None:
        try:
            if exc_type is None and self._index and not self._closed:
                await self.finish()
        finally:
            self._closed = True

    async def write(self, delta: str) -> MessageReceipt:
        """Append text. QQ expects an explicit closing frame even after the last delta."""
        if not delta:
            raise ValueError("Expected a non-empty stream delta")
        return await self._send(delta, StreamState.GENERATING, None)

    async def finish(
        self, delta: str = "", *, suggest_prompt: Suggestions | None = None
    ) -> MessageReceipt:
        """Finish with state 10, or state 20 when suggestions are supplied."""
        state = StreamState.COMPLETED if suggest_prompt is not None else StreamState.FINISHED
        return await self._send(delta, state, suggest_prompt)

    async def _send(
        self, delta: str, state: StreamState, suggestions: Suggestions | None
    ) -> MessageReceipt:
        async with self._lock:
            if self._closed:
                raise RuntimeError("Stream is already closed")
            if not delta and not self._index:
                raise ValueError("Cannot close an empty stream")
            seq = self._msg_seq
            number = seq + self._index if isinstance(seq, int) else seq()
            receipt = await self._api.send_stream(
                self._user_openid,
                delta,
                index=self._index,
                input_state=state,
                stream_msg_id=self._id,
                msg_id=self._msg_id,
                event_id=self._event_id,
                msg_seq=number,
                content_type=self._content_type,
                is_wakeup=self._is_wakeup,
                suggest_prompt=suggestions,
            )
            stream_id = receipt.get("id") or self._id
            if not isinstance(stream_id, str) or not stream_id:
                self._closed = True
                raise ProtocolError("First stream response has no message ID")
            self._id = stream_id
            self._index += 1
            self._closed = state in (StreamState.FINISHED, StreamState.COMPLETED)
            self.last_receipt = receipt
            return receipt
