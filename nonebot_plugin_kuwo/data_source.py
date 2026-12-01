from __future__ import annotations

import asyncio
import json
import secrets
import string

import httpx
from nonebot import logger
from nonebot.compat import type_validate_python
from pydantic import ValidationError

from .config import get_runtime_config
from .models import (
    KuwoDetailedTrackResource,
    KuwoSearchResponse,
    KuwoSearchSong,
    KuwoTrackDetail,
    KuwoTrackDetailResponse,
    KuwoTrackLinkData,
    KuwoTrackLinkResponse,
    KuwoTrackResource,
)
from .utils import redact_url_for_log

SEARCH_API_URL = "http://search.kuwo.cn/r.s"
TRACK_API_URL = "https://changenotice.kuwo.cn/mobi.s"
DETAIL_API_URL = "http://musicpay.kuwo.cn/music.pay"
DEFAULT_TIMEOUT = httpx.Timeout(10.0, connect=10.0)
TRACK_USER_ALPHABET = string.ascii_lowercase + string.digits
TRACK_USER_LENGTH = 16
MAX_MUSIC_SIGN_RESPONSE_BYTES = 256 * 1024

_client: httpx.AsyncClient | None = None
_track_proxy_client: httpx.AsyncClient | None = None
_track_proxy_client_url: str | None = None
_client_lock = asyncio.Lock()
_track_proxy_client_lock = asyncio.Lock()


class KuwoSearchError(Exception):
    """Base exception for Kuwo search failures."""


class KuwoSearchNetworkError(KuwoSearchError):
    """Raised when the remote search service is unavailable."""


class KuwoSearchResponseError(KuwoSearchError):
    """Raised when the remote response cannot be parsed."""


class KuwoTrackError(Exception):
    """Base exception for track resource failures."""


class KuwoTrackNetworkError(KuwoTrackError):
    """Raised when the remote track service is unavailable."""


class KuwoTrackResponseError(KuwoTrackError):
    """Raised when the remote track response cannot be parsed."""


class KuwoUnsupportedFormatError(KuwoTrackError):
    """Raised when the track format cannot be sent as a playable file yet."""


async def get_http_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        async with _client_lock:
            if _client is None:
                _client = httpx.AsyncClient(timeout=DEFAULT_TIMEOUT)
    return _client


def redact_proxy_url(proxy_url: str) -> str:
    return redact_url_for_log(proxy_url)


def redact_sign_url(sign_url: str) -> str:
    return redact_url_for_log(sign_url, redact_query=True)


async def get_track_proxy_http_client(proxy_url: str) -> httpx.AsyncClient:
    global _track_proxy_client, _track_proxy_client_url
    if _track_proxy_client is None or _track_proxy_client_url != proxy_url:
        async with _track_proxy_client_lock:
            if _track_proxy_client is not None and _track_proxy_client_url != proxy_url:
                await _track_proxy_client.aclose()
                _track_proxy_client = None
                _track_proxy_client_url = None

            if _track_proxy_client is None:
                _track_proxy_client = httpx.AsyncClient(
                    timeout=DEFAULT_TIMEOUT,
                    proxy=proxy_url,
                )
                _track_proxy_client_url = proxy_url
                logger.info(
                    "Initialized kuwo track proxy http client: proxy={}",
                    redact_proxy_url(proxy_url),
                )
    return _track_proxy_client


async def initialize_http_client() -> None:
    await get_http_client()
    proxy_url = get_runtime_config().kuwo_track_proxy_url
    if proxy_url:
        await get_track_proxy_http_client(proxy_url)


async def close_http_client() -> None:
    global _client, _track_proxy_client, _track_proxy_client_url
    if _client is not None:
        await _client.aclose()
        _client = None
    if _track_proxy_client is not None:
        await _track_proxy_client.aclose()
        _track_proxy_client = None
        _track_proxy_client_url = None


async def search_songs(keyword: str, limit: int) -> list[KuwoSearchSong]:
    client = await get_http_client()
    params = {
        "allpay": 1,
        "all": keyword,
        "pn": 0,
        "rn": limit,
        "vipver": 1,
        "show_copyright_off": 1,
        "correct": 1,
        "ft": "music",
        "encoding": "utf8",
        "rformat": "json",
        "vermerge": 1,
        "mobi": 1,
        "issubtitle": 1,
    }
    logger.debug(
        "Requesting kuwo search api: keyword={}, limit={}, url={}",
        keyword,
        limit,
        SEARCH_API_URL,
    )
    try:
        response = await client.get(SEARCH_API_URL, params=params)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise KuwoSearchNetworkError("search request failed") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise KuwoSearchResponseError("search response is not valid json") from exc

    try:
        search_response = type_validate_python(KuwoSearchResponse, payload)
    except ValidationError as exc:
        raise KuwoSearchResponseError("search response schema mismatch") from exc
    logger.info(
        "Kuwo search api succeeded: keyword={}, song_count={}",
        keyword,
        len(search_response.songs),
    )
    return search_response.songs[:limit]


async def get_song_media(rid: str, br: str) -> KuwoTrackResource:
    track_data, cover_url = await asyncio.gather(
        get_song_link(rid, br),
        get_song_cover(rid),
    )
    return KuwoTrackResource(
        rid=rid,
        format=track_data.format,
        ekey=track_data.ekey,
        bitrate=track_data.bitrate,
        duration=track_data.duration,
        direct_url=track_data.direct_url,
        cover_url=cover_url,
    )


async def get_song_detailed_media(rid: str, br: str) -> KuwoDetailedTrackResource:
    track_data, detail = await asyncio.gather(
        get_song_link(rid, br),
        get_song_detail(rid),
    )
    return KuwoDetailedTrackResource(
        rid=rid,
        format=track_data.format,
        ekey=track_data.ekey,
        bitrate=track_data.bitrate,
        duration=track_data.duration,
        direct_url=track_data.direct_url,
        cover_url=detail.cover_url,
        title=detail.name,
        artist=detail.artist,
        album=detail.album,
    )


async def get_song_link(rid: str, br: str) -> KuwoTrackLinkData:
    proxy_url = get_runtime_config().kuwo_track_proxy_url
    client = (
        await get_track_proxy_http_client(proxy_url)
        if proxy_url
        else await get_http_client()
    )
    params = {
        "f": "web",
        "source": "kwplayer_ar_8.5.5.0_keluze.apk",
        "type": "convert_url_with_sign",
        "rid": rid,
        "br": br,
        "user": generate_track_user(),
    }
    logger.debug(
        "Requesting kuwo track api: rid={}, br={}, url={}, proxy={}",
        rid,
        br,
        TRACK_API_URL,
        redact_proxy_url(proxy_url) if proxy_url else "<disabled>",
    )
    try:
        response = await client.get(TRACK_API_URL, params=params)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise KuwoTrackNetworkError("track request failed") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise KuwoTrackResponseError("track response is not valid json") from exc

    try:
        track_response = type_validate_python(KuwoTrackLinkResponse, payload)
    except ValidationError as exc:
        raise KuwoTrackResponseError("track response schema mismatch") from exc

    if track_response.code != 200:
        raise KuwoTrackResponseError(f"track response code is {track_response.code}")
    logger.debug(
        "Kuwo track link resolved: requested_rid={}, response_rid={}, br={}, "
        "format={}, bitrate={}, duration={}, direct_url={}",
        rid,
        track_response.data.rid,
        br,
        track_response.data.format,
        track_response.data.bitrate,
        track_response.data.duration,
        track_response.data.direct_url,
    )
    return track_response.data


def generate_track_user() -> str:
    return "".join(
        secrets.choice(TRACK_USER_ALPHABET) for _ in range(TRACK_USER_LENGTH)
    )


async def get_song_detail(rid: str) -> KuwoTrackDetail:
    client = await get_http_client()
    params = {
        "src": "kwplayer_ar_11.3.1.1_40.apk",
        "op": "query",
        "action": "play",
        "ids": rid,
    }
    logger.debug(
        "Requesting kuwo track detail api: rid={}, url={}", rid, DETAIL_API_URL
    )
    try:
        response = await client.get(DETAIL_API_URL, params=params)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise KuwoTrackNetworkError("track detail request failed") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise KuwoTrackResponseError("track detail response is not valid json") from exc

    try:
        detail_response = type_validate_python(KuwoTrackDetailResponse, payload)
    except ValidationError as exc:
        raise KuwoTrackResponseError("track detail response schema mismatch") from exc

    if detail_response.errorcode != 0:
        raise KuwoTrackResponseError(
            f"track detail response error is {detail_response.errorcode}"
        )
    if detail_response.result.lower() != "ok" or not detail_response.songs:
        raise KuwoTrackResponseError("track detail response missing songs")
    detail = detail_response.songs[0]
    logger.debug(
        "Kuwo track detail resolved: requested_rid={}, response_rid={}, "
        "title={}, artist={}, album={}, cover_url={}",
        rid,
        detail.song_id,
        detail.name,
        detail.artist,
        detail.album,
        detail.cover_url,
    )
    return detail


async def get_song_cover(rid: str) -> str | None:
    try:
        detail = await get_song_detail(rid)
    except KuwoTrackError as exc:
        logger.debug(
            "Kuwo song detail cover unavailable; falling back to search cover: "
            "rid={}, error={}",
            rid,
            exc,
        )
        return None

    logger.debug(
        "Kuwo song cover resolved: rid={}, source=track_detail, cover_url={}",
        rid,
        detail.cover_url,
    )
    return detail.cover_url


def _is_valid_ark_object(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    app = value.get("app")
    if isinstance(app, str) and app.strip():
        return True
    meta = value.get("meta")
    view = value.get("view")
    return (
        isinstance(meta, dict)
        and bool(meta)
        and isinstance(view, str)
        and bool(view.strip())
    )


def _extract_signed_light_app_json(payload: object) -> str:
    candidate = payload
    if (
        isinstance(candidate, dict)
        and not _is_valid_ark_object(candidate)
        and "data" in candidate
    ):
        candidate = candidate["data"]
    if isinstance(candidate, str):
        text = candidate.strip()
        if not text:
            raise KuwoTrackResponseError("music card sign response is empty")
        try:
            candidate = json.loads(text)
        except ValueError as exc:
            raise KuwoTrackResponseError(
                "music card sign response data is not valid json"
            ) from exc
    if not _is_valid_ark_object(candidate):
        raise KuwoTrackResponseError("music card sign response is not a valid ark json")
    return json.dumps(candidate, ensure_ascii=False, separators=(",", ":"))


async def sign_milky_music_card(
    *,
    sign_url: str,
    url: str,
    audio: str,
    title: str,
    singer: str,
    image: str | None = None,
) -> str:
    client = await get_http_client()
    request_payload: dict[str, str] = {
        "type": "custom",
        "subtype": "kuwo",
        "url": url,
        "audio": audio,
        "title": title,
        "singer": singer,
    }
    if image:
        request_payload["image"] = image

    redacted_url = redact_sign_url(sign_url)
    logger.debug(
        "Requesting milky music card sign api: sign_url={}, title={}, singer={}",
        redacted_url,
        title,
        singer,
    )
    try:
        async with client.stream(
            "POST",
            sign_url,
            json=request_payload,
        ) as response:
            response.raise_for_status()
            raw = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=16 * 1024):
                if len(raw) + len(chunk) > MAX_MUSIC_SIGN_RESPONSE_BYTES:
                    raise KuwoTrackResponseError(
                        "music card sign response exceeds the 256 KiB limit"
                    )
                raw.extend(chunk)
    except httpx.HTTPError as exc:
        raise KuwoTrackNetworkError("music card sign request failed") from exc

    if not raw:
        raise KuwoTrackResponseError("music card sign response is empty")

    try:
        decoded = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise KuwoTrackResponseError(
            "music card sign response is not valid json"
        ) from exc

    signed_json = _extract_signed_light_app_json(decoded)
    logger.debug(
        "Milky music card signed successfully: sign_url={}, payload_length={}",
        redacted_url,
        len(signed_json),
    )
    return signed_json
