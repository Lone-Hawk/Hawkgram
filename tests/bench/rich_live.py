#  Hawkgram - Telegram MTProto API Client Library for Python
#  Copyright (C) 2026-present Lone Hawk <https://github.com/Lone-Hawk>
#
#  This file is part of Hawkgram.
#
#  Hawkgram is free software: you can redistribute it and/or modify
#  it under the terms of the GNU Lesser General Public License as published
#  by the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  Hawkgram is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public License
#  along with Hawkgram.  If not, see <http://www.gnu.org/licenses/>.

"""Sends every kind of rich message block to a real chat and reports what Telegram accepts.

The offline tests use a fake Telegram that can't know which blocks, files and upload targets the real one refuses. Run
this before releasing a change to rich messages, and look at the messages it sends: they stay in the chat. Not collected
by pytest: it needs an account.

Settings come from environment variables:
    API_ID, API_HASH       from https://my.telegram.org
    BOT_TOKEN              a test bot that may post in the chat, or
    SESSION_STRING         a user session string (used with --user, or when BOT_TOKEN isn't set)
    CHAT_ID                the chat to send to: use a throwaway test chat. Drafts are only tried in a private chat

Run from the repository root:
    python tests/bench/rich_live.py [--user] [--video clip.mp4] [--gif cat.gif] [--voice note.ogg]
"""

import argparse
import asyncio
import math
import os
import struct
import sys
import tempfile
import wave
import zlib
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

# Check this checkout, not an installed Hawkgram
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pyrogram  # noqa: E402
from pyrogram import Client, enums  # noqa: E402
from pyrogram.types import (  # noqa: E402
    InputRichMessage, InputRichMessageContent, RichAnchor, RichAnimation, RichAudio, RichButton, RichButtonRow,
    RichCode, RichCollage, RichDate, RichDetails, RichDivider, RichDocument, RichFooter, RichHeading, RichList,
    RichListItem,
    RichMap, RichMath, RichParagraph, RichPhoto, RichPullQuote, RichQuote, RichSlideshow, RichTable, RichTableCell,
    RichText, RichThinking, RichVideo, RichVoice
)

PHOTO_URL = "https://telegram.org/img/t_logo.png"


def png(color: tuple, width: int = 640, height: int = 320) -> bytes:
    """A photo of one color"""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = (b"\0" + bytes(color) * width) * height
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def write_tone(path: Path):
    """One second of a quiet tone"""
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(8000)
        f.writeframes(b"".join(struct.pack("<h", int(4000 * math.sin(i / 3))) for i in range(8000)))


def get_checks(app: Client, chat_id: int, workdir: Path, args) -> dict:
    """The checks by name: functions that raise when Telegram refuses something"""
    photo = workdir / "red.png"
    photo.write_bytes(png((200, 60, 60)))
    tone = workdir / "tone.wav"
    write_tone(tone)
    text_file = workdir / "notes.txt"
    text_file.write_text("A test document")
    style = enums.RichTextStyle

    def send(*blocks):
        return app.send_rich_message(chat_id, blocks=list(blocks))

    def green():
        file = BytesIO(png((60, 160, 60)))
        file.name = "green.png"
        return file

    async def reuse_file_id():
        message = await send(RichPhoto(str(photo), caption="Uploaded"))
        assert message.rich_message and message.rich_message.photos, "the answer has no photos to take a file_id from"
        await send(RichPhoto(message.rich_message.photos[0].file_id, caption="Sent by file_id"))

    async def resend():
        message = await send(
            RichParagraph("Detected: #hashtag @telegram https://telegram.org a@example.com /start"),
            RichMap(6.9271, 79.8612, zoom=12, width=600, height=300),
            RichTable([["a", "b"], ["c", "d"]], has_header=True)
        )
        await app.send_rich_message(chat_id, rich_message=message.rich_message)
        await app.send_rich_message(chat_id, blocks=message.rich_message.rich_blocks)

    async def edit():
        message = await send(RichHeading("Before the edit"))
        await app.edit_rich_message(chat_id, message.id, blocks=[RichHeading("After the edit"), RichPhoto(green())])

    async def media_in_html():
        await app.send_rich_message(chat_id, rich_message=InputRichMessage(
            html='<h1>HTML</h1><img src="tg://photo?id=red"/>', media={"red": RichPhoto(str(photo))}
        ))

    async def inline_upload():
        # Inline results have no chat: only the upload is checked
        await InputRichMessageContent(blocks=[RichPhoto(str(photo))]).write(app, None)

    async def draft():
        await app.send_rich_message_draft(chat_id, 1, blocks=[RichThinking("Thinking...")])
        await app.send_rich_message_draft(chat_id, 1, markdown="# Draft")

    checks = {
        "photo from a path": lambda: send(RichPhoto(str(photo), caption="**Red**", credit="Hawkgram")),
        "photo from a file object": lambda: send(RichPhoto(green(), has_spoiler=True)),
        "photo from a URL": lambda: send(RichPhoto(PHOTO_URL)),
        "file_id of a sent photo": reuse_file_id,
        "document": lambda: send(RichDocument(str(text_file), caption="Document")),
        "audio": lambda: send(RichAudio(str(tone), performer="Hawkgram", title="Tone", duration=1)),
        "collage": lambda: send(RichCollage([RichPhoto(str(photo)), RichPhoto(green())], caption="Collage")),
        "slideshow": lambda: send(RichSlideshow([RichPhoto(str(photo)), RichPhoto(green())], caption="Slideshow")),
        "photo inside other blocks": lambda: send(RichDetails("Open", [RichPhoto(str(photo))], is_open=True)),
        "map": lambda: send(RichMap(6.9271, 79.8612, zoom=12, width=600, height=300, caption="Map")),
        "map without size": lambda: send(RichMap(6.9271, 79.8612)),
        "table": lambda: send(RichTable([
            ["Name", "Year"],
            ["**Avatar**", RichTableCell("2009", alignment=enums.RichBlockAlignment.RIGHT)],
            [RichTableCell("Both columns", colspan=2)]
        ], title="Table", has_header=True, is_bordered=True, is_striped=True)),
        "checklist": lambda: send(RichList([RichListItem("Done", is_checked=True),
                                            RichListItem("Open", is_checked=False)])),
        "numbered list": lambda: send(RichList(["One", "Two"], is_ordered=True, start=3,
                                               style=enums.RichListStyle.UPPER_ROMAN)),
        "reversed list": lambda: send(RichList(["Two", "One"], is_ordered=True, is_reversed=True)),
        "quotes": lambda: send(RichPullQuote("Pull quote", credit="Hawkgram"),
                               RichQuote("Quote", credit="Hawkgram", is_collapsed=True)),
        "anchor and footnote": lambda: send(
            RichParagraph("Go to the [end](#end) or the [note](#note)."), RichDivider(), RichAnchor("end"),
            RichHeading("End", size=3), RichParagraph(RichText("The note", anchor="note"))),
        "text pieces": lambda: send(RichParagraph([
            "H", RichText("2", style.SUBSCRIPT), "O, m", RichText("2", style.SUPERSCRIPT), ", ",
            RichText("marked", style.MARKED), ", ", RichMath("e = mc^2"), ", ",
            RichText("**not bold**", parse_mode=enums.ParseMode.DISABLED)])),
        "date": lambda: send(RichParagraph(["In ", RichDate("an hour", datetime.now() + timedelta(hours=1), "r"), ", ",
                                            RichDate("today", datetime.now(), "wDt")])),
        "code, formula, footer": lambda: send(RichCode("print(1)", "python"), RichMath("x^2"), RichFooter("Footer")),
        "received message sent again": resend,
        "edit with a new file": edit,
        "files in HTML": media_in_html,
        "upload for inline results": inline_upload,
    }

    if app.me.is_bot:
        user_id = chat_id if chat_id > 0 else app.me.id
        checks["buttons"] = lambda: send(
            RichButtonRow([RichButton("URL", url="https://telegram.org", style=enums.ButtonStyle.PRIMARY),
                           RichButton("Data", callback_data="x"), RichButton("Copy", copy_text="copied")]),
            RichButtonRow([RichButton("Disabled", is_disabled=True)]),
            RichParagraph(["A button ", RichButton("in a text", callback_data="y", style=enums.ButtonStyle.LINK)]))
        checks["profile button"] = lambda: send(RichButtonRow([RichButton("Profile", user_id=user_id)]))

        if chat_id > 0:
            checks["draft"] = draft

    for name, path, block in (("video", args.video, RichVideo), ("GIF", args.gif, RichAnimation),
                              ("voice message", args.voice, RichVoice)):
        if path:
            checks[name] = lambda block=block, path=path: send(block(path, caption="From a file"))

    return checks


async def run_checks(checks: dict) -> list:
    """Run every check, also after a failure; returns the names of those that failed"""
    failed = []

    for name, check in checks.items():
        try:
            await check()
        except Exception as e:
            failed.append(name)
            print(f"FAILED  {name}: {type(e).__name__}: {e}")
        else:
            print(f"ok      {name}")

        # Stay under Telegram's limit of about one message per second in a chat
        await asyncio.sleep(1.5)

    return failed


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--user", action="store_true", help="use SESSION_STRING instead of BOT_TOKEN")
    parser.add_argument("--video", help="a video file to send as a block")
    parser.add_argument("--gif", help="a GIF or a video without sound to send as a block")
    parser.add_argument("--voice", help="an OGG/OPUS file to send as a block")
    args = parser.parse_args()

    try:
        api_id = int(os.environ["API_ID"])
        api_hash = os.environ["API_HASH"]
        chat_id = int(os.environ["CHAT_ID"])

        if args.user or not os.environ.get("BOT_TOKEN"):
            credentials = {"session_string": os.environ["SESSION_STRING"]}
        else:
            credentials = {"bot_token": os.environ["BOT_TOKEN"]}
    except (KeyError, ValueError) as e:
        print(f"Missing or invalid environment variable: {e}. See the docstring of {Path(__file__).name}.")
        return 1

    with tempfile.TemporaryDirectory() as workdir:
        async with Client("rich_live", api_id=api_id, api_hash=api_hash, in_memory=True, no_updates=True,
                          **credentials) as app:
            print(f"Hawkgram {pyrogram.__version__}, {'bot' if app.me.is_bot else 'user'}, chat {chat_id}")
            checks = get_checks(app, chat_id, Path(workdir), args)
            failed = await run_checks(checks)

    print(f"{len(checks) - len(failed)} of {len(checks)} accepted")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
