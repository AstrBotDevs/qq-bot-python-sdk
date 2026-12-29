"""File integrity, upload plans and isolated transfers to QQ's object storage."""

from __future__ import annotations

import asyncio
import hashlib
import math
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

import aiohttp
from yarl import URL

from .._http import Payload
from ..errors import UploadError

PREFIX_BYTES = 10_002_432  # QQ's md5_10m is not 10 MiB.
MAX_FILE_SIZE = 200 * 1024**2
MAX_IMAGE_SIZE = 10 * 1024**2
MAX_INLINE_SIZE = 5 * 1024**2
MAX_WORKERS = 4


def md5_hex(data: bytes) -> str:
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def _fingerprint(file: BinaryIO) -> tuple[int, int, int, int]:
    info = os.fstat(file.fileno())
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


@dataclass(frozen=True, slots=True)
class LocalFile:
    """Snapshot of a file's identity and QQ's required checksums."""

    path: Path
    fingerprint: tuple[int, int, int, int]
    md5: str
    sha1: str
    md5_10m: str

    @property
    def size(self) -> int:
        return self.fingerprint[2]

    @classmethod
    def inspect(cls, path: Path) -> LocalFile:
        if not path.is_file():
            raise UploadError("Expected a regular file for upload")
        md5 = hashlib.md5(usedforsecurity=False)
        sha1 = hashlib.sha1(usedforsecurity=False)
        prefix = hashlib.md5(usedforsecurity=False)
        remaining = PREFIX_BYTES
        with path.open("rb") as file:
            original = _fingerprint(file)
            if not 0 < original[2] <= MAX_FILE_SIZE:
                raise UploadError("Expected a non-empty file up to 200 MiB")
            while chunk := file.read(128 * 1024):
                md5.update(chunk)
                sha1.update(chunk)
                if remaining > 0:
                    prefix.update(chunk[:remaining])
                    remaining -= len(chunk)
            if _fingerprint(file) != original:
                raise UploadError("File changed while computing checksums")
        return cls(path, original, md5.hexdigest(), sha1.hexdigest(), prefix.hexdigest())

    def read_part(self, offset: int, size: int) -> tuple[bytes, str]:
        with self.path.open("rb") as file:
            if _fingerprint(file) != self.fingerprint:
                raise UploadError("File changed during upload")
            file.seek(offset)
            data = file.read(size)
            if len(data) != size or _fingerprint(file) != self.fingerprint:
                raise UploadError("File changed while reading an upload part")
        return data, md5_hex(data)


@dataclass(frozen=True, slots=True)
class Part:
    index: int
    offset: int
    size: int
    url: URL = field(repr=False)


def storage_url(value: object, *, local: bool) -> URL:
    """Preserve the byte spelling of signed query strings and never accept credentials."""
    if not isinstance(value, str):
        raise UploadError("Missing presigned upload URL")
    try:
        url = URL(value, encoded=True)
        if (
            url.host
            and not url.fragment
            and url.user is None
            and (
                url.scheme == "https"
                or (
                    local
                    and url.scheme == "http"
                    and url.host in {"localhost", "127.0.0.1", "::1"}
                )
            )
        ):
            return url
    except (ValueError, UnicodeError):
        pass
    raise UploadError("Invalid presigned upload URL")


@dataclass(frozen=True, slots=True)
class UploadPlan:
    upload_id: str = field(repr=False)
    parts: tuple[Part, ...]
    concurrency: int
    retry_timeout: float
    retry_delay: float

    @classmethod
    def parse(cls, data: Payload, size: int, *, local: bool) -> UploadPlan:
        """Verify complete, gap-free coverage before making any PUT requests."""
        try:
            upload_id = data["upload_id"]
            block = int(data["block_size"])
            parts = data["parts"]
            if not isinstance(upload_id, str) or not upload_id or block <= 0:
                raise ValueError
            if (
                not isinstance(parts, list)
                or not parts
                or len(parts) != (size + block - 1) // block
            ):
                raise ValueError
            by_index: dict[int, Payload] = {}
            for part in parts:
                if not isinstance(part, dict):
                    raise ValueError
                index = int(part["index"] if "index" in part else part["part_index"])
                if index in by_index:
                    raise ValueError
                by_index[index] = part
            first = min(by_index)
            if first not in {0, 1}:
                raise ValueError
            result = []
            for ordinal in range(len(parts)):
                index = ordinal + first
                part = by_index[index]
                offset = ordinal * block
                length = min(block, size - offset)
                declared = int(part.get("block_size", block))
                if declared not in {length, block}:
                    raise ValueError
                result.append(
                    Part(index, offset, length, storage_url(part["presigned_url"], local=local))
                )
            config = data.get("upload_config") or {}
            if not isinstance(config, dict):
                raise ValueError
            concurrency = int(config.get("concurrency", 1))
            timeout = float(config.get("retry_timeout", 300))
            delay = float(config.get("retry_delay", 1))
            if not all(math.isfinite(v) and v >= 0 for v in (timeout, delay)):
                raise ValueError
        except (KeyError, ValueError, TypeError, OverflowError):
            raise UploadError("Invalid upload plan or inconsistent part sizes") from None
        return cls(
            upload_id,
            tuple(result),
            max(1, min(concurrency, len(parts), MAX_WORKERS)),
            min(timeout, 600),
            delay,
        )


def storage_session() -> aiohttp.ClientSession:
    """A distinct session prevents propagation of bot auth, cookies and default headers."""
    return aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=300), cookie_jar=aiohttp.DummyCookieJar()
    )


async def put_object(
    session: aiohttp.ClientSession,
    url: URL,
    data: bytes,
    *,
    content_type: str = "application/octet-stream",
    retries: int = 2,
    retry_timeout: float = 300,
    retry_delay: float = 1,
) -> str:
    """Retry only idempotent storage PUTs; never include a signed URL in exceptions."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + retry_timeout
    for attempt in range(retries + 1):
        try:
            async with session.put(
                url,
                data=data,
                headers={"Content-Type": content_type},
                allow_redirects=False,
            ) as response:
                if 200 <= response.status < 300:
                    return response.headers.get("ETag", "").strip('"')
                reason = f"Object storage returned HTTP {response.status}"
                if response.status not in {408, 429} and response.status < 500:
                    raise UploadError(reason)
        except (TimeoutError, aiohttp.ClientError, ValueError):
            reason = "Object storage transfer failed"
        if attempt >= retries or loop.time() + retry_delay >= deadline:
            raise UploadError(reason) from None
        await asyncio.sleep(retry_delay)
    raise AssertionError("Unreachable upload retry state")


async def transfer(
    file: LocalFile,
    plan: UploadPlan,
    finish: Callable[[Part, str], Awaitable[None]],
    *,
    retries: int,
) -> None:
    """Bound memory by the worker count. Drain cancelled siblings before returning."""
    queue = iter(plan.parts)
    async with storage_session() as session:

        async def worker() -> None:
            for part in queue:
                data, md5 = await asyncio.to_thread(file.read_part, part.offset, part.size)
                await put_object(
                    session,
                    part.url,
                    data,
                    retries=retries,
                    retry_timeout=plan.retry_timeout,
                    retry_delay=plan.retry_delay,
                )
                del data
                await finish(part, md5)

        workers = [
            asyncio.create_task(worker(), name="qqbot-upload") for _ in range(plan.concurrency)
        ]
        try:
            await asyncio.gather(*workers)
        finally:
            for task in workers:
                task.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
