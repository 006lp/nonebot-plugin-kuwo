from __future__ import annotations

import importlib
import itertools
import json
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import nonebot
import pytest
import respx
from nonebug import App

milky_adapter = pytest.importorskip("nonebot.adapters.milky")
milky_config = pytest.importorskip("nonebot.adapters.milky.config")
milky_event = pytest.importorskip("nonebot.adapters.milky.event")
milky_exception = pytest.importorskip("nonebot.adapters.milky.exception")
milky_message = pytest.importorskip("nonebot.adapters.milky.message")
milky_model_api = pytest.importorskip("nonebot.adapters.milky.model.api")


def import_plugin_module():
    return importlib.import_module("nonebot_plugin_kuwo")


def import_config_module():
    return importlib.import_module("nonebot_plugin_kuwo.config")


def import_models_module():
    return importlib.import_module("nonebot_plugin_kuwo.models")


def import_utils_module():
    return importlib.import_module("nonebot_plugin_kuwo.utils")


def import_uniseg_module():
    return importlib.import_module("nonebot_plugin_alconna.uniseg")


def make_milky_bot(ctx, monkeypatch: pytest.MonkeyPatch):
    adapter = milky_adapter.Adapter(nonebot.get_driver())
    ctx.patch_adapter(monkeypatch, adapter)
    return ctx.create_bot(
        base=milky_adapter.Bot,
        adapter=adapter,
        self_id="10000",
        info=milky_config.ClientInfo(host="127.0.0.1", port=3010),
    )


_MESSAGE_SEQ = itertools.count(1)


def make_group_message_event(text: str):
    return milky_event.GroupMessageEvent(
        time=1700000000,
        self_id=10000,
        data={
            "message_scene": "group",
            "peer_id": 20000,
            "message_seq": next(_MESSAGE_SEQ),
            "sender_id": 30000,
            "time": 1700000000,
            "segments": [{"type": "text", "data": {"text": text}}],
        },
    )


def make_friend_message_event(text: str):
    return milky_event.FriendMessageEvent(
        time=1700000000,
        self_id=10000,
        data={
            "message_scene": "friend",
            "peer_id": 30000,
            "message_seq": next(_MESSAGE_SEQ),
            "sender_id": 30000,
            "time": 1700000000,
            "segments": [{"type": "text", "data": {"text": text}}],
        },
    )


def make_search_song():
    models = import_models_module()
    return models.KuwoSearchSong(
        MUSICRID="MUSIC_553152678",
        NAME="Morning Dew Reflection.wav",
        ARTIST="rionos&Kangseoha&Kim Yoon",
        ALBUM="Morning Dew Reflection",
        DURATION=182,
    )


def make_detailed_media(
    *,
    format_name: str = "flac",
    bitrate: int = 2000,
    direct_url: str = "http://example.com/song.flac",
    cover_url: str | None = "http://example.com/cover.jpg",
):
    models = import_models_module()
    return models.KuwoDetailedTrackResource(
        rid="553152678",
        format=format_name,
        bitrate=bitrate,
        duration=182,
        direct_url=direct_url,
        cover_url=cover_url,
        title="Morning Dew Reflection.wav",
        artist="rionos&Kangseoha&Kim Yoon",
        album="Morning Dew Reflection",
    )


@pytest.mark.asyncio
async def test_milky_light_app_does_not_override_global_music_share_exporter() -> None:
    music_share = importlib.import_module(
        "nonebot_plugin_alconna.builtins.uniseg.music_share"
    )
    segment_module = importlib.import_module("nonebot_plugin_alconna.uniseg.segment")
    utils = import_utils_module()

    assert (
        segment_module.custom.EXPORTERS[music_share.MusicShare]
        is music_share.music_export
    )
    assert utils.MilkyLightApp in segment_module.custom.EXPORTERS


@pytest.mark.asyncio
async def test_milky_light_app_segment_exports_via_alconna(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    utils = import_utils_module()
    uniseg = import_uniseg_module()
    ark_json = '{"app":"com.tencent.music.lua","meta":{"music":{"title":"Test"}}}'

    async with app.test_api() as ctx:
        bot = make_milky_bot(ctx, monkeypatch)
        exported = await utils.build_milky_light_app_message(ark_json).export(
            bot, fallback=uniseg.FallbackStrategy.forbid
        )

    assert exported == milky_message.Message(
        [milky_message.MessageSegment.light_app(ark_json)]
    )


@pytest.mark.asyncio
async def test_milky_light_app_raises_serialize_failed_when_adapter_lacks_light_app(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    utils = import_utils_module()
    uniseg = import_uniseg_module()
    monkeypatch.delattr(milky_message.MessageSegment, "light_app")

    async with app.test_api() as ctx:
        bot = make_milky_bot(ctx, monkeypatch)
        with pytest.raises(uniseg.SerializeFailed):
            await utils.build_milky_light_app_message('{"app":"test"}').export(
                bot, fallback=uniseg.FallbackStrategy.forbid
            )


@pytest.mark.asyncio
async def test_milky_kwsearch_image_exports_base64_image(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = import_plugin_module()
    config_module = import_config_module()
    uniseg = import_uniseg_module()

    monkeypatch.setattr(
        plugin, "search_songs", AsyncMock(return_value=[make_search_song()])
    )
    monkeypatch.setattr(
        plugin,
        "render_search_results",
        AsyncMock(return_value=uniseg.UniMessage([uniseg.Image(raw=b"\x89PNGdata")])),
    )
    monkeypatch.setattr(
        plugin,
        "get_runtime_config",
        lambda: config_module.Config(kuwo_list_render_mode="image"),
    )

    async with app.test_matcher(plugin.kwsearch) as ctx:
        bot = make_milky_bot(ctx, monkeypatch)
        event = make_group_message_event("/kwsearch Morning")
        ctx.receive_event(bot, event)
        ctx.should_call_send(
            event,
            milky_message.Message(
                [milky_message.MessageSegment.image(raw=b"\x89PNGdata")]
            ),
            result=milky_model_api.MessageResponse(message_seq=10, time=1700000001),
        )


@pytest.mark.asyncio
async def test_milky_kw_record_sends_milky_record_segment(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = import_plugin_module()
    config_module = import_config_module()
    media = make_detailed_media(
        format_name="mp3", bitrate=128, direct_url="http://example.com/song.mp3"
    )
    get_media = AsyncMock(return_value=media)

    monkeypatch.setattr(
        plugin, "search_songs", AsyncMock(return_value=[make_search_song()])
    )
    monkeypatch.setattr(plugin, "get_song_media", get_media)
    monkeypatch.setattr(
        plugin,
        "get_runtime_config",
        lambda: config_module.Config(
            kuwo_track_render_mode="record", kuwo_default_quality="lossless"
        ),
    )

    async with app.test_matcher(plugin.kw) as ctx:
        bot = make_milky_bot(ctx, monkeypatch)
        event = make_group_message_event("/kw Morning")
        ctx.receive_event(bot, event)
        ctx.should_call_send(
            event,
            milky_message.Message(
                [milky_message.MessageSegment.record("http://example.com/song.mp3")]
            ),
            result=milky_model_api.MessageResponse(message_seq=11, time=1700000002),
        )

    get_media.assert_awaited_once_with("553152678", "128kmp3")


@pytest.mark.asyncio
@pytest.mark.parametrize("scene", ["group", "friend"])
async def test_milky_kwid_file_uploads_with_file_uri_and_pins_cache(
    app: App,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    scene: str,
) -> None:
    plugin = import_plugin_module()
    config_module = import_config_module()
    files_module = importlib.import_module("nonebot_plugin_kuwo.files")
    file_path = (tmp_path / "553152678_2000.flac").resolve()
    file_path.write_bytes(b"flac-bytes")
    media = make_detailed_media()

    monkeypatch.setattr(
        plugin, "get_song_detailed_media", AsyncMock(return_value=media)
    )
    monkeypatch.setattr(
        plugin, "download_track_file", AsyncMock(return_value=file_path)
    )
    monkeypatch.setattr(
        plugin,
        "get_runtime_config",
        lambda: config_module.Config(
            kuwo_track_render_mode="file", kuwo_default_quality="lossless"
        ),
    )

    pinned_during_upload: list[bool] = []
    real_pin = files_module.pin_track_file

    def spy_pin(path: Path):
        cm = real_pin(path)

        class _Wrapper:
            def __enter__(self):
                resolved = cm.__enter__()
                pinned_during_upload.append(
                    resolved in files_module._pinned_track_paths
                )
                return resolved

            def __exit__(self, *exc_info):
                return cm.__exit__(*exc_info)

        return _Wrapper()

    monkeypatch.setattr(plugin, "pin_track_file", spy_pin)

    expected_name = "[lossless]Morning Dew Reflection - rionos&Kangseoha&Kim Yoon.flac"
    async with app.test_matcher(plugin.kwid) as ctx:
        bot = make_milky_bot(ctx, monkeypatch)
        event = (
            make_group_message_event("/kwid 553152678")
            if scene == "group"
            else make_friend_message_event("/kwid 553152678")
        )
        ctx.receive_event(bot, event)
        if scene == "group":
            ctx.should_call_api(
                "upload_group_file",
                {
                    "group_id": 20000,
                    "url": file_path.as_uri(),
                    "file_name": expected_name,
                },
                result="file-id-group",
            )
        else:
            ctx.should_call_api(
                "upload_private_file",
                {
                    "user_id": 30000,
                    "url": file_path.as_uri(),
                    "file_name": expected_name,
                },
                result="file-id-private",
            )

    assert pinned_during_upload == [True]
    assert file_path not in files_module._pinned_track_paths


@pytest.mark.asyncio
async def test_milky_card_without_sign_url_falls_back_to_text_and_keeps_quality(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = import_plugin_module()
    config_module = import_config_module()
    utils = import_utils_module()
    media = make_detailed_media(bitrate=4000)
    get_media = AsyncMock(return_value=media)

    monkeypatch.setattr(plugin, "get_song_detailed_media", get_media)
    monkeypatch.setattr(
        plugin,
        "get_runtime_config",
        lambda: config_module.Config(
            kuwo_track_render_mode="card", kuwo_default_quality="hires"
        ),
    )

    expected_text = utils.format_track_text(
        rid="553152678",
        bitrate=4000,
        duration=182,
        direct_url="http://example.com/song.flac",
        title="Morning Dew Reflection.wav",
        artist="rionos&Kangseoha&Kim Yoon",
        album="Morning Dew Reflection",
    )

    async with app.test_matcher(plugin.kwid) as ctx:
        bot = make_milky_bot(ctx, monkeypatch)
        event = make_group_message_event("/kwid 553152678")
        ctx.receive_event(bot, event)
        ctx.should_call_send(
            event,
            milky_message.Message(
                [
                    milky_message.MessageSegment.image("http://example.com/cover.jpg"),
                    milky_message.MessageSegment.text(f"\n{expected_text}"),
                ]
            ),
            result=milky_model_api.MessageResponse(message_seq=12, time=1700000003),
        )

    get_media.assert_awaited_once_with("553152678", "4000kflac")


@pytest.mark.asyncio
@respx.mock
async def test_milky_card_with_sign_url_sends_light_app_and_caps_quality(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = import_plugin_module()
    config_module = import_config_module()
    sign_url = "https://sign.example.com/music_card/card"
    ark_payload = {
        "app": "com.tencent.music.lua",
        "view": "music",
        "config": {"token": "abc"},
        "meta": {"music": {"title": "Morning Dew Reflection.wav"}},
    }
    expected_json = json.dumps(ark_payload, ensure_ascii=False, separators=(",", ":"))
    media = make_detailed_media(bitrate=2000)
    get_media = AsyncMock(return_value=media)

    sign_route = respx.post(sign_url).mock(
        return_value=httpx.Response(200, json=ark_payload)
    )
    monkeypatch.setattr(
        plugin, "search_songs", AsyncMock(return_value=[make_search_song()])
    )
    monkeypatch.setattr(plugin, "get_song_media", get_media)
    monkeypatch.setattr(
        plugin,
        "get_runtime_config",
        lambda: config_module.Config(
            kuwo_track_render_mode="card",
            kuwo_default_quality="hires",
            kuwo_milky_music_sign_url=sign_url,
        ),
    )

    try:
        async with app.test_matcher(plugin.kw) as ctx:
            bot = make_milky_bot(ctx, monkeypatch)
            event = make_group_message_event("/kw Morning")
            ctx.receive_event(bot, event)
            ctx.should_call_send(
                event,
                milky_message.Message(
                    [milky_message.MessageSegment.light_app(expected_json)]
                ),
                result=milky_model_api.MessageResponse(message_seq=13, time=1700000004),
            )
    finally:
        await plugin.close_http_client()

    assert sign_route.called
    get_media.assert_awaited_once_with("553152678", "2000kflac")


@pytest.mark.asyncio
@respx.mock
async def test_milky_card_falls_back_to_text_when_signing_fails(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = import_plugin_module()
    config_module = import_config_module()
    utils = import_utils_module()
    sign_url = "https://sign.example.com/music_card/card"
    media = make_detailed_media(bitrate=2000)

    respx.post(sign_url).mock(return_value=httpx.Response(200, content=b""))
    monkeypatch.setattr(
        plugin, "get_song_detailed_media", AsyncMock(return_value=media)
    )
    monkeypatch.setattr(
        plugin,
        "get_runtime_config",
        lambda: config_module.Config(
            kuwo_track_render_mode="card",
            kuwo_milky_music_sign_url=sign_url,
        ),
    )

    expected_text = utils.format_track_text(
        rid="553152678",
        bitrate=2000,
        duration=182,
        direct_url="http://example.com/song.flac",
        title="Morning Dew Reflection.wav",
        artist="rionos&Kangseoha&Kim Yoon",
        album="Morning Dew Reflection",
    )

    try:
        async with app.test_matcher(plugin.kwid) as ctx:
            bot = make_milky_bot(ctx, monkeypatch)
            event = make_group_message_event("/kwid 553152678")
            ctx.receive_event(bot, event)
            ctx.should_call_send(
                event,
                milky_message.Message(
                    [
                        milky_message.MessageSegment.image(
                            "http://example.com/cover.jpg"
                        ),
                        milky_message.MessageSegment.text(f"\n{expected_text}"),
                    ]
                ),
                result=milky_model_api.MessageResponse(message_seq=14, time=1700000005),
            )
    finally:
        await plugin.close_http_client()


@pytest.mark.asyncio
@respx.mock
async def test_milky_card_falls_back_to_text_when_light_app_send_fails(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = import_plugin_module()
    config_module = import_config_module()
    utils = import_utils_module()
    sign_url = "https://sign.example.com/music_card/card"
    ark_payload = {
        "app": "com.tencent.music.lua",
        "view": "music",
        "meta": {"music": {"title": "Morning Dew Reflection.wav"}},
    }
    expected_json = json.dumps(ark_payload, ensure_ascii=False, separators=(",", ":"))
    media = make_detailed_media(bitrate=2000)

    respx.post(sign_url).mock(return_value=httpx.Response(200, json=ark_payload))
    monkeypatch.setattr(
        plugin, "get_song_detailed_media", AsyncMock(return_value=media)
    )
    monkeypatch.setattr(
        plugin,
        "get_runtime_config",
        lambda: config_module.Config(
            kuwo_track_render_mode="card",
            kuwo_milky_music_sign_url=sign_url,
        ),
    )

    expected_text = utils.format_track_text(
        rid="553152678",
        bitrate=2000,
        duration=182,
        direct_url="http://example.com/song.flac",
        title="Morning Dew Reflection.wav",
        artist="rionos&Kangseoha&Kim Yoon",
        album="Morning Dew Reflection",
    )

    try:
        async with app.test_matcher(plugin.kwid) as ctx:
            bot = make_milky_bot(ctx, monkeypatch)
            event = make_group_message_event("/kwid 553152678")
            ctx.receive_event(bot, event)
            ctx.should_call_send(
                event,
                milky_message.Message(
                    [milky_message.MessageSegment.light_app(expected_json)]
                ),
                exception=milky_exception.ActionFailed(
                    retcode=-1, message="light_app unsupported"
                ),
            )
            ctx.should_call_send(
                event,
                milky_message.Message(
                    [
                        milky_message.MessageSegment.image(
                            "http://example.com/cover.jpg"
                        ),
                        milky_message.MessageSegment.text(f"\n{expected_text}"),
                    ]
                ),
                result=milky_model_api.MessageResponse(message_seq=15, time=1700000006),
            )
    finally:
        await plugin.close_http_client()


@pytest.mark.asyncio
@respx.mock
async def test_milky_card_falls_back_to_text_when_adapter_lacks_light_app(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = import_plugin_module()
    config_module = import_config_module()
    utils = import_utils_module()
    sign_url = "https://sign.example.com/music_card/card"
    ark_payload = {
        "app": "com.tencent.music.lua",
        "view": "music",
        "meta": {"music": {"title": "Morning Dew Reflection.wav"}},
    }
    media = make_detailed_media(bitrate=2000)

    respx.post(sign_url).mock(return_value=httpx.Response(200, json=ark_payload))
    monkeypatch.delattr(milky_message.MessageSegment, "light_app")
    monkeypatch.setattr(
        plugin, "get_song_detailed_media", AsyncMock(return_value=media)
    )
    monkeypatch.setattr(
        plugin,
        "get_runtime_config",
        lambda: config_module.Config(
            kuwo_track_render_mode="card",
            kuwo_milky_music_sign_url=sign_url,
        ),
    )

    expected_text = utils.format_track_text(
        rid="553152678",
        bitrate=2000,
        duration=182,
        direct_url="http://example.com/song.flac",
        title="Morning Dew Reflection.wav",
        artist="rionos&Kangseoha&Kim Yoon",
        album="Morning Dew Reflection",
    )

    try:
        async with app.test_matcher(plugin.kwid) as ctx:
            bot = make_milky_bot(ctx, monkeypatch)
            event = make_group_message_event("/kwid 553152678")
            ctx.receive_event(bot, event)
            ctx.should_call_send(
                event,
                milky_message.Message(
                    [
                        milky_message.MessageSegment.image(
                            "http://example.com/cover.jpg"
                        ),
                        milky_message.MessageSegment.text(f"\n{expected_text}"),
                    ]
                ),
                result=milky_model_api.MessageResponse(message_seq=16, time=1700000007),
            )
    finally:
        await plugin.close_http_client()
