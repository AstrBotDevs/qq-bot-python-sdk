"""C2C and group rich media, plus reusable Markdown image assets."""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import cast

from .._http import Object, segment
from ..errors import APIError, ProtocolError, UploadError
from ..types import ImagesPage, MediaImage, PreparedImage, PreparedUpload, UploadedFile
from ._base import Resource, iter_cursor
from ._upload import (
    MAX_IMAGE_SIZE,
    MAX_INLINE_SIZE,
    LocalFile,
    Part,
    UploadPlan,
    md5_hex,
    put_object,
    storage_session,
    storage_url,
    transfer,
)


def _base(target: str, openid: str) -> str:
    return f"/v2/{target}/{segment(openid)}"


def _unwrap(data: Object) -> Object:
    """Both native and data-wrapped upload responses are in use."""
    inner = data.get("data", data)
    if not isinstance(inner, dict):
        raise ProtocolError("Expected a QQ file response object")
    return inner


def _encoded_data(value: str | bytes) -> str:
    if isinstance(value, bytes):
        if not 0 < len(value) <= MAX_INLINE_SIZE:
            raise ValueError(
                "Inline uploads require 1 byte to 5 MiB, use path for larger files"
            )
        return base64.b64encode(value).decode("ascii")
    try:
        length = len(base64.b64decode(value, validate=True))
    except (binascii.Error, ValueError):
        raise ValueError("file_data must be bytes or valid base64") from None
    if not 0 < length <= MAX_INLINE_SIZE:
        raise ValueError("Invalid inline file size, use path for larger files")
    return value


class Files(Resource):
    """Use url, inline file_data, a local path, or a completed upload_id."""

    async def _post(
        self,
        path: str,
        body: Object,
        *,
        plan: UploadPlan | None = None,
    ) -> Object:
        # QQ's three chunked-upload endpoints explicitly mark BDH 40093001
        # as retryable. Never replay a request that can send a chat message.
        chunked = not path.endswith("/files") or bool(body.get("upload_id"))
        can_retry = chunked and not body.get("srv_send_msg")
        delay = plan.retry_delay if plan else 1
        loop = asyncio.get_running_loop()
        deadline = loop.time() + (plan.retry_timeout if plan else 300)
        attempts = 0
        while True:
            try:
                return await self._http.object("POST", path, json=body)
            except APIError as exc:
                if (
                    not can_retry
                    or exc.code != 40093001
                    or attempts >= self._http.max_retries
                    or loop.time() + delay >= deadline
                ):
                    raise
                attempts += 1
                await asyncio.sleep(delay)

    async def upload_c2c(
        self,
        user_openid: str,
        file_type: int,
        *,
        url: str | None = None,
        file_data: str | bytes | None = None,
        path: str | Path | None = None,
        upload_id: str | None = None,
        file_name: str | None = None,
        srv_send_msg: bool = False,
    ) -> UploadedFile:
        """Upload for a user. Passing path runs the complete chunked transfer."""
        return await self._upload(
            _base("users", user_openid),
            file_type,
            url=url,
            file_data=file_data,
            path=path,
            upload_id=upload_id,
            file_name=file_name,
            srv_send_msg=srv_send_msg,
        )

    async def upload_group(
        self,
        group_openid: str,
        file_type: int,
        *,
        url: str | None = None,
        file_data: str | bytes | None = None,
        path: str | Path | None = None,
        upload_id: str | None = None,
        file_name: str | None = None,
        srv_send_msg: bool = False,
    ) -> UploadedFile:
        """Upload for a group. File references cannot be reused across scenes."""
        return await self._upload(
            _base("groups", group_openid),
            file_type,
            url=url,
            file_data=file_data,
            path=path,
            upload_id=upload_id,
            file_name=file_name,
            srv_send_msg=srv_send_msg,
        )

    async def _upload(
        self,
        base: str,
        file_type: int,
        *,
        url: str | None,
        file_data: str | bytes | None,
        path: str | Path | None,
        upload_id: str | None,
        file_name: str | None,
        srv_send_msg: bool,
    ) -> UploadedFile:
        if file_type not in range(1, 5):
            raise ValueError("file_type must be 1, 2, 3 or 4")
        if sum(x is not None for x in (url, file_data, path, upload_id)) != 1:
            raise ValueError("Specify one of url, file_data, path or upload_id")
        plan: UploadPlan | None = None
        if path is not None:
            file = await asyncio.to_thread(LocalFile.inspect, Path(path))
            file_name = file_name or file.path.name
            response = await self._prepare(
                base,
                file_type,
                file_name=file_name,
                file_size=file.size,
                md5=file.md5,
                sha1=file.sha1,
                md5_10m=file.md5_10m,
            )
            plan = UploadPlan.parse(
                response, file.size, local=self._http.base.startswith("http://")
            )
            upload_id = plan.upload_id

            async def finish(part: Part, md5: str) -> None:
                await self._finish(
                    base, plan.upload_id, part.index, block_size=part.size, md5=md5, plan=plan
                )

            await transfer(file, plan, finish, retries=self._http.max_retries)
        if (upload_id is not None or file_data is not None) and not file_name:
            raise ValueError("file_name is required for inline and chunked uploads")
        if url is not None and not url.startswith(("https://", "http://")):
            raise ValueError("Media URL must use HTTP or HTTPS")
        encoded = (
            await asyncio.to_thread(_encoded_data, file_data) if file_data is not None else None
        )
        result = _unwrap(
            await self._post(
                f"{base}/files",
                {
                    "file_type": file_type,
                    "file_name": file_name,
                    "url": url,
                    "file_data": encoded,
                    "upload_id": upload_id,
                    "srv_send_msg": srv_send_msg,
                },
                plan=plan,
            )
        )
        if not result.get("file_info") and not (srv_send_msg and result.get("id")):
            raise ProtocolError("QQ upload returned no file_info or sent message ID")
        return cast(UploadedFile, result)

    async def prepare_group(
        self,
        group_openid: str,
        file_type: int,
        *,
        file_name: str,
        file_size: int,
        md5: str,
        sha1: str,
        md5_10m: str,
    ) -> PreparedUpload:
        """Request presigned parts for a group file, for custom transfer implementations."""
        return await self._prepare(
            _base("groups", group_openid),
            file_type,
            file_name=file_name,
            file_size=file_size,
            md5=md5,
            sha1=sha1,
            md5_10m=md5_10m,
        )

    async def prepare_c2c(
        self,
        user_openid: str,
        file_type: int,
        *,
        file_name: str,
        file_size: int,
        md5: str,
        sha1: str,
        md5_10m: str,
    ) -> PreparedUpload:
        return await self._prepare(
            _base("users", user_openid),
            file_type,
            file_name=file_name,
            file_size=file_size,
            md5=md5,
            sha1=sha1,
            md5_10m=md5_10m,
        )

    async def _prepare(
        self,
        base: str,
        file_type: int,
        *,
        file_name: str,
        file_size: int,
        md5: str,
        sha1: str,
        md5_10m: str,
    ) -> PreparedUpload:
        result = await self._post(
            f"{base}/upload_prepare",
            {
                "file_type": file_type,
                "file_size": str(file_size),
                "file_name": file_name,
                "md5": md5,
                "sha1": sha1,
                "md5_10m": md5_10m,
            },
        )
        return cast(PreparedUpload, _unwrap(result))

    async def finish_group_part(
        self, group_openid: str, upload_id: str, part_index: int, *, block_size: int, md5: str
    ) -> None:
        await self._finish(
            _base("groups", group_openid), upload_id, part_index, block_size=block_size, md5=md5
        )

    async def finish_c2c_part(
        self, user_openid: str, upload_id: str, part_index: int, *, block_size: int, md5: str
    ) -> None:
        await self._finish(
            _base("users", user_openid), upload_id, part_index, block_size=block_size, md5=md5
        )

    async def _finish(
        self,
        base: str,
        upload_id: str,
        part_index: int,
        *,
        block_size: int,
        md5: str,
        plan: UploadPlan | None = None,
    ) -> None:
        await self._post(
            f"{base}/upload_part_finish",
            {
                "upload_id": upload_id,
                "part_index": part_index,
                "block_size": str(block_size),
                "md5": md5,
            },
            plan=plan,
        )


_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def _read_image(path: Path) -> bytes:
    with path.open("rb") as file:
        return file.read(MAX_IMAGE_SIZE + 1)


def _image_hashes(data: bytes) -> tuple[str, str]:
    return md5_hex(data), hashlib.sha1(data, usedforsecurity=False).hexdigest()


class Images(Resource):
    """Reusable qqbot-media:// image resources for Markdown."""

    async def prepare(
        self, *, file_name: str, file_size: int, content_type: str, md5: str, sha1: str
    ) -> PreparedImage:
        if _IMAGE_TYPES.get(Path(file_name).suffix.lower()) != content_type:
            raise ValueError(
                "Expected a matching png, jpeg, gif or webp file name and MIME type"
            )
        if not 0 < file_size <= MAX_IMAGE_SIZE:
            raise ValueError("Image must be non-empty and at most 10 MiB")
        return await self._object(
            PreparedImage,
            "POST",
            "/v2/media-images/prepare",
            body={
                "file_name": file_name,
                "file_size": file_size,
                "content_type": content_type,
                "md5": md5,
                "sha1": sha1,
            },
        )

    async def complete(self, upload_id: str, md5: str) -> MediaImage:
        """Finalize a PUT using the unquoted storage ETag as md5."""
        return await self._object(
            MediaImage,
            "POST",
            "/v2/media-images/complete",
            body={"upload_id": upload_id, "md5": md5},
        )

    async def upload(
        self, source: bytes | str | Path, *, file_name: str | None = None
    ) -> MediaImage:
        """Upload image bytes or a path and validate the storage service's ETag."""
        if isinstance(source, bytes):
            data = source
        else:
            path = Path(source)
            file_name = file_name or path.name
            data = await asyncio.to_thread(_read_image, path)
        if not file_name:
            raise ValueError("file_name is required when uploading bytes")
        if not 0 < len(data) <= MAX_IMAGE_SIZE:
            raise ValueError("Image must be non-empty and at most 10 MiB")
        content_type = _IMAGE_TYPES.get(Path(file_name).suffix.lower(), "")
        md5, sha1 = await asyncio.to_thread(_image_hashes, data)
        prepared = await self.prepare(
            file_name=file_name,
            file_size=len(data),
            content_type=content_type,
            md5=md5,
            sha1=sha1,
        )
        upload_id = prepared.get("upload_id")
        if not upload_id:
            raise ProtocolError("Image upload response missing upload_id")
        url = storage_url(
            prepared.get("presigned_url"), local=self._http.base.startswith("http://")
        )
        async with storage_session() as session:
            etag = await put_object(
                session, url, data, content_type=content_type, retries=self._http.max_retries
            )
        if etag.lower() != md5:
            raise UploadError("Missing or mismatched image ETag")
        return await self.complete(upload_id, etag)

    async def list(self, *, cursor: str | None = None) -> ImagesPage:
        return await self._object(
            ImagesPage, "GET", "/v2/media-images", params={"cursor": cursor}
        )

    def iter_all(self) -> AsyncIterator[MediaImage]:
        return iter_cursor(lambda cursor: self.list(cursor=cursor), "images", MediaImage)

    async def delete(self, image_id: str) -> None:
        """Invalidate an image resource and release its storage quota."""
        await self._http.object("DELETE", f"/v2/media-images/{segment(image_id)}/delete")
