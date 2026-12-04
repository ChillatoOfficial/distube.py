# DisTube.py

Port asincrono in Python di [DisTube](https://github.com/skick1234/DisTube) per creare bot musicali Discord con queue, eventi, filtri FFmpeg e supporto `yt-dlp`.

> Repository: https://github.com/ChillatoOfficial/distube.py

## Funzionalità

- Riproduzione da URL e ricerca testuale tramite `yt-dlp`
- Video, playlist e numerosi siti supportati da yt-dlp
- Queue per server
- Play, pausa, resume, skip, previous, jump, seek e shuffle
- Repeat song/queue e autoplay
- Filtri FFmpeg integrati
- Eventi asincroni
- Metadata e requester del brano
- Supporto tramite adapter per discord.py, Pycord, Nextcord e Disnake
- Patch runtime DAVE per `discord.py 2.7.1` con `davey 0.2.x`

## Requisiti

- Python 3.10 o superiore
- [Git](https://git-scm.com/)
- [FFmpeg](https://ffmpeg.org/) disponibile nel `PATH`
- Un solo fork Discord installato nell'ambiente

Non installare contemporaneamente discord.py, Pycord, Nextcord e Disnake: alcuni condividono il namespace `discord` e possono entrare in conflitto.

## Installazione da GitHub

### discord.py

```bash
pip install "distube-python[discord-py,yt-dlp] @ git+https://github.com/ChillatoOfficial/distube.py.git#subdirectory=DisTube-Python"
```

Forma equivalente in due passaggi:

```bash
pip install "git+https://github.com/ChillatoOfficial/distube.py.git#subdirectory=DisTube-Python"
pip install "discord.py[voice]>=2.7.1,<2.8" "davey>=0.2.0" yt-dlp
```

### Pycord

```bash
pip install "distube-python[py-cord,yt-dlp] @ git+https://github.com/ChillatoOfficial/distube.py.git#subdirectory=DisTube-Python"
```

### Nextcord

```bash
pip install "distube-python[nextcord,yt-dlp] @ git+https://github.com/ChillatoOfficial/distube.py.git#subdirectory=DisTube-Python"
```

### Disnake

```bash
pip install "distube-python[disnake,yt-dlp] @ git+https://github.com/ChillatoOfficial/distube.py.git#subdirectory=DisTube-Python"
```

> Poiché il package Python si trova nella sottocartella `DisTube-Python`, il frammento `#subdirectory=DisTube-Python` è necessario.

## Esempio rapido

```python
import os

import discord
from discord.ext import commands

from distube import DisTube, Events, YtDlpPlugin

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True

bot = commands.Bot(command_prefix="!", intents=intents)
player = DisTube(bot, plugins=[YtDlpPlugin()])


@bot.command()
async def play(ctx, *, query: str):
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
    await player.pause(ctx.guild)


@bot.command()
async def resume(ctx):
    await player.resume(ctx.guild)


@bot.command()
async def skip(ctx):
    await player.skip(ctx.guild)


@bot.command()
async def stop(ctx):
    await player.stop(ctx.guild)


async def announce_song(queue, song):
    if queue.text_channel is not None:
        await queue.text_channel.send(
            f"▶️ **{song.name}** — `{song.formatted_duration}`\n{song.url}"
        )


async def announce_error(error, queue=None, song=None):
    channel = getattr(queue, "text_channel", None)
    if channel is not None:
        await channel.send(f"❌ `{error}`")
    else:
        print(error)


player.on(Events.PLAY_SONG, announce_song)
player.on(Events.ERROR, announce_error)

bot.run(os.environ["DISCORD_TOKEN"])
```

Nel Discord Developer Portal abilita il **Message Content Intent** e assegna al bot i permessi **Connetti** e **Parla**.

## Oggetto `Song`

Il parametro `song` degli eventi come `Events.PLAY_SONG` espone:

```python
song.id
song.name
song.url
song.source
song.duration
song.formatted_duration
song.thumbnail
song.views
song.likes
song.uploader
song.is_live
song.age_restricted
song.member
song.user
song.metadata
song.playlist
song.plugin
song.stream
```

Sono disponibili anche gli alias:

```python
song.isLive
song.formattedDuration
song.ageRestricted
```

## Queue

```python
queue = player.get_queue(ctx.guild)

await queue.pause()
await queue.resume()
await queue.skip()
await queue.previous()
await queue.seek(60)
await queue.shuffle()
await queue.stop()

queue.set_volume(75)
queue.set_repeat_mode()
queue.toggle_autoplay()
```

La canzone corrente è `queue.songs[0]`.

## Filtri

```python
queue.filters.add("bassboost")
queue.filters.set(["nightcore"])
queue.filters.remove("nightcore")
queue.filters.clear()
```

Filtri inclusi:

```text
3d, bassboost, echo, flanger, gate, haas, karaoke, nightcore,
reverse, vaporwave, mcompand, phaser, tremolo, surround, earwax
```

## Eventi

```python
player.on(Events.ADD_SONG, callback)
player.on(Events.ADD_LIST, callback)
player.on(Events.PLAY_SONG, callback)
player.on(Events.FINISH_SONG, callback)
player.on(Events.FINISH, callback)
player.on(Events.ERROR, callback)
player.on(Events.NO_RELATED, callback)
player.on(Events.DISCONNECT, callback)
player.on(Events.DELETE_QUEUE, callback)
player.on(Events.DEBUG, callback)
player.on(Events.FFMPEG_DEBUG, callback)
```

Sono disponibili anche `once()` e `off()`.

## Plugin yt-dlp

```python
plugin = YtDlpPlugin(
    {
        "cookiefile": "cookies.txt",
    }
)

player = DisTube(bot, plugins=[plugin])
```

Il supporto ai siti dipende da yt-dlp e può cambiare nel tempo. Alcuni servizi richiedono cookie o autenticazione.

## DAVE su Discord

`discord.py 2.7.1` non gestisce nativamente tutte le nuove API di `davey 0.2.x`. La libreria applica automaticamente una patch runtime basata sulla correzione upstream:

https://github.com/Rapptz/discord.py/pull/10548

La patch è idempotente, non modifica `site-packages` e viene applicata soltanto alla combinazione interessata.

## Esempio completo

Vedi [`examples/basic_bot.py`](examples/basic_bot.py).

## Sicurezza

Non inserire mai il token Discord nel sorgente. Usa una variabile d'ambiente:

```cmd
set DISCORD_TOKEN=IL_TOKEN_DEL_BOT
python examples\basic_bot.py
```

Se un token viene pubblicato, rigeneralo immediatamente nel Discord Developer Portal.

## Licenza

MIT. Questo progetto mantiene l'attribuzione al progetto DisTube originale. Consulta [LICENSE](LICENSE).
