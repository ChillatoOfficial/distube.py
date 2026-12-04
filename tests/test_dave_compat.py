from __future__ import annotations

import logging
import sys
from types import ModuleType, SimpleNamespace

from distube.compat import dave


def _install_fake_modules(monkeypatch):
    gateway = ModuleType("discord.gateway")
    voice_state = ModuleType("discord.voice_state")
    voice_client = ModuleType("discord.voice_client")
    davey = ModuleType("davey")

    class DiscordVoiceWebSocket:
        pass

    class VoiceConnectionState:
        def __init__(self, *args, **kwargs):
            self.connected_user_ids = {999}

        async def _connect_websocket(self, resume):
            return resume

    class VoiceClient:
        def _get_voice_packet(self, data):
            return b"packet:" + data

        def send_audio_packet(self, data, *, encode=True):
            self.sent = (data, encode)

    gateway.DiscordVoiceWebSocket = DiscordVoiceWebSocket
    gateway.VoiceKeepAliveHandler = object
    gateway._log = logging.getLogger("fake.gateway")
    voice_state.VoiceConnectionState = VoiceConnectionState
    voice_state.has_dave = True
    voice_state._log = logging.getLogger("fake.voice_state")
    voice_client.VoiceClient = VoiceClient
    voice_client.opus = SimpleNamespace(Encoder=SimpleNamespace(SAMPLES_PER_FRAME=960))
    davey.DaveSession = object
    davey.ProposalsOperationType = SimpleNamespace(append=0, revoke=1)
    davey.CommitWelcome = type("CommitWelcome", (), {})

    modules = {
        "discord.gateway": gateway,
        "discord.voice_state": voice_state,
        "discord.voice_client": voice_client,
        "davey": davey,
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(dave.importlib, "import_module", lambda name: modules[name])
    return DiscordVoiceWebSocket, VoiceConnectionState, VoiceClient


def test_version_gating_does_not_import_discord(monkeypatch):
    versions = {"discord.py": "2.7.2", "davey": "0.2.0"}
    monkeypatch.setattr(dave.metadata, "version", versions.__getitem__)
    monkeypatch.setattr(
        dave.importlib,
        "import_module",
        lambda name: (_ for _ in ()).throw(AssertionError(f"unexpected import: {name}")),
    )

    assert dave.apply_dave_compat_patch() is False


def test_patch_is_marked_and_idempotent(monkeypatch):
    websocket, state, client = _install_fake_modules(monkeypatch)
    versions = {"discord.py": "2.7.1", "davey": "0.2.0"}
    monkeypatch.setattr(dave.metadata, "version", versions.__getitem__)

    assert dave.apply_dave_compat_patch() is True
    first_methods = (websocket.received_message, state.__init__, client._get_voice_packet)
    assert all(getattr(cls, dave._PATCH_MARKER) for cls in (websocket, state, client))
    instance = state()
    assert instance.connected_user_ids == set()

    assert dave.apply_dave_compat_patch() is True
    assert first_methods == (websocket.received_message, state.__init__, client._get_voice_packet)
