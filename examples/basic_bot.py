"""Bot di test per discord.py e Pycord.

Comandi: !play, !pause, !resume, !skip, !previous, !queue,
!volume, !seek, !filter, !repeat, !autoplay, !stop e !leave.
"""

import os

import discord
from discord.ext import commands

from distube import DisTube, Events, YtDlpPlugin, apply_dave_compat_patch

# Idempotent; explicit here for visibility before any direct voice connection.
apply_dave_compat_patch()

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
bot = commands.Bot(command_prefix="!", intents=intents)
player = DisTube(bot, plugins=[YtDlpPlugin()])


def require_queue(ctx):
    queue = player.get_queue(ctx.guild)
    if queue is None:
        raise commands.CommandError("Non c'è una coda attiva.")
    return queue


@bot.event
async def on_ready():
    print(f"Connesso come {bot.user} ({bot.user.id})")


@bot.command()
async def play(ctx, *, query: str):
    """Riproduce un URL o cerca il testo indicato."""
    voice = getattr(ctx.author, "voice", None)
    if voice is None or voice.channel is None:
        await ctx.send("Entra prima in un canale vocale.")
        return
    await player.play(
        voice.channel,
        query,
        text_channel=ctx.channel,
        member=ctx.author,
    )


@bot.command()
async def pause(ctx):
    await require_queue(ctx).pause()
    await ctx.send("⏸️ Pausa.")


@bot.command()
async def resume(ctx):
    await require_queue(ctx).resume()
    await ctx.send("▶️ Ripresa.")


@bot.command()
async def skip(ctx):
    song = await require_queue(ctx).skip()
    await ctx.send(f"⏭️ Passo a: {song.name}")


@bot.command()
async def previous(ctx):
    song = await require_queue(ctx).previous()
    await ctx.send(f"⏮️ Torno a: {song.name}")


@bot.command(name="queue")
async def show_queue(ctx):
    queue = require_queue(ctx)
    lines = [f"{index + 1}. {song.name}" for index, song in enumerate(queue.songs[:10])]
    await ctx.send("**Coda:**\n" + "\n".join(lines))


@bot.command()
async def volume(ctx, percent: int):
    require_queue(ctx).set_volume(percent)
    await ctx.send(f"🔊 Volume: {percent}%")


@bot.command()
async def seek(ctx, seconds: float):
    await require_queue(ctx).seek(seconds)
    await ctx.send(f"⏩ Posizione: {seconds:g}s")


@bot.command(name="filter")
async def audio_filter(ctx, name: str = "off"):
    queue = require_queue(ctx)
    if name.lower() == "off":
        queue.filters.clear()
        await ctx.send("🎛️ Filtri rimossi.")
    else:
        queue.filters.set([name])
        await ctx.send(f"🎛️ Filtro: {name}")


@bot.command()
async def repeat(ctx):
    mode = require_queue(ctx).set_repeat_mode()
    await ctx.send(f"🔁 Modalità repeat: {mode.name}")


@bot.command()
async def autoplay(ctx):
    enabled = require_queue(ctx).toggle_autoplay()
    await ctx.send(f"♾️ Autoplay: {'attivo' if enabled else 'disattivo'}")


@bot.command()
async def stop(ctx):
    await require_queue(ctx).stop()
    await ctx.send("⏹️ Riproduzione terminata.")


@bot.command()
async def tone(ctx):
    """Riproduce un tono locale di 1 kHz per diagnosticare Discord voice."""
    voice = getattr(ctx.author, "voice", None)
    if voice is None or voice.channel is None:
        await ctx.send("Entra prima in un canale vocale.")
        return
    vc = getattr(ctx.guild, "voice_client", None)
    if vc is None:
        vc = await voice.channel.connect()
    elif getattr(getattr(vc, "channel", None), "id", None) != voice.channel.id:
        await vc.move_to(voice.channel)
    if vc.is_playing():
        vc.stop()
    source = discord.FFmpegPCMAudio(
        "sine=frequency=1000:sample_rate=48000:duration=5",
        before_options="-f lavfi",
        options="-ac 2 -ar 48000",
    )
    vc.play(source, after=lambda error: print(f"[tone after] {error!r}"))
    await ctx.send("🔊 Test tono 1 kHz avviato per 5 secondi.")


@bot.command()
async def urltest(ctx, url: str):
    """Riproduce direttamente un URL audio con discord.py, senza DisTube."""
    voice = getattr(ctx.author, "voice", None)
    if voice is None or voice.channel is None:
        await ctx.send("Entra prima in un canale vocale.")
        return
    vc = getattr(ctx.guild, "voice_client", None)
    if vc is None:
        vc = await voice.channel.connect()
    elif getattr(getattr(vc, "channel", None), "id", None) != voice.channel.id:
        await vc.move_to(voice.channel)
    if vc.is_playing():
        vc.stop()
    source = discord.FFmpegPCMAudio(
        url,
        before_options="-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
        options="-vn",
        stderr=open("urltest-ffmpeg.log", "wb", buffering=0),
    )
    vc.play(source, after=lambda error: print(f"[urltest after] {error!r}"))
    await ctx.send("🔗 Test URL diretto avviato.")


@bot.command()
async def voiceinfo(ctx):
    """Mostra lo stato del voice client e delle dipendenze audio."""
    vc = getattr(ctx.guild, "voice_client", None)
    await ctx.send(
        "```\n"
        f"discord.py: {getattr(discord, '__version__', 'unknown')}\n"
        f"opus loaded: {discord.opus.is_loaded()}\n"
        f"voice client: {type(vc).__name__ if vc else None}\n"
        f"connected: {vc.is_connected() if vc else False}\n"
        f"playing: {vc.is_playing() if vc else False}\n"
        f"mode: {getattr(vc, 'mode', None)!r}\n"
        "```"
    )


@bot.command()
async def leave(ctx):
    queue = player.get_queue(ctx.guild)
    if queue is not None:
        await queue.stop()
    voice_client = getattr(ctx.guild, "voice_client", None)
    if voice_client is not None:
        await voice_client.disconnect(force=True)
    await ctx.send("👋 Disconnesso.")


async def announce_song(queue, song):
    if queue.text_channel is not None:
        print(song)
        await queue.text_channel.send(
            f"▶️ **Ora in riproduzione:** {song.name}\n"
            f"Durata: `{song.formatted_duration}`"
        )


async def announce_finish(queue):
    if queue.text_channel is not None:
        await queue.text_channel.send("✅ Coda terminata.")


async def announce_error(error, queue=None, song=None):
    channel = getattr(queue, "text_channel", None)
    if channel is not None:
        await channel.send(f"❌ Errore: `{error}`")
    else:
        print(f"Errore DisTube: {error}")


@bot.event
async def on_command_error(ctx, error):
    original = getattr(error, "original", error)
    await ctx.send(f"❌ {original}")


player.on(Events.PLAY_SONG, announce_song)
player.on(Events.FINISH, announce_finish)
player.on(Events.ERROR, announce_error)
player.on(Events.DEBUG, lambda message: print(f"[DisTube] {message}"))
player.on(Events.FFMPEG_DEBUG, lambda message: print(f"[FFmpeg] {message}"))

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("Imposta la variabile d'ambiente DISCORD_TOKEN.")

bot.run(TOKEN)
