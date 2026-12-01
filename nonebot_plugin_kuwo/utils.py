from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Coroutine, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlparse

from nonebot import logger
from nonebot.adapters import Bot
from nonebot_plugin_alconna.builtins.uniseg.music_share import (
    MusicShare,
    MusicShareKind,
)
from nonebot_plugin_alconna.uniseg import (
    FallbackStrategy,
    File,
    Image,
    Segment,
    SerializeFailed,
    SupportAdapter,
    Text,
    UniMessage,
    Voice,
    custom_handler,
)
from nonebot_plugin_alconna.uniseg.exporter import MessageExporter

from .config import KuwoQuality, TrackRenderMode

_MUSICRID_RE = re.compile(r"(?:MUSIC_)?(?P<song_id>\d+)$")
_AUDIO_SUFFIX_RE = re.compile(r"\.(?:aac|flac|mflac|mgg|mp3|ogg|wav)$", re.IGNORECASE)
_INVALID_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_Result = TypeVar("_Result")


async def wait_for_completion(coroutine: Coroutine[Any, Any, _Result]) -> _Result:
    """Keep the caller's resource lock until uncancellable work has finished."""
    task = asyncio.create_task(coroutine)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:  # noqa: BLE001
                break
        if not task.cancelled():
            task.exception()
        raise


def normalize_musicrid(value: str) -> str:
    match = _MUSICRID_RE.fullmatch(value.strip())
    if not match:
        raise ValueError(f"invalid musicrid: {value}")
    return match.group("song_id")


def join_keyword_parts(parts: Sequence[str]) -> str:
    return " ".join(part.strip() for part in parts if part and part.strip())


def format_search_result_line(index: int, song_id: str, name: str, artist: str) -> str:
    return f"{index}. {song_id} {name}-{artist}"


def strip_url_query(url: str) -> str:
    return url.split("?", maxsplit=1)[0]


def validate_http_url(value: str) -> str:
    normalized = value.strip()
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"unsupported http url: {value}")
    return normalized


def sanitize_optional_http_url(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    try:
        return validate_http_url(normalized)
    except ValueError:
        logger.warning("Ignoring non-HTTP(S) URL: {}", normalized)
        return None


def redact_url_for_log(url: str, *, redact_query: bool = False) -> str:
    parsed = urlparse(url)
    redacted = url
    if parsed.username or parsed.password:
        host = parsed.netloc.rsplit("@", maxsplit=1)[-1]
        redacted = redacted.replace(parsed.netloc, f"***@{host}", 1)
    if redact_query and parsed.query:
        base, _, _ = redacted.partition("?")
        redacted = f"{base}?***"
    return redacted


@dataclass
class MilkyLightApp(Segment):
    """Plugin-scoped Milky light_app segment to avoid mutating global MusicShare."""

    json_payload: str


@custom_handler(MilkyLightApp)
async def _export_milky_light_app(
    exporter: MessageExporter,
    seg: MilkyLightApp,
    bot: Bot | None,
    fallback: bool | FallbackStrategy,
):
    if exporter.get_adapter() is SupportAdapter.milky:
        from nonebot.adapters.milky.message import MessageSegment

        light_app = getattr(MessageSegment, "light_app", None)
        if light_app is None:
            raise SerializeFailed(
                "Current nonebot-adapter-milky does not support light_app "
                "(requires >=1.2.0)"
            )
        return light_app(seg.json_payload)
    return None


def build_milky_light_app_message(json_payload: str) -> UniMessage:
    return UniMessage([MilkyLightApp(json_payload=json_payload)])


def _strip_audio_suffix(value: str) -> str:
    return _AUDIO_SUFFIX_RE.sub("", value.strip())


def _sanitize_filename_part(value: str, fallback: str) -> str:
    sanitized = _INVALID_FILENAME_CHARS_RE.sub(" ", value)
    sanitized = re.sub(r"\s+", " ", sanitized).strip(" .")
    return sanitized or fallback


def format_track_file_name(
    *,
    quality: KuwoQuality,
    file_path: Path,
    rid: str,
    title: str | None = None,
    artist: str | None = None,
) -> str:
    title_part = _sanitize_filename_part(
        _strip_audio_suffix(title or ""),
        f"歌曲 ID {rid}",
    )
    artist_part = _sanitize_filename_part(artist or "", "")
    track_name = f"{title_part} - {artist_part}" if artist_part else title_part
    return f"[{quality.value}]{track_name}{file_path.suffix}"


def format_track_text(
    *,
    rid: str,
    bitrate: int,
    duration: int,
    direct_url: str,
    ekey: str | None = None,
    title: str | None = None,
    artist: str | None = None,
    album: str | None = None,
) -> str:
    lines: list[str] = []
    if title and artist:
        lines.append(f"{title} - {artist}")
    elif title:
        lines.append(title)
    else:
        lines.append(f"歌曲 ID：{rid}")

    if album:
        lines.append(f"专辑：{album}")

    lines.append(f"时长：{duration}s")
    lines.append(f"码率：{bitrate} kbps")
    if ekey:
        lines.append(f"ekey：{ekey}")
    lines.append(f"直链：{direct_url}")
    return "\n".join(lines)


def format_track_card_content(
    *,
    artist: str | None = None,
    album: str | None = None,
    bitrate: int,
    duration: int,
) -> str:
    parts = [value for value in (artist, album) if value]
    if parts:
        return " | ".join(parts)
    return f"{duration}s | {bitrate} kbps"


def build_track_message(
    *,
    render_mode: TrackRenderMode,
    rid: str,
    quality: KuwoQuality,
    bitrate: int,
    duration: int,
    direct_url: str,
    ekey: str | None = None,
    local_file_path: str | Path | None = None,
    cover_url: str | None = None,
    title: str | None = None,
    artist: str | None = None,
    album: str | None = None,
) -> str | UniMessage:
    safe_direct_url = validate_http_url(direct_url)
    safe_cover_url = sanitize_optional_http_url(cover_url)

    if render_mode is TrackRenderMode.FILE:
        if not local_file_path:
            raise ValueError("local_file_path is required for file mode")
        file_path = Path(local_file_path)
        file_name = format_track_file_name(
            quality=quality,
            file_path=file_path,
            rid=rid,
            title=title,
            artist=artist,
        )
        return UniMessage([File(path=file_path, name=file_name)])

    if render_mode is TrackRenderMode.RECORD:
        return UniMessage([Voice(url=safe_direct_url)])

    if render_mode is TrackRenderMode.CARD:
        card = MusicShare(
            kind=MusicShareKind.KuwoMusic,
            url=safe_direct_url,
            audio=safe_direct_url,
            title=title or f"歌曲 ID {rid}",
            content=format_track_card_content(
                artist=artist,
                album=album,
                bitrate=bitrate,
                duration=duration,
            ),
            thumbnail=safe_cover_url,
        )
        logger.debug(
            "Music card payload before protocol signing: rid={}, quality={}, "
            "bitrate={}, duration={}, artist={}, album={}, payload={}",
            rid,
            quality.value,
            bitrate,
            duration,
            artist,
            album,
            json.dumps(card.data, ensure_ascii=False),
        )
        return UniMessage([card])

    text = format_track_text(
        rid=rid,
        bitrate=bitrate,
        duration=duration,
        direct_url=safe_direct_url,
        ekey=ekey,
        title=title,
        artist=artist,
        album=album,
    )
    if not safe_cover_url:
        return text
    return UniMessage([Image(url=safe_cover_url), Text(f"\n{text}")])
