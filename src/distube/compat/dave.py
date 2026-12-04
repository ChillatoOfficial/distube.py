from __future__ import annotations

import importlib
import logging
import struct
from importlib import metadata
from typing import Any

_LOG = logging.getLogger(__name__)
_PATCH_MARKER = "__distube_dave_compat_patch__"
_PATCH_APPLIED = False
_PATCHING = False


def _version_at_least(version: str, minimum: tuple[int, ...]) -> bool:
    parts: list[int] = []
    for component in version.split("."):
        digits = "".join(character for character in component if character.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple((parts + [0] * len(minimum))[: len(minimum)]) >= minimum


def apply_dave_compat_patch() -> bool:
    """Apply discord.py PR #10548 at runtime for discord.py 2.7.1 and davey >= 0.2."""
    global _PATCH_APPLIED, _PATCHING
    if _PATCH_APPLIED:
        return True
    if _PATCHING:
        return False
    try:
        discord_version = metadata.version("discord.py")
        davey_version = metadata.version("davey")
    except metadata.PackageNotFoundError:
        _LOG.debug("DAVE compatibility patch skipped: discord.py or davey is not installed")
        return False

    if discord_version != "2.7.1" or not _version_at_least(davey_version, (0, 2, 0)):
        _LOG.debug(
            "DAVE compatibility patch not needed for discord.py %s and davey %s",
            discord_version,
            davey_version,
        )
        return False

    try:
        # Import davey before discord voice modules. discord.voice_state decides
        # whether DAVE is available once, at module import time.
        davey = importlib.import_module("davey")
        gateway = importlib.import_module("discord.gateway")
        voice_state = importlib.import_module("discord.voice_state")
        voice_client = importlib.import_module("discord.voice_client")
        voice_state.davey = davey
        voice_state.has_dave = True
        voice_client.has_dave = True
    except (ImportError, AttributeError):
        _LOG.exception("DAVE compatibility patch could not import discord.py internals")
        return False

    websocket = gateway.DiscordVoiceWebSocket
    connection_state = voice_state.VoiceConnectionState
    client = voice_client.VoiceClient
    if all(getattr(cls, _PATCH_MARKER, False) for cls in (websocket, connection_state, client)):
        _LOG.debug("DAVE compatibility patch already applied")
        return True

    _PATCHING = True
    original_init = connection_state.__init__
    original_connect_websocket = connection_state._connect_websocket
    original_send_audio_packet = client.send_audio_packet

    def state_init(self: Any, *args: Any, **kwargs: Any) -> None:
        original_init(self, *args, **kwargs)
        self.connected_user_ids = set()

    async def reinit_dave_session(self: Any) -> None:
        self.dave_pending_transitions.clear()
        if self.dave_protocol_version > 0:
            if not voice_state.has_dave:
                raise RuntimeError("davey library needed in order to use E2EE voice")
            session = self.dave_session
            if session is not None:
                session.reinit(self.dave_protocol_version, self.user.id, self.voice_client.channel.id)
            else:
                session = davey.DaveSession(self.dave_protocol_version, self.user.id, self.voice_client.channel.id)
                self.dave_session = session
            if self.dave_downgraded:
                session.set_passthrough_mode(True)
            await self.voice_client.ws.send_binary(
                websocket.MLS_KEY_PACKAGE, session.get_serialized_key_package()
            )
        elif self.dave_session:
            self.dave_session.reset()
            self.dave_session.set_passthrough_mode(True)

    async def execute_transition(self: Any, transition_id: int) -> None:
        voice_state._log.debug("Executing transition id %d", transition_id)
        if transition_id not in self.dave_pending_transitions:
            voice_state._log.warning(
                "Received execute transition, but we don't have a pending transition for id %d",
                transition_id,
            )
            return
        if self.dave_session and transition_id != 0:
            try:
                if not self.dave_session.execute_transition(transition_id):
                    self.dave_pending_transitions.pop(transition_id, None)
                    voice_state._log.warning(
                        "Failed to execute DAVE transition id %d: davey did not execute it",
                        transition_id,
                    )
                    return
            except Exception:
                self.dave_pending_transitions.pop(transition_id, None)
                voice_state._log.exception("Failed to execute DAVE transition id %d", transition_id)
                return
        old_version = self.dave_protocol_version
        self.dave_protocol_version = self.dave_pending_transitions.pop(transition_id)
        if old_version != self.dave_protocol_version and self.dave_protocol_version == 0:
            self.dave_downgraded = True
            voice_state._log.debug("DAVE Session downgraded")
        elif transition_id > 0 and self.dave_downgraded:
            self.dave_downgraded = False
            if self.dave_session:
                self.dave_session.set_passthrough_mode(False, 10)
            voice_state._log.debug("DAVE Session upgraded")
        voice_state._log.debug("Transition id %d executed", transition_id)

    async def connect_websocket(self: Any, resume: bool) -> Any:
        if not resume:
            self.connected_user_ids.clear()
        return await original_connect_websocket(self, resume)

    def can_encrypt(self: Any) -> bool:
        return (
            self.dave_protocol_version != 0
            and not self.dave_downgraded
            and self.dave_session is not None
            and self.dave_session.ready
        )

    async def received_message(self: Any, msg: dict[str, Any]) -> None:
        gateway._log.debug("Voice websocket frame received: %s", msg)
        op = msg["op"]
        data = msg["d"]
        self.seq_ack = msg.get("seq", self.seq_ack)
        state = self._connection
        if op == self.READY:
            await self.initial_connection(data)
        elif op == self.HEARTBEAT_ACK:
            if self._keep_alive:
                self._keep_alive.ack()
        elif op == self.RESUMED:
            gateway._log.debug("Voice RESUME succeeded.")
        elif op == self.SESSION_DESCRIPTION:
            state.mode = data["mode"]
            await self.load_secret_key(data)
            state.dave_protocol_version = data["dave_protocol_version"]
            state.dave_downgraded = data["dave_protocol_version"] == 0
            if data["dave_protocol_version"] > 0:
                await state.reinit_dave_session()
        elif op == self.HELLO:
            interval = data["heartbeat_interval"] / 1000.0
            self._keep_alive = gateway.VoiceKeepAliveHandler(ws=self, interval=min(interval, 5.0))
            self._keep_alive.start()
        elif op == self.CLIENTS_CONNECT:
            state.connected_user_ids.update(int(user_id) for user_id in data["user_ids"])
        elif op == self.CLIENT_DISCONNECT:
            state.connected_user_ids.discard(int(data["user_id"]))
        elif state.dave_session:
            if op == self.DAVE_PREPARE_TRANSITION:
                gateway._log.debug(
                    "Preparing for DAVE transition id %d for protocol version %d",
                    data["transition_id"],
                    data["protocol_version"],
                )
                state.dave_pending_transitions[data["transition_id"]] = data["protocol_version"]
                try:
                    state.dave_session.prepare_transition(data["transition_id"], data["protocol_version"])
                except Exception:
                    gateway._log.exception(
                        "Failed to prepare DAVE transition id %d", data["transition_id"]
                    )
                if data["protocol_version"] == 0:
                    state.dave_session.set_passthrough_mode(True)
                if data["transition_id"] == 0:
                    await state._execute_transition(data["transition_id"])
                else:
                    await self.send_transition_ready(data["transition_id"])
            elif op == self.DAVE_EXECUTE_TRANSITION:
                gateway._log.debug("Executing DAVE transition id %d", data["transition_id"])
                await state._execute_transition(data["transition_id"])
            elif op == self.DAVE_PREPARE_EPOCH:
                gateway._log.debug("Preparing for DAVE epoch %d", data["epoch"])
                if data["epoch"] == 1:
                    state.dave_protocol_version = data["protocol_version"]
                    await state.reinit_dave_session()
        await self._hook(self, msg)

    async def received_binary_message(self: Any, msg: bytes) -> None:
        self.seq_ack = struct.unpack_from(">H", msg, 0)[0]
        op = msg[2]
        gateway._log.debug(
            "Voice websocket binary frame received: %d bytes; seq=%s op=%s",
            len(msg),
            self.seq_ack,
            op,
        )
        state = self._connection
        if state.dave_session is None:
            return
        if op == self.MLS_EXTERNAL_SENDER:
            state.dave_session.set_external_sender(msg[3:])
            gateway._log.debug("Set MLS external sender")
        elif op == self.MLS_PROPOSALS:
            optype = msg[3]
            result = state.dave_session.process_proposals(
                davey.ProposalsOperationType.append
                if optype == 0
                else davey.ProposalsOperationType.revoke,
                msg[4:],
                [*state.connected_user_ids, state.user.id],
            )
            if isinstance(result, davey.CommitWelcome):
                await self.send_binary(
                    websocket.MLS_COMMIT_WELCOME,
                    result.commit + result.welcome if result.welcome else result.commit,
                )
            gateway._log.debug("MLS proposals processed")
        elif op == self.MLS_ANNOUNCE_COMMIT_TRANSITION:
            transition_id = struct.unpack_from(">H", msg, 3)[0]
            try:
                if not state.dave_session.process_commit(msg[5:]):
                    gateway._log.debug("MLS commit ignored for transition id %d", transition_id)
                    return
                state.dave_session.prepare_transition(
                    transition_id, state.dave_session.protocol_version
                )
                if transition_id != 0:
                    state.dave_pending_transitions[transition_id] = state.dave_protocol_version
                    await self.send_transition_ready(transition_id)
                gateway._log.debug("MLS commit processed for transition id %d", transition_id)
            except Exception:
                await state._recover_from_invalid_commit(transition_id)
        elif op == self.MLS_WELCOME:
            transition_id = struct.unpack_from(">H", msg, 3)[0]
            try:
                state.dave_session.process_welcome(
                    msg[5:], [*state.connected_user_ids, state.user.id]
                )
                state.dave_session.prepare_transition(
                    transition_id, state.dave_session.protocol_version
                )
                if transition_id != 0:
                    state.dave_pending_transitions[transition_id] = state.dave_protocol_version
                    await self.send_transition_ready(transition_id)
                gateway._log.debug("MLS welcome processed for transition id %d", transition_id)
            except Exception:
                await state._recover_from_invalid_commit(transition_id)

    def get_voice_packet(self: Any, data: bytes) -> bytes | None:
        packet = data
        if self._connection.dave_session and self._connection.can_encrypt:
            if not self._connection.dave_session.can_encrypt:
                return None
            packet = self._connection.dave_session.encrypt_opus(data)
        header = bytearray(12)
        header[0] = 0x80
        header[1] = 0x78
        struct.pack_into(">H", header, 2, self.sequence)
        struct.pack_into(">I", header, 4, self.timestamp)
        struct.pack_into(">I", header, 8, self.ssrc)
        encrypt_packet = getattr(self, "_encrypt_" + self.mode)
        return encrypt_packet(header, packet)

    def send_audio_packet(self: Any, data: bytes, *, encode: bool = True) -> None:
        if (
            self._connection.dave_session
            and self._connection.can_encrypt
            and not self._connection.dave_session.can_encrypt
        ):
            self.checked_add("sequence", 1, 65535)
            self.checked_add("timestamp", voice_client.opus.Encoder.SAMPLES_PER_FRAME, 4294967295)
            return
        original_send_audio_packet(self, data, encode=encode)

    websocket.received_message = received_message
    websocket.received_binary_message = received_binary_message
    connection_state.__init__ = state_init
    connection_state.reinit_dave_session = reinit_dave_session
    connection_state._execute_transition = execute_transition
    connection_state._connect_websocket = connect_websocket
    connection_state.can_encrypt = property(can_encrypt)
    client._get_voice_packet = get_voice_packet
    client.send_audio_packet = send_audio_packet
    for cls in (websocket, connection_state, client):
        setattr(cls, _PATCH_MARKER, True)
    _PATCH_APPLIED = True
    _PATCHING = False
    _LOG.info(
        "Applied discord.py 2.7.1 DAVE compatibility patch for davey %s", davey_version
    )
    return True
