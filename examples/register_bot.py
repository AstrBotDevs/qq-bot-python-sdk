"""Interactively bind a QQ bot. Only the owner of this terminal should scan the QR."""

import argparse
import asyncio
import os
from pathlib import Path

from qqbot import BotRegistration, Credentials, QQError, RegistrationExpired


def save_credentials(path: Path, credentials: Credentials) -> None:
    """Create a new uv-compatible env file. Never replace a user's existing config."""
    values = {"QQ_APP_ID": credentials.app_id, "QQ_APP_SECRET": credentials.secret}
    if any(any(char in value for char in "'\n\r\x00") for value in values.values()):
        raise ValueError("Unexpected credential format")
    with open(path, "x", encoding="utf-8", opener=lambda p, f: os.open(p, f, 0o600)) as output:
        for name, value in values.items():
            output.write(f"{name}='{value}'\n")


def check_output(path: Path) -> None:
    if path.exists() or path.is_symlink():
        raise SystemExit(f"{path} 已存在，请用 --output 指定新文件")
    if not path.parent.is_dir():
        raise SystemExit(f"请先创建目录 {path.parent}")


async def main(path: Path) -> None:
    try:
        import qrcode
    except ImportError:
        raise SystemExit("请用 uv run --extra qr examples/register_bot.py 启动") from None
    try:
        async with BotRegistration() as registration:
            task = await registration.create()
            qr = qrcode.QRCode(border=2)
            qr.add_data(task.qr_url)
            print("请在三分钟内使用手机 QQ 扫码并在手机上确认。请勿分享二维码。")
            qr.print_ascii(invert=True)
            bot = await registration.wait(task)
    except (RegistrationExpired, TimeoutError):
        raise SystemExit("二维码已过期或等待超时，请重新运行") from None
    except QQError as exc:
        raise SystemExit(f"扫码绑定失败，错误类型为 {type(exc).__name__}") from None
    await asyncio.to_thread(save_credentials, path, bot)
    print(f"凭证已保存到 {path}，请勿提交或分享该文件。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".env"))
    output_path = parser.parse_args().output
    check_output(output_path)
    asyncio.run(main(output_path))
