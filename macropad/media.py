"""Controle de mídia direcionado a um player específico (API de mídia do Windows / SMTC).

Sem player escolhido (ou se ele não estiver aberto), cai na tecla de mídia normal,
que vai para o player que o Windows considera "atual".
"""
import asyncio
import threading

try:
    from winrt.windows.media.control import \
        GlobalSystemMediaTransportControlsSessionManager as _Manager
except Exception:  # pacote ausente: só tecla de mídia
    _Manager = None

_loop = None
_lock = threading.Lock()

# nomes amigáveis para ids conhecidos
KNOWN = {
    "com.github.th-ch.youtube-music": "YouTube Music",
    "spotify.exe": "Spotify",
    "Spotify.exe": "Spotify",
}


def _get_loop():
    global _loop
    with _lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, name="midia", daemon=True).start()
        return _loop


def _run(coro, timeout=3):
    return asyncio.run_coroutine_threadsafe(coro, _get_loop()).result(timeout)


async def _sessions():
    m = await _Manager.request_async()
    return m, list(m.get_sessions())


def _match(session_id, wanted):
    return wanted.lower() in session_id.lower()


async def _command(app, key):
    _, ss = await _sessions()
    for s in ss:
        if _match(s.source_app_user_model_id, app):
            op = {"play_pause": s.try_toggle_play_pause_async, "next": s.try_skip_next_async,
                  "prev": s.try_skip_previous_async, "stop": s.try_stop_async}[key]
            return bool(await op())
    return None  # player não está aberto


def command(app, key):
    """Manda o comando para o player `app`. Retorna None se não deu (aí usa a tecla)."""
    if not _Manager or not app:
        return None
    try:
        return _run(_command(app, key))
    except Exception:
        return None


async def _list():
    m, ss = await _sessions()
    cur = m.get_current_session()
    cur_id = cur.source_app_user_model_id if cur else ""
    out = []
    for s in ss:
        sid = s.source_app_user_model_id
        title = ""
        try:
            p = await s.try_get_media_properties_async()
            title = " - ".join(x for x in (p.title, p.artist) if x)
        except Exception:
            pass
        playing = s.get_playback_info().playback_status == 4
        name = KNOWN.get(sid) or (sid.split("!")[0].split(".")[-1] if not sid.isalnum() else "")
        out.append({"id": sid, "name": name or "Navegador/app", "title": title,
                    "playing": playing, "current": sid == cur_id})
    return out


def players():
    """Players abertos agora: [{id, name, title, playing, current}]."""
    if not _Manager:
        return []
    try:
        return _run(_list())
    except Exception:
        return []
