# Esempio bot

`basic_bot.py` è un bot musicale di test per **discord.py** e **Pycord**.

## Installazione locale

Dalla cartella `DisTube-Python`:

```powershell
python -m pip install -e ".[discord-py,yt-dlp]"
# L'extra installa davey>=0.2.0; DisTube corregge discord.py 2.7.1 a runtime.
```

Per Pycord usa invece:

```powershell
python -m pip install -e ".[py-cord,yt-dlp]"
```

Serve anche **FFmpeg** disponibile nel `PATH`.

## Configurazione Discord

Nel Developer Portal abilita:

- Message Content Intent
- Server Members Intent, se richiesto dalla configurazione del bot

Invita il bot con i permessi per vedere il canale, inviare messaggi, connettersi e parlare.

## Avvio su PowerShell

```powershell
$env:DISCORD_TOKEN="IL_TOKEN_DEL_BOT"
python examples/basic_bot.py
```

Non inserire il token direttamente nel sorgente e non pubblicarlo.

## Comandi

```text
!play <URL o ricerca>
!pause
!resume
!skip
!previous
!queue
!volume <percentuale>
!seek <secondi>
!filter <nome|off>
!repeat
!autoplay
!stop
!leave
!tone
!voiceinfo
```

Filtri di esempio: `bassboost`, `nightcore`, `vaporwave`, `echo`, `karaoke`.

Nextcord e Disnake usano import differenti: il core della libreria li supporta tramite duck typing, ma questo specifico esempio è pronto direttamente per il namespace `discord` condiviso da discord.py e Pycord.
