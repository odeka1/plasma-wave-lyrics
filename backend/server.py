#!/usr/bin/env python3
"""PipeWire FFT spectrum + MPRIS2 + synced LRC backend for Plasma Wave Lyrics widget."""

from __future__ import annotations

import asyncio
import base64
import bisect
import hashlib
import json
import math
import os
import re
import select
import signal
import struct
import subprocess
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import gi
import numpy as np

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

HOST = "127.0.0.1"
PORT = int(os.environ.get("WAVE_LYRICS_PORT", "41923"))

SAMPLE_RATE = 44100
FFT_SIZE = 2048
CHUNK_SAMPLES = 512
NUM_BARS = 24
FPS = 45

CACHE_DIR = Path.home() / ".cache" / "wave-lyrics-widget" / "lyrics"
WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

BRACKET_TAG_RE = re.compile(
    r"[\(\[\{]\s*(?:official\s*(?:music\s*)?(?:video|audio|mv|lyric(?:s)?(?:\s*video)?|visualizer)"
    r"|m/?v|hd|4k|8k|remastered(?:\s*\d+)?|live(?:\s*version)?|acoustic|karaoke|instrumental"
    r"|audio|lyrics?|vietsub|engsub|color\s*coded|sped\s*up|slowed(?:\s*\+\s*reverb)?)"
    r"[^\)\]\}]*[\)\]\}]",
    re.IGNORECASE,
)
FEAT_RE = re.compile(r"\s*[\(\[]?\s*(?:ft\.?|feat\.?|featuring)\s+[^\)\]]+[\)\]]?", re.IGNORECASE)
LRC_TAG_RE = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,4})?)\]")
LRC_INLINE_TIME_RE = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,4})?>")
LRC_META_RE = re.compile(r"^\[(ar|ti|al|au|length|by|offset|re|ve):(.*)\]$", re.IGNORECASE)


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _norm_key(text: str) -> str:
    s = _strip_accents(text).lower().replace("_", " ")
    return re.sub(r"[^\w]+", " ", s, flags=re.UNICODE).strip()


def _clean_metadata(raw_title: str, raw_artist: str) -> tuple[str, str]:
    title = raw_title.strip()
    artist = re.sub(r"\s*-\s*topic$", "", raw_artist.strip(), flags=re.IGNORECASE)

    title = BRACKET_TAG_RE.sub("", title)
    title = FEAT_RE.sub("", title)
    title = re.sub(r"\s*[|｜/]\s*.*$", "", title).strip(" -–—\t")

    if " - " in title and (not artist or artist.lower() in title.lower()):
        parts = [p.strip() for p in title.split(" - ", 1)]
        if parts[0] and parts[1]:
            if not artist:
                artist, title = parts[0], parts[1]
            elif _norm_key(parts[0]) == _norm_key(artist):
                title = parts[1]
            elif _norm_key(parts[1]) == _norm_key(artist):
                title = parts[0]

    # Normalize multi-artist list like "Đen, MIN" or "A x B" -> primary artist helps strict API lookup
    artist_primary = re.split(r"\s*(?:,|&| x | X | feat\.?| ft\.?)\s*", artist)[0].strip()
    return title.strip(), (artist_primary or artist).strip()


def parse_lrc(lrc_text: str) -> list[tuple[float, str]]:
    """Parse LRC lyrics into sorted (timestamp_sec, line_text) tuples."""
    offset_sec = 0.0
    entries: list[tuple[float, str]] = []
    for raw_line in lrc_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        meta = LRC_META_RE.match(line)
        if meta:
            if meta.group(1).lower() == "offset":
                try:
                    offset_sec = int(meta.group(2).strip()) / 1000.0
                except ValueError:
                    pass
            continue

        matches = list(LRC_TAG_RE.finditer(line))
        if not matches:
            continue
        lyric_body = line[matches[-1].end():]
        lyric_body = LRC_INLINE_TIME_RE.sub("", lyric_body).strip()
        # Treat pure musical note fillers as empty interlude markers
        if lyric_body in {"♪", "♫", "🎵", "...", "—", "-"}:
            lyric_body = ""
        for m in matches:
            mins = int(m.group(1))
            secs = float(m.group(2).replace(":", "."))
            ts = max(0.0, mins * 60.0 + secs - offset_sec)
            entries.append((ts, lyric_body))

    entries.sort(key=lambda item: item[0])
    # Deduplicate identical timestamps while keeping non-empty text if duplicated
    deduped: list[tuple[float, str]] = []
    for ts, txt in entries:
        if deduped and abs(deduped[-1][0] - ts) < 0.02:
            if txt and not deduped[-1][1]:
                deduped[-1] = (ts, txt)
        else:
            deduped.append((ts, txt))
    return deduped


class AudioAnalyzer:
    """Reads PipeWire monitor audio via parec and produces 24 smoothed FFT bars."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ring = np.zeros(FFT_SIZE, dtype=np.float32)
        self._last_sample_ts = 0.0
        self._last_sink = ""
        self._active = False
        self._stop_event = threading.Event()
        self._proc: subprocess.Popen[bytes] | None = None
        self._thread: threading.Thread | None = None

        self._window = np.hanning(FFT_SIZE).astype(np.float32)
        freqs = np.fft.rfftfreq(FFT_SIZE, 1.0 / SAMPLE_RATE)
        edges = np.geomspace(52.0, 13500.0, NUM_BARS + 1)
        self._band_slices: list[tuple[int, int, float]] = []
        for i in range(NUM_BARS):
            lo = int(np.searchsorted(freqs, edges[i], side="left"))
            hi = int(np.searchsorted(freqs, edges[i + 1], side="right"))
            lo = max(1, min(lo, len(freqs) - 2))
            hi = max(lo + 1, min(hi, len(freqs)))
            center_hz = math.sqrt(edges[i] * edges[i + 1])
            # Compensate natural 1/f rolloff so highs remain lively like desktop visualizers
            tilt = (center_hz / 170.0) ** 0.36
            self._band_slices.append((lo, hi, tilt))

        self._bars = np.zeros(NUM_BARS, dtype=np.float32)
        self._agc_peak = 0.12

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._reader_loop, name="parec-reader", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._active = False
        self._stop_event.set()
        self._kill_proc()

    def _kill_proc(self) -> None:
        proc = self._proc
        self._proc = None
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    @staticmethod
    def _default_monitor() -> str:
        try:
            out = subprocess.check_output(
                ["pactl", "get-default-sink"], text=True, timeout=1.5, stderr=subprocess.DEVNULL
            ).strip()
            if out:
                return f"{out}.monitor"
        except Exception:
            pass
        return "@DEFAULT_MONITOR@"

    def _reader_loop(self) -> None:
        chunk_bytes = CHUNK_SAMPLES * 4
        while not self._stop_event.is_set():
            sink_mon = self._default_monitor()
            self._last_sink = sink_mon
            cmd = [
                "parec",
                "--format=float32le",
                f"--rate={SAMPLE_RATE}",
                "--channels=1",
                f"--device={sink_mon}",
                "--latency-msec=20",
            ]
            try:
                proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0
                )
                self._proc = proc
            except Exception:
                time.sleep(1.0)
                continue

            last_sink_check = time.monotonic()
            try:
                assert proc.stdout is not None
                fd = proc.stdout.fileno()
                buf = bytearray()
                while not self._stop_event.is_set():
                    readable, _, _ = select.select([fd], [], [], 1.0)
                    if readable:
                        data = os.read(fd, chunk_bytes)
                        if not data:
                            break
                        buf.extend(data)
                        if len(buf) >= chunk_bytes:
                            usable = (len(buf) // 4) * 4
                            samples = np.frombuffer(buf[:usable], dtype=np.float32)
                            del buf[:usable]
                            if samples.size > 0:
                                if samples.size >= FFT_SIZE:
                                    new_ring = samples[-FFT_SIZE:].copy()
                                else:
                                    new_ring = np.empty(FFT_SIZE, dtype=np.float32)
                                    k = samples.size
                                    with self._lock:
                                        new_ring[:-k] = self._ring[k:]
                                    new_ring[-k:] = samples
                                with self._lock:
                                    self._ring = new_ring
                                    self._last_sample_ts = time.monotonic()

                    now = time.monotonic()
                    if now - last_sink_check > 3.5:
                        last_sink_check = now
                        if self._default_monitor() != self._last_sink:
                            break
            except Exception:
                pass
            finally:
                self._kill_proc()
            if not self._stop_event.is_set():
                time.sleep(0.4)

    def step_bars(self, is_playing: bool) -> list[float]:
        now = time.monotonic()
        with self._lock:
            age = now - self._last_sample_ts
            ring = self._ring.copy() if age < 0.14 else None

        target = np.zeros(NUM_BARS, dtype=np.float32)
        if ring is not None:
            rms = float(np.sqrt(np.mean(ring * ring)))
            if rms > 7e-5:
                spec = np.abs(np.fft.rfft(ring * self._window)) / (FFT_SIZE * 0.25)
                raw = np.empty(NUM_BARS, dtype=np.float32)
                for i, (lo, hi, tilt) in enumerate(self._band_slices):
                    band_val = float(np.sqrt(np.mean(spec[lo:hi] ** 2)))
                    raw[i] = (band_val * tilt) ** 0.58

                frame_peak = float(np.max(raw))
                if frame_peak > 1e-4:
                    # Adapt AGC slowly upward on peaks and gently downward so quiet songs stay lively
                    self._agc_peak = max(0.08, self._agc_peak * 0.994, frame_peak * 0.92 + self._agc_peak * 0.08)
                    norm = np.clip(raw / (self._agc_peak * 1.05), 0.0, 1.0)
                    # Gentle neighbor smoothing preserves smooth spectrum profile without flattening peaks
                    padded = np.pad(norm, 1, mode="edge")
                    target = 0.11 * padded[:-2] + 0.78 * padded[1:-1] + 0.11 * padded[2:]
        elif not is_playing:
            # Reset AGC slowly only after stopping playback
            self._agc_peak = max(0.12, self._agc_peak * 0.998)

        # Asymmetric attack/decay envelope per ~22ms frame
        rise_mask = target > self._bars
        self._bars[rise_mask] = self._bars[rise_mask] * 0.42 + target[rise_mask] * 0.58
        decay_rate = 0.78 if ring is not None else 0.72
        self._bars[~rise_mask] = self._bars[~rise_mask] * decay_rate + target[~rise_mask] * (1.0 - decay_rate)
        self._bars[self._bars < 0.008] = 0.0

        return [round(float(v), 3) for v in self._bars]


class LyricsResolver:
    """Asynchronous synced LRC fetcher with local cache and normalized fuzzy fallback."""

    def __init__(self) -> None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._current_key: str = ""
        self._lines: list[tuple[float, str]] = []
        self._pending_track: tuple[str, str, str, float, str] | None = None
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._worker, name="lyrics-fetcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def request_track(self, title: str, artist: str, album: str, duration_sec: float, url: str) -> None:
        key = f"{title}\n{artist}\n{round(duration_sec)}"
        with self._lock:
            if key == self._current_key:
                return
            self._current_key = key
            self._lines = []
            self._pending_track = (key, title, artist, duration_sec, f"{album}\n{url}")
        self._wake.set()

    def clear(self) -> None:
        with self._lock:
            self._current_key = ""
            self._lines = []
            self._pending_track = None

    def get_lyric(self, pos_sec: float) -> str:
        with self._lock:
            lines = self._lines
        if not lines:
            return ""
        # Slight lookahead makes vocals visually land right on beat
        probe = pos_sec + 0.14
        idx = bisect.bisect_right(lines, (probe, "\uffff"))
        if idx == 0:
            return ""
        ts, text = lines[idx - 1]
        if idx == len(lines) and (probe - ts) > 16.0:
            return ""
        return text

    def _cache_path(self, key: str) -> Path:
        digest = hashlib.sha1(key.encode("utf-8", errors="ignore")).hexdigest()
        return CACHE_DIR / f"{digest}.json"

    def _worker(self) -> None:
        while not self._stop.is_set():
            self._wake.wait()
            self._wake.clear()
            while not self._stop.is_set():
                with self._lock:
                    job = self._pending_track
                    self._pending_track = None
                if job is None:
                    break
                key, title, artist, duration_sec, extra = job
                album, url = extra.split("\n", 1)
                if not title:
                    continue
                lrc_text = self._resolve(key, title, artist, album, duration_sec, url)
                parsed = parse_lrc(lrc_text) if lrc_text else []
                with self._lock:
                    if self._current_key == key:
                        self._lines = parsed

    def _resolve(
        self, key: str, title: str, artist: str, album: str, duration_sec: float, url: str
    ) -> str:
        # 1. Local .lrc sidecar for local audio files
        if url.startswith("file://"):
            try:
                p = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path))
                for cand in (p.with_suffix(".lrc"), Path.home() / ".lyrics" / f"{artist} - {title}.lrc"):
                    if cand.is_file():
                        return cand.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass

        # 2. Disk cache (miss cached for 24h to avoid hammering APIs on instrumentals)
        cache_file = self._cache_path(key)
        if cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached.get("synced"):
                    return cached["synced"]
                if time.time() - float(cached.get("ts", 0)) < 86400:
                    return ""
            except Exception:
                pass

        synced = self._fetch_lrclib(title, artist, album, duration_sec)
        try:
            cache_file.write_text(
                json.dumps({"ts": int(time.time()), "synced": synced}, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass
        return synced

    @staticmethod
    def _http_json(url: str) -> Any:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "WaveLyricsWidget/1.0 (https://github.com/local/wave-lyrics-widget)"
            },
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))

    def _fetch_lrclib(self, raw_title: str, raw_artist: str, album: str, duration_sec: float) -> str:
        clean_title, clean_artist = _clean_metadata(raw_title, raw_artist)
        queries: list[tuple[str, dict[str, Any]]] = []
        if clean_title and clean_artist:
            params: dict[str, Any] = {"track_name": clean_title, "artist_name": clean_artist}
            if duration_sec > 5:
                params["duration"] = int(round(duration_sec))
            queries.append(("get", params))

        if (clean_title != raw_title or clean_artist != raw_artist) and raw_title and raw_artist:
            queries.append(("get", {"track_name": raw_title, "artist_name": raw_artist}))

        for kind, params in queries:
            try:
                url = f"https://lrclib.net/api/{kind}?" + urllib.parse.urlencode(params)
                data = self._http_json(url)
                if isinstance(data, dict) and data.get("syncedLyrics"):
                    return str(data["syncedLyrics"])
            except Exception:
                pass

        # Search fallback handles messy YouTube titles or comma-separated Vietnamese artists
        search_attempts = []
        if clean_title and clean_artist:
            search_attempts.append({"track_name": clean_title, "artist_name": clean_artist})
            search_attempts.append({"q": f"{clean_title} {clean_artist}"})
        elif clean_title:
            search_attempts.append({"q": clean_title})

        norm_target_title = _norm_key(clean_title or raw_title)
        norm_target_artist = _norm_key(clean_artist or raw_artist)

        for params in search_attempts:
            try:
                url = "https://lrclib.net/api/search?" + urllib.parse.urlencode(params)
                items = self._http_json(url)
                if not isinstance(items, list):
                    continue
                best_score = -1.0
                best_synced = ""
                for item in items:
                    synced = item.get("syncedLyrics") or ""
                    if not synced:
                        continue
                    item_title = _norm_key(str(item.get("trackName") or ""))
                    item_artist = _norm_key(str(item.get("artistName") or ""))
                    if not item_title:
                        continue
                    # Reject unrelated hits
                    if norm_target_title not in item_title and item_title not in norm_target_title:
                        t_words = set(norm_target_title.split())
                        i_words = set(item_title.split())
                        if not t_words or len(t_words & i_words) / max(len(t_words), 1) < 0.6:
                            continue

                    score = 1.0
                    if norm_target_title == item_title:
                        score += 3.0
                    if norm_target_artist and (
                        norm_target_artist in item_artist or item_artist in norm_target_artist
                    ):
                        score += 2.5

                    item_dur = float(item.get("duration") or 0)
                    if duration_sec > 5 and item_dur > 5:
                        diff = abs(item_dur - duration_sec)
                        if diff <= 3.0:
                            score += 4.0
                        elif diff <= 8.0:
                            score += 2.0
                        elif diff > 15.0:
                            score -= 3.0

                    if score > best_score:
                        best_score = score
                        best_synced = str(synced)

                if best_synced and best_score >= 2.5:
                    return best_synced
            except Exception:
                pass

        return ""


class MprisTracker:
    """Polls Session D-Bus MPRIS2 players via Gio with smooth position interpolation."""

    def __init__(self) -> None:
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._active_name = ""
        self._identity = ""
        self._status = "Stopped"
        self._title = ""
        self._artist = ""
        self._album = ""
        self._url = ""
        self._art_url = ""
        self._track_id = "/"
        self._duration = 0.0
        self._rate = 1.0
        self._anchor_pos = 0.0
        self._anchor_ts = time.monotonic()
        self._last_reported_pos = -1.0
        self._shuffle = False
        self._loop = "None"
        self._can_seek = False
        self._can_next = True
        self._can_prev = True
        self._last_poll_ts = 0.0
        self._lock = threading.Lock()

    def poll_if_due(self) -> dict[str, Any]:
        now = time.monotonic()
        if now - self._last_poll_ts >= 0.35:
            self._last_poll_ts = now
            self._refresh()
        return self.snapshot(now)

    def snapshot(self, now: float | None = None) -> dict[str, Any]:
        if now is None:
            now = time.monotonic()
        with self._lock:
            pos = self._anchor_pos
            if self._status == "Playing":
                pos += (now - self._anchor_ts) * self._rate
            if self._duration > 0:
                pos = min(pos, self._duration)
            return {
                "player": self._active_name,
                "identity": self._identity,
                "status": self._status,
                "title": self._title,
                "artist": self._artist,
                "album": self._album,
                "url": self._url,
                "artUrl": self._art_url,
                "duration": self._duration,
                "position": max(0.0, pos),
                "shuffle": self._shuffle,
                "loop": self._loop,
                "canSeek": self._can_seek,
                "canNext": self._can_next,
                "canPrev": self._can_prev,
            }

    def _call(self, bus_name: str, path: str, iface: str, method: str, params: GLib.Variant | None = None) -> Any:
        res = self._bus.call_sync(
            bus_name,
            path,
            iface,
            method,
            params,
            None,
            Gio.DBusCallFlags.NONE,
            400,
            None,
        )
        return res.unpack()

    def _refresh(self) -> None:
        try:
            names = self._call(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "ListNames",
            )[0]
        except Exception:
            return

        candidates = [n for n in names if n.startswith("org.mpris.MediaPlayer2.")]
        if not candidates:
            with self._lock:
                self._active_name = ""
                self._identity = ""
                self._status = "Stopped"
                self._title = ""
                self._artist = ""
                self._album = ""
                self._art_url = ""
                self._duration = 0.0
                self._anchor_pos = 0.0
                self._last_reported_pos = -1.0
            return

        best_score = -1
        best_state: dict[str, Any] | None = None

        for bus_name in candidates:
            try:
                props = self._call(
                    bus_name,
                    "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties",
                    "GetAll",
                    GLib.Variant("(s)", ("org.mpris.MediaPlayer2.Player",)),
                )[0]
            except Exception:
                continue

            status = str(props.get("PlaybackStatus", "Stopped"))
            meta = props.get("Metadata", {}) or {}
            title = str(meta.get("xesam:title") or "")
            raw_artist = meta.get("xesam:artist")
            if isinstance(raw_artist, (list, tuple)):
                artist = ", ".join(str(a) for a in raw_artist if a)
            else:
                artist = str(raw_artist or "")
            if status == "Stopped" and not title:
                continue

            score = 0
            if status == "Playing":
                score += 100
            elif status == "Paused":
                score += 40
            if bus_name == self._active_name:
                score += 10
            if "ytm_rs" in bus_name or "spotify" in bus_name:
                score += 5

            if score > best_score:
                best_score = score
                best_state = {
                    "bus_name": bus_name,
                    "status": status,
                    "title": title,
                    "artist": artist,
                    "album": str(meta.get("xesam:album") or ""),
                    "url": str(meta.get("xesam:url") or ""),
                    "artUrl": str(meta.get("mpris:artUrl") or ""),
                    "trackId": str(meta.get("mpris:trackid") or "/"),
                    "duration": float(meta.get("mpris:length") or 0) / 1_000_000.0,
                    "rate": float(props.get("Rate") or 1.0),
                    "position": float(props.get("Position") or 0) / 1_000_000.0,
                    "shuffle": bool(props.get("Shuffle", False)),
                    "loop": str(props.get("LoopStatus") or "None"),
                    "canSeek": bool(props.get("CanSeek", False)),
                    "canNext": bool(props.get("CanGoNext", True)),
                    "canPrev": bool(props.get("CanGoPrevious", True)),
                }

        if not best_state:
            with self._lock:
                self._active_name = ""
                self._identity = ""
                self._status = "Stopped"
                self._title = ""
                self._artist = ""
                self._album = ""
                self._art_url = ""
                self._duration = 0.0
                self._anchor_pos = 0.0
                self._last_reported_pos = -1.0
            return

        identity = self._identity
        if best_state["bus_name"] != self._active_name or not identity:
            try:
                root_props = self._call(
                    best_state["bus_name"],
                    "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties",
                    "GetAll",
                    GLib.Variant("(s)", ("org.mpris.MediaPlayer2",)),
                )[0]
                identity = str(root_props.get("Identity") or "")
            except Exception:
                identity = best_state["bus_name"].removeprefix("org.mpris.MediaPlayer2.")

        now = time.monotonic()
        with self._lock:
            track_changed = (
                best_state["bus_name"] != self._active_name
                or best_state["title"] != self._title
                or best_state["artist"] != self._artist
            )
            status_changed = best_state["status"] != self._status
            reported_pos = best_state["position"]
            reported_moved = self._last_reported_pos >= 0 and abs(reported_pos - self._last_reported_pos) > 0.05
            extrapolated = self._anchor_pos + (
                (now - self._anchor_ts) * self._rate if self._status == "Playing" else 0.0
            )
            drift = abs(reported_pos - extrapolated)

            self._active_name = best_state["bus_name"]
            self._identity = identity
            self._status = best_state["status"]
            self._title = best_state["title"]
            self._artist = best_state["artist"]
            self._album = best_state["album"]
            self._url = best_state["url"]
            self._art_url = best_state["artUrl"]
            self._track_id = best_state["trackId"]
            self._duration = best_state["duration"]
            self._rate = best_state["rate"]
            self._shuffle = best_state["shuffle"]
            self._loop = best_state["loop"]
            self._can_seek = best_state["canSeek"]
            self._can_next = best_state["canNext"]
            self._can_prev = best_state["canPrev"]
            self._last_reported_pos = reported_pos

            # Only re-anchor when the track switches, or when the player actually emits a new shifted position
            if track_changed:
                self._anchor_pos = reported_pos
                self._anchor_ts = now
            elif status_changed:
                self._anchor_pos = reported_pos if reported_moved else extrapolated
                self._anchor_ts = now
            elif self._status == "Playing" and reported_moved and drift > 0.8:
                self._anchor_pos = reported_pos
                self._anchor_ts = now

    def control(self, cmd: str, value: Any = None) -> None:
        with self._lock:
            target = self._active_name
            track_id = self._track_id or "/"
            cur_shuffle = self._shuffle
            cur_loop = self._loop
            cur_dur = self._duration
        if not target:
            return
        try:
            if cmd in ("play_pause", "next", "prev"):
                method_map = {"play_pause": "PlayPause", "next": "Next", "prev": "Previous"}
                self._call(target, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", method_map[cmd])
            elif cmd == "raise":
                self._call(target, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2", "Raise")
            elif cmd == "seek" and value is not None:
                pos_sec = max(0.0, float(value))
                if cur_dur > 0:
                    pos_sec = min(pos_sec, cur_dur)
                pos_us = int(pos_sec * 1_000_000)
                if not track_id.startswith("/"):
                    track_id = "/"
                self._call(
                    target,
                    "/org/mpris/MediaPlayer2",
                    "org.mpris.MediaPlayer2.Player",
                    "SetPosition",
                    GLib.Variant("(ox)", (track_id, pos_us)),
                )
                with self._lock:
                    self._anchor_pos = pos_sec
                    self._anchor_ts = time.monotonic()
            elif cmd == "toggle_shuffle":
                new_val = not cur_shuffle
                self._call(
                    target,
                    "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties",
                    "Set",
                    GLib.Variant("(ssv)", ("org.mpris.MediaPlayer2.Player", "Shuffle", GLib.Variant("b", new_val))),
                )
                with self._lock:
                    self._shuffle = new_val
            elif cmd == "cycle_loop":
                order = ["None", "Playlist", "Track"]
                nxt = order[(order.index(cur_loop) + 1) % len(order)] if cur_loop in order else "Playlist"
                self._call(
                    target,
                    "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties",
                    "Set",
                    GLib.Variant("(ssv)", ("org.mpris.MediaPlayer2.Player", "LoopStatus", GLib.Variant("s", nxt))),
                )
                with self._lock:
                    self._loop = nxt
        except Exception:
            pass


class WsClient:
    def __init__(self, writer: asyncio.StreamWriter) -> None:
        self.writer = writer
        self.write_lock = asyncio.Lock()

    async def send_frame(self, opcode: int, payload: bytes) -> None:
        n = len(payload)
        b0 = 0x80 | opcode
        if n < 126:
            header = bytes((b0, n))
        elif n < 65536:
            header = struct.pack("!BBH", b0, 126, n)
        else:
            header = struct.pack("!BBQ", b0, 127, n)
        async with self.write_lock:
            self.writer.write(header + payload)
            await self.writer.drain()

    async def send_text(self, text: str) -> None:
        await self.send_frame(0x1, text.encode("utf-8"))


class WaveLyricsServer:
    def __init__(self) -> None:
        self.audio = AudioAnalyzer()
        self.lyrics = LyricsResolver()
        self.mpris = MprisTracker()
        self.clients: set[WsClient] = set()
        self._no_client_since: float | None = time.monotonic()

    async def handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        client: WsClient | None = None
        try:
            raw_hdr = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=3.0)
            headers: dict[str, str] = {}
            for line in raw_hdr.decode("utf-8", errors="ignore").split("\r\n")[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            ws_key = headers.get("sec-websocket-key")
            if not ws_key:
                writer.write(b"HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n")
                await writer.drain()
                return

            accept = base64.b64encode(
                hashlib.sha1((ws_key + WS_MAGIC).encode("ascii")).digest()
            ).decode("ascii")
            resp = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            )
            writer.write(resp.encode("ascii"))
            await writer.drain()

            client = WsClient(writer)
            self.clients.add(client)
            self._no_client_since = None
            self.audio.start()

            while True:
                head = await reader.readexactly(2)
                opcode = head[0] & 0x0F
                masked = (head[1] & 0x80) != 0
                length = head[1] & 0x7F
                if length == 126:
                    length = struct.unpack("!H", await reader.readexactly(2))[0]
                elif length == 127:
                    length = struct.unpack("!Q", await reader.readexactly(8))[0]
                if length > 65536:
                    break
                mask = await reader.readexactly(4) if masked else b""
                payload = bytearray(await reader.readexactly(length))
                if masked:
                    for i in range(length):
                        payload[i] ^= mask[i & 3]

                if opcode == 0x8:  # Close
                    try:
                        await client.send_frame(0x8, b"")
                    except Exception:
                        pass
                    break
                elif opcode == 0x9:  # Ping
                    await client.send_frame(0xA, bytes(payload))
                elif opcode == 0x1:  # Text command
                    try:
                        msg = json.loads(payload.decode("utf-8"))
                        cmd = str(msg.get("cmd") or "")
                        if cmd:
                            self.mpris.control(cmd, msg.get("value"))
                    except Exception:
                        pass
        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError, TimeoutError):
            pass
        except Exception:
            pass
        finally:
            if client is not None:
                self.clients.discard(client)
                if not self.clients:
                    self._no_client_since = time.monotonic()
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def broadcast_loop(self) -> None:
        interval = 1.0 / FPS
        loop = asyncio.get_running_loop()
        while True:
            t0 = time.monotonic()
            if not self.clients:
                if self._no_client_since and (t0 - self._no_client_since) > 5.0:
                    self.audio.stop()
                await asyncio.sleep(0.15)
                continue

            media = await loop.run_in_executor(None, self.mpris.poll_if_due)
            status = media["status"]
            is_playing = status == "Playing"

            if media["title"] and status in ("Playing", "Paused"):
                self.lyrics.request_track(
                    media["title"],
                    media["artist"],
                    media["album"],
                    media["duration"],
                    media["url"],
                )
                lyric = self.lyrics.get_lyric(media["position"])
            else:
                self.lyrics.clear()
                lyric = ""

            bars = self.audio.step_bars(is_playing)
            frame = json.dumps(
                {
                    "bars": bars,
                    "lyric": lyric,
                    "title": media["title"],
                    "artist": media["artist"],
                    "album": media["album"],
                    "artUrl": media["artUrl"],
                    "player": media["identity"],
                    "duration": round(media["duration"], 2),
                    "position": round(media["position"], 2),
                    "shuffle": media["shuffle"],
                    "loop": media["loop"],
                    "canSeek": media["canSeek"],
                    "canNext": media["canNext"],
                    "canPrev": media["canPrev"],
                    "playing": is_playing,
                    "status": status,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )

            dead: list[WsClient] = []
            for client in list(self.clients):
                try:
                    await client.send_text(frame)
                except Exception:
                    dead.append(client)
            for client in dead:
                self.clients.discard(client)
                if not self.clients:
                    self._no_client_since = time.monotonic()

            elapsed = time.monotonic() - t0
            await asyncio.sleep(max(0.002, interval - elapsed))

    async def run(self, port: int = PORT) -> None:
        server = await asyncio.start_server(self.handle_connection, HOST, port, reuse_address=True)
        stop_event = asyncio.Event()

        def _handle_sig() -> None:
            stop_event.set()

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _handle_sig)

        broadcaster = asyncio.create_task(self.broadcast_loop())
        try:
            async with server:
                await stop_event.wait()
        finally:
            broadcaster.cancel()
            self.audio.stop()
            self.lyrics.stop()


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Wave Lyrics WebSocket backend")
    parser.add_argument("--port", type=int, default=PORT, help="WebSocket listen port")
    args = parser.parse_args()
    asyncio.run(WaveLyricsServer().run(port=args.port))


if __name__ == "__main__":
    main()
