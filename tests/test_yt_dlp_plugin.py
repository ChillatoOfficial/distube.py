import sys
from types import SimpleNamespace

import pytest

from distube import Playlist, Song, YtDlpPlugin


VIDEO = {
    "id": "video-1",
    "title": "Video One",
    "duration": 123,
    "webpage_url": "https://video.test/watch/video-1",
    "thumbnail": "https://img.test/1.jpg",
    "view_count": 10,
    "like_count": 2,
    "uploader": "Uploader",
    "uploader_url": "https://video.test/uploader",
    "extractor_key": "Example",
    "age_limit": 18,
    "url": "https://cdn.test/audio-1",
}
VIDEO_TWO = {
    **VIDEO,
    "id": "video-2",
    "title": "Video Two",
    "webpage_url": "https://video.test/watch/video-2",
    "url": "https://cdn.test/audio-2",
}
PLAYLIST = {
    "id": "list-1",
    "title": "A Playlist",
    "webpage_url": "https://video.test/list/list-1",
    "entries": [VIDEO, VIDEO_TWO],
}


class FakeExtractor:
    def suitable(self, url):
        return "video.test" in url


class FakeGeneric:
    pass


class FakeYoutubeDL:
    def __init__(self, options, responses, calls):
        self.options = options
        self.responses = responses
        self.calls = calls

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def extract_info(self, target, download=False):
        self.calls.append((target, download, self.options))
        return self.responses[target]


def fake_yt_dlp(responses, calls):
    return SimpleNamespace(
        YoutubeDL=lambda options: FakeYoutubeDL(options, responses, calls),
        gen_extractors=lambda: [FakeExtractor()],
        extractor=SimpleNamespace(GenericIE=FakeGeneric),
    )


@pytest.mark.asyncio
async def test_lazy_import_validate_and_video_resolution(monkeypatch):
    calls = []
    module = fake_yt_dlp({VIDEO["webpage_url"]: VIDEO}, calls)
    imported = []

    def import_module(name):
        imported.append(name)
        return module

    monkeypatch.setattr("distube.plugins.yt_dlp.importlib.import_module", import_module)
    plugin = YtDlpPlugin({"cookiefile": "cookies.txt"})
    assert imported == []
    assert await plugin.validate(VIDEO["webpage_url"])
    assert imported == ["yt_dlp"]

    song = await plugin.resolve(VIDEO["webpage_url"], metadata={"request": 1})
    assert isinstance(song, Song)
    assert song.id == "video-1"
    assert song.source == "example"
    assert song.age_restricted is True
    assert song.metadata == {"request": 1}
    assert song.plugin is plugin
    assert calls[0][2]["cookiefile"] == "cookies.txt"


@pytest.mark.asyncio
async def test_playlist_search_stream_and_related(monkeypatch):
    calls = []
    responses = {
        PLAYLIST["webpage_url"]: PLAYLIST,
        "ytsearch1:hello": {"entries": [VIDEO]},
        VIDEO["webpage_url"]: VIDEO,
        "ytsearch10:Video One": {"entries": [VIDEO, VIDEO_TWO]},
    }
    monkeypatch.setitem(sys.modules, "yt_dlp", fake_yt_dlp(responses, calls))
    plugin = YtDlpPlugin()

    playlist = await plugin.resolve(PLAYLIST["webpage_url"])
    assert isinstance(playlist, Playlist)
    assert playlist.id == "list-1"
    assert [song.id for song in playlist.songs] == ["video-1", "video-2"]
    assert all(song.playlist is playlist for song in playlist.songs)

    found = await plugin.search_song("hello")
    assert found is not None and found.id == "video-1"
    assert await plugin.get_stream_url(found) == "https://cdn.test/audio-1"
    related = await plugin.get_related_songs(found)
    assert [song.id for song in related] == ["video-2"]


@pytest.mark.asyncio
async def test_stream_rejects_video_only_info_url_and_uses_requested_audio(monkeypatch):
    calls = []
    info = {
        **VIDEO,
        "url": "https://cdn.test/video-only",
        "acodec": "none",
        "vcodec": "avc1",
        "requested_formats": [
            {
                "url": "https://cdn.test/requested-video",
                "acodec": "none",
                "vcodec": "avc1",
                "tbr": 2000,
            },
            {
                "url": "https://cdn.test/requested-audio",
                "acodec": "opus",
                "vcodec": "none",
                "abr": 128,
            },
        ],
    }
    monkeypatch.setitem(sys.modules, "yt_dlp", fake_yt_dlp({VIDEO["webpage_url"]: info}, calls))
    plugin = YtDlpPlugin()
    song = plugin._to_song(VIDEO)

    assert await plugin.get_stream_url(song) == "https://cdn.test/requested-audio"
    assert calls[0][2]["format"] == "bestaudio/best"
    assert calls[0][2]["noplaylist"] is True


@pytest.mark.asyncio
async def test_stream_prefers_requested_audio_over_combined_info_url(monkeypatch):
    calls = []
    info = {
        **VIDEO,
        "url": "https://cdn.test/combined",
        "acodec": "aac",
        "vcodec": "avc1",
        "requested_formats": [
            {
                "url": "https://cdn.test/requested-audio",
                "acodec": "opus",
                "vcodec": "none",
                "abr": 160,
            }
        ],
    }
    monkeypatch.setitem(sys.modules, "yt_dlp", fake_yt_dlp({VIDEO["webpage_url"]: info}, calls))
    plugin = YtDlpPlugin()

    assert await plugin.get_stream_url(plugin._to_song(VIDEO)) == "https://cdn.test/requested-audio"


@pytest.mark.asyncio
async def test_missing_optional_dependency_is_clear(monkeypatch):
    def missing(name):
        raise ImportError(name)

    monkeypatch.setattr("distube.plugins.yt_dlp.importlib.import_module", missing)
    plugin = YtDlpPlugin()
    with pytest.raises(RuntimeError, match="distube-python\\[yt-dlp\\]"):
        await plugin.validate("https://video.test/watch/1")
