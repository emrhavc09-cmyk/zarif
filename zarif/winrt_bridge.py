"""Windows Runtime (WinRT) köprüsü: medya oturumu ve Wi‑Fi / Bluetooth radyoları.

WinRT çağrıları asenkrondur; ayrı bir iş parçacığında tek bir asyncio döngüsü
çalışır, sonuçlar Qt sinyalleriyle ana iş parçacığına iletilir. pywinrt
paketleri kurulu değilse her şey sessizce devre dışı kalır.
"""
from __future__ import annotations

import asyncio
import threading

from PySide6.QtCore import QObject, QTimer, Signal

try:
    from winrt.windows.devices.radios import Radio, RadioKind, RadioState
    from winrt.windows.media.control import \
        GlobalSystemMediaTransportControlsSessionManager as _Manager
    from winrt.windows.media.control import \
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as _Status
    from winrt.windows.media import MediaPlaybackAutoRepeatMode as _Repeat
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
    AVAILABLE = True
except Exception:  # pragma: no cover - paketler yoksa
    AVAILABLE = False

_loop: asyncio.AbstractEventLoop | None = None


def _ensure_loop() -> asyncio.AbstractEventLoop:
    global _loop
    if _loop is None:
        _loop = asyncio.new_event_loop()
        threading.Thread(target=_loop.run_forever, daemon=True, name="zarif-winrt").start()
    return _loop


def submit(coro):
    return asyncio.run_coroutine_threadsafe(coro, _ensure_loop())


class WinRT(QObject):
    """Medya ve radyo durumunu yayınlar; komutları arka planda yürütür."""

    mediaChanged = Signal(object)    # dict | None
    radiosChanged = Signal(object)   # {"wifi": bool|None, "bluetooth": bool|None}
    _deliver = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.available = AVAILABLE
        self.media: dict | None = None
        self.radios: dict = {"wifi": None, "bluetooth": None}
        self._manager = None
        self._art_key = None
        self._art = b""
        self._deliver.connect(lambda fn, val: fn(val))
        self._media_timer = QTimer(self)
        self._media_timer.timeout.connect(self.poll_media)
        self._radio_timer = QTimer(self)
        self._radio_timer.timeout.connect(self.poll_radios)
        if AVAILABLE:
            self._media_timer.start(1500)
            self._radio_timer.start(5000)
            QTimer.singleShot(300, self.poll_media)
            QTimer.singleShot(300, self.poll_radios)

    def set_fast(self, fast: bool):
        """Panel açıkken medya durumunu daha sık yokla."""
        if AVAILABLE:
            self._media_timer.setInterval(700 if fast else 1500)

    # ---------------------------------------------------------------- yardımcı
    def _run(self, coro, callback=None):
        fut = submit(coro)

        def done(f):
            try:
                val = f.result()
            except Exception:
                val = None
            if callback is not None:
                try:
                    self._deliver.emit(callback, val)
                except RuntimeError:
                    pass  # uygulama kapanırken nesne silinmiş olabilir
        fut.add_done_callback(done)

    # ---------------------------------------------------------------- medya
    async def _session(self):
        if self._manager is None:
            self._manager = await _Manager.request_async()
        return self._manager.get_current_session()

    async def _read_media(self):
        s = await self._session()
        if s is None:
            return None
        props = await s.try_get_media_properties_async()
        info = s.get_playback_info()
        ctrl = info.controls
        key = (s.source_app_user_model_id, props.title, props.artist, props.album_title)
        art = None
        if key != self._art_key:
            art = b""
            ref = props.thumbnail
            if ref is not None:
                try:
                    stream = await ref.open_read_async()
                    size = int(stream.size)
                    if 0 < size < 8_000_000:
                        buf = Buffer(size)
                        res = await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
                        art = bytes(memoryview(res))
                except Exception:
                    art = b""
        return {
            "key": key,
            "app": s.source_app_user_model_id or "",
            "title": props.title or "",
            "artist": props.artist or props.album_artist or "",
            "playing": info.playback_status == _Status.PLAYING,
            "shuffle": bool(info.is_shuffle_active) if info.is_shuffle_active is not None else None,
            "repeat": int(info.auto_repeat_mode) if info.auto_repeat_mode is not None else None,
            "can_prev": bool(ctrl.is_previous_enabled), "can_next": bool(ctrl.is_next_enabled),
            "can_play": bool(ctrl.is_play_pause_toggle_enabled or ctrl.is_play_enabled or ctrl.is_pause_enabled),
            "can_shuffle": bool(ctrl.is_shuffle_enabled), "can_repeat": bool(ctrl.is_repeat_enabled),
            "art": art,
        }

    def poll_media(self):
        self._run(self._read_media(), self._got_media)

    def _got_media(self, m):
        if m is not None:
            if m["art"] is None:
                m["art"] = self._art
            else:
                self._art, self._art_key = m["art"], m["key"]
        else:
            self._art_key = None
        if m != self.media:
            self.media = m
            self.mediaChanged.emit(m)

    async def _media_cmd(self, name: str):
        s = await self._session()
        if s is None:
            return
        if name == "toggle":
            await s.try_toggle_play_pause_async()
        elif name == "next":
            await s.try_skip_next_async()
        elif name == "prev":
            await s.try_skip_previous_async()
        elif name == "shuffle":
            info = s.get_playback_info()
            await s.try_change_shuffle_active_async(not bool(info.is_shuffle_active))
        elif name == "repeat":
            info = s.get_playback_info()
            cur = info.auto_repeat_mode
            nxt = {_Repeat.NONE: _Repeat.LIST, _Repeat.LIST: _Repeat.TRACK}.get(cur, _Repeat.NONE)
            await s.try_change_auto_repeat_mode_async(nxt)

    def media_command(self, name: str):
        if AVAILABLE:
            self._run(self._media_cmd(name), lambda _v: QTimer.singleShot(250, self.poll_media))

    # ---------------------------------------------------------------- radyolar
    async def _read_radios(self):
        out = {"wifi": None, "bluetooth": None}
        await Radio.request_access_async()
        for r in await Radio.get_radios_async():
            key = "wifi" if r.kind == RadioKind.WI_FI else "bluetooth" if r.kind == RadioKind.BLUETOOTH else None
            if key and out[key] is not True:
                out[key] = r.state == RadioState.ON
        return out

    def poll_radios(self):
        self._run(self._read_radios(), self._got_radios)

    def _got_radios(self, r):
        if r and r != self.radios:
            self.radios = r
            self.radiosChanged.emit(r)

    async def _set_radio(self, kind: str, on: bool):
        want = RadioKind.WI_FI if kind == "wifi" else RadioKind.BLUETOOTH
        for r in await Radio.get_radios_async():
            if r.kind == want:
                await r.set_state_async(RadioState.ON if on else RadioState.OFF)
        return await self._read_radios()

    def set_radio(self, kind: str, on: bool):
        if AVAILABLE:
            self._run(self._set_radio(kind, on), self._got_radios)
