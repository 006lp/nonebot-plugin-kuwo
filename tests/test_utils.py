from __future__ import annotations

import importlib
from pathlib import Path

import pytest


def import_utils_module():
    return importlib.import_module("nonebot_plugin_kuwo.utils")


def import_config_module():
    return importlib.import_module("nonebot_plugin_kuwo.config")


def test_normalize_musicrid() -> None:
    utils_module = import_utils_module()
    assert utils_module.normalize_musicrid("MUSIC_553152678") == "553152678"
    assert utils_module.normalize_musicrid("553152678") == "553152678"


def test_normalize_musicrid_rejects_invalid_value() -> None:
    utils_module = import_utils_module()
    with pytest.raises(ValueError):
        utils_module.normalize_musicrid("KW_553152678")


def test_join_keyword_parts() -> None:
    utils_module = import_utils_module()
    assert utils_module.join_keyword_parts(("  hello", "world  ", "")) == "hello world"


def test_strip_url_query() -> None:
    utils_module = import_utils_module()
    assert utils_module.strip_url_query(
        "http://example.com/song.flac?bitrate$2000"
    ) == ("http://example.com/song.flac")


def test_format_track_file_name_uses_quality_metadata_and_real_suffix() -> None:
    utils_module = import_utils_module()
    config_module = import_config_module()

    file_name = utils_module.format_track_file_name(
        quality=config_module.KuwoQuality.LOSSLESS,
        file_path=Path("C:/tmp/553152678_2000.flac"),
        rid="553152678",
        title="Summer/Pockets: Reflection?.mflac",
        artist="VISUAL ARTS&Key Sounds Label|rionos",
    )

    assert (
        file_name
        == "[lossless]Summer Pockets Reflection - VISUAL ARTS&Key Sounds Label rionos.flac"
    )


def test_format_track_text() -> None:
    utils_module = import_utils_module()
    text = utils_module.format_track_text(
        rid="553152678",
        title="Morning Dew Reflection.wav",
        artist="rionos",
        album="Morning Dew Reflection",
        duration=242,
        bitrate=2000,
        ekey="sample-ekey",
        direct_url="http://example.com/song.flac",
    )

    assert text == (
        "Morning Dew Reflection.wav - rionos\n"
        "专辑：Morning Dew Reflection\n"
        "时长：242s\n"
        "码率：2000 kbps\n"
        "ekey：sample-ekey\n"
        "直链：http://example.com/song.flac"
    )


def test_build_track_message_rejects_non_http_direct_url() -> None:
    utils_module = import_utils_module()
    config_module = import_config_module()

    with pytest.raises(ValueError, match="unsupported http url"):
        utils_module.build_track_message(
            render_mode=config_module.TrackRenderMode.RECORD,
            rid="553152678",
            quality=config_module.KuwoQuality.STANDARD,
            bitrate=128,
            duration=182,
            direct_url="file:///etc/passwd",
        )


def test_build_track_message_drops_non_http_cover_url() -> None:
    utils_module = import_utils_module()
    config_module = import_config_module()

    result = utils_module.build_track_message(
        render_mode=config_module.TrackRenderMode.TEXT,
        rid="553152678",
        quality=config_module.KuwoQuality.STANDARD,
        bitrate=128,
        duration=182,
        direct_url="http://example.com/song.mp3",
        cover_url="file:///etc/passwd",
        title="Morning",
    )

    assert isinstance(result, str)
    assert "http://example.com/song.mp3" in result
