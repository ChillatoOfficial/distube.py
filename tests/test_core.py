import asyncio
import sys
from types import SimpleNamespace

import pytest

from distube import DisTube, DisTubeError, Events, RepeatMode, Song, TaskQueue
from distube.voice import DiscordVoiceAdapter


class FakeSource:
    def __init__(self, url, **kwargs):
        self.url = url
        self.kwargs = kwargs


class FakeTransformer:
    def __init__(self, source, volume):
        self.source = source
        self.volume = volume


class FakeVoiceClient:
    def __init__(self, channel):
        self.channel = channel
        self.guild = channel.guild
        self.source = None
        self.after = None
        self.stopped = 0
        self.playing = False
        self.paused = False
        self.disconnect_calls = []

    def play(self, source, *, after=None):
        if self.playing:
            raise RuntimeError("Already playing")
        self.source = source
        self.after = after
        self.playing = True

    def stop(self):
        self.stopped += 1
        self.playing = False

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    async def disconnect(self, *, force=False):
        self.disconnect_calls.append(force)
        self.channel = None
        self.guild.voice_client = None

    async def move_to(self, channel):
        self.channel = channel


class FakeChannel:
    def __init__(self):
        self.guild = SimpleNamespace(id="guild", voice_client=None, members=SimpleNamespace(me=None))
        self.id = "voice"
        self.client = None

    async def connect(self, *, reconnect=True, timeout=60, self_deaf=True, self_mute=False):
        self.connect_options = {
            "reconnect": reconnect,
            "timeout": timeout,
            "self_deaf": self_deaf,
            "self_mute": self_mute,
        }
        self.client = FakeVoiceClient(self)
        self.guild.voice_client = self.client
        return self.client


class Plugin:
    type = SimpleNamespace()

    def init(self, distube):
        self.distube = distube

    async def validate(self, url):
        return url.startswith("https://example.test")

    async def resolve(self, url, **options):
        return Song({"source": "test", "id": url.rsplit("/", 1)[-1], "url": url, "playFromSource": True, "plugin": self}, **options)

    async def get_stream_url(self, song):
        return song.url

    async def get_related_songs(self, song):
        return [await self.resolve("https://example.test/related")]


def install_fake_discord(monkeypatch):
    monkeypatch.setitem(sys.modules, "discord", SimpleNamespace(FFmpegPCMAudio=FakeSource, PCMVolumeTransformer=FakeTransformer))


@pytest.mark.asyncio
async def test_task_queue_serializes():
    queue = TaskQueue()
    await queue.queuing(True)
    waiting = asyncio.create_task(queue.queuing())
    await asyncio.sleep(0)
    assert not waiting.done() and queue.hasPlayTask
    queue.resolve()
    await waiting
    queue.resolve()
    assert queue.remaining == 0


@pytest.mark.asyncio
async def test_task_queue_cancellation_removes_waiter_and_unblocks_next():
    queue = TaskQueue()
    await queue.queuing(True)
    cancelled = asyncio.create_task(queue.queuing())
    following = asyncio.create_task(queue.queuing())
    await asyncio.sleep(0)

    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    assert queue.remaining == 2

    queue.resolve()
    await asyncio.wait_for(following, timeout=1)
    queue.resolve()
    assert queue.remaining == 0


@pytest.mark.asyncio
async def test_voice_after_is_thread_safe_and_generation_protected(monkeypatch):
    install_fake_discord(monkeypatch)
    channel = FakeChannel()
    voice = DiscordVoiceAdapter(channel)
    await voice.join()
    assert channel.connect_options["reconnect"] is True
    finished = []
    voice.on("finish", lambda: finished.append(True))
    await voice.play("one")
    old_after = voice.client.after
    await voice.play("two")
    old_after(None)
    await asyncio.sleep(0)
    assert finished == []
    voice.client.after(None)
    await asyncio.sleep(0)
    assert finished == [True]


@pytest.mark.asyncio
async def test_distube_play_queue_controls_events_and_filters(monkeypatch):
    install_fake_discord(monkeypatch)
    plugin = Plugin()
    from distube.enums import PluginType
    plugin.type = PluginType.EXTRACTOR
    channel = FakeChannel()
    distube = DisTube(object(), {"plugins": [plugin]})
    events = []
    distube.on(Events.ADD_SONG, lambda queue, song: events.append(("add", song.id)))
    distube.on(Events.PLAY_SONG, lambda queue, song: events.append(("play", song.id)))

    queue = await distube.play(channel, "https://example.test/one")
    await distube.play(channel, await plugin.resolve("https://example.test/two"))
    assert [song.id for song in queue.songs] == ["one", "two"]
    assert events == [("add", "one"), ("play", "one"), ("add", "two")]

    queue.setRepeatMode(RepeatMode.QUEUE)
    assert queue.repeatMode == RepeatMode.QUEUE
    await queue.pause()
    assert queue.paused
    await queue.resume()
    queue.filters.add("bassboost")
    await asyncio.sleep(0)
    assert queue.filters.ffmpegArgs["af"]
    await queue.skip({"requeue": True})
    await asyncio.sleep(0)
    assert [song.id for song in queue.songs] == ["two", "one"]
    await queue.seek(10)
    assert queue.voice.client.source.source.kwargs["before_options"].startswith("-ss 10")
    voice_client = queue.voice.client
    await queue.stop()
    assert distube.getQueue(channel) is None
    assert voice_client.disconnect_calls == [True]
    assert channel.guild.voice_client is None


@pytest.mark.asyncio
async def test_play_skip_does_not_deadlock_and_replaces_stream(monkeypatch):
    install_fake_discord(monkeypatch)
    plugin = Plugin()
    from distube.enums import PluginType
    plugin.type = PluginType.EXTRACTOR
    channel = FakeChannel()
    distube = DisTube(object(), {"plugins": [plugin]})

    queue = await distube.play(channel, "https://example.test/one")
    await asyncio.wait_for(
        distube.play(channel, "https://example.test/two", {"skip": True}),
        timeout=1,
    )
    assert queue.songs[0].id == "two"
    assert queue.voice.client.source.source.url.endswith("/two")


@pytest.mark.asyncio
async def test_skip_previous_and_stale_callbacks_restart_reliably(monkeypatch):
    install_fake_discord(monkeypatch)
    plugin = Plugin()
    from distube.enums import PluginType
    plugin.type = PluginType.EXTRACTOR
    channel = FakeChannel()
    distube = DisTube(object(), {"plugins": [plugin]})
    queue = await distube.play(channel, "https://example.test/one")
    await distube.play(channel, "https://example.test/two")

    old_after = queue.voice.client.after
    await queue.skip()
    assert queue.songs[0].id == "two"
    old_after(None)
    await asyncio.sleep(0)
    assert queue.songs[0].id == "two"
    await queue.previous()
    assert queue.songs[0].id == "one"
    assert queue.previous_songs[-1].id == "two"


@pytest.mark.asyncio
async def test_empty_queue_play_error_cleans_up_and_emits_finish(monkeypatch):
    install_fake_discord(monkeypatch)
    plugin = Plugin()
    from distube.enums import PluginType
    plugin.type = PluginType.EXTRACTOR
    channel = FakeChannel()
    distube = DisTube(object(), {"plugins": [plugin]})
    finished = []
    distube.on(Events.FINISH, lambda queue: finished.append(queue.id))
    song = await plugin.resolve("https://example.test/bad")

    async def no_stream(value):
        return None

    plugin.get_stream_url = no_stream
    queue = await distube.play(channel, song)
    assert queue.stopped
    assert distube.getQueue(channel) is None
    assert queue.voice.client is None
    assert channel.guild.voice_client is None
    assert finished == ["guild"]


@pytest.mark.asyncio
async def test_natural_finish_removes_voice_without_recursive_disconnect(monkeypatch):
    install_fake_discord(monkeypatch)
    plugin = Plugin()
    from distube.enums import PluginType
    plugin.type = PluginType.EXTRACTOR
    channel = FakeChannel()
    distube = DisTube(object(), {"plugins": [plugin]})
    queue = await distube.play(channel, "https://example.test/one")
    voice_client = queue.voice.client

    voice_client.after(None)
    for _ in range(10):
        if queue.stopped:
            break
        await asyncio.sleep(0)

    assert queue.stopped
    assert distube.getQueue(channel) is None
    assert voice_client.disconnect_calls == [True]
    assert channel.guild.voice_client is None


@pytest.mark.asyncio
async def test_async_listener_errors_are_forwarded(monkeypatch):
    install_fake_discord(monkeypatch)
    distube = DisTube(object())
    errors = []

    async def broken(*args):
        raise RuntimeError("listener failed")

    distube.on(Events.DEBUG, broken)
    distube.on(Events.ERROR, lambda error, queue, song: errors.append(str(error)))
    distube.debug("test")
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert errors == ["listener failed"]


def test_bool_and_nan_numeric_validation():
    channel = FakeChannel()
    voice = DiscordVoiceAdapter(channel)
    with pytest.raises(DisTubeError):
        voice.volume = True
    with pytest.raises(DisTubeError):
        voice.volume = float("nan")
