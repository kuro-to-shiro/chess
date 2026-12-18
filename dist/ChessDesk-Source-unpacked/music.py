"""One user-initiated background music session shared by all Chess Desk pages."""
import json
import os
import queue
import subprocess
import sys
import threading

from engine_service import resource_path


class MusicPlayer:
    def __init__(self, save_dir):
        self.profile = save_dir / "MusicProfile"
        self.settings = save_dir / "music.json"
        self.volume = 35
        try:
            value = json.loads(self.settings.read_text(encoding="utf-8"))["volume"]
            if type(value) is int and 0 <= value <= 100:
                self.volume = value
        except (OSError, ValueError, TypeError, KeyError):
            pass
        self.saved_volume = self.volume
        self.reported_volume = None
        self.process = None
        self.events = queue.SimpleQueue()
        self.state = "stopped"

    def set_volume(self, value):
        value = max(0, min(100, round(value)))
        if self.volume != value:
            self.volume = value
            if self.process is not None:
                self._send(f"volume {value}")

    def save_volume(self):
        if self.volume == self.saved_volume:
            return
        try:
            self.settings.parent.mkdir(parents=True, exist_ok=True)
            temp = self.settings.with_suffix(f".{os.getpid()}.tmp")
            temp.write_text(json.dumps({"volume": self.volume}), encoding="utf-8")
            temp.replace(self.settings)
            self.saved_volume = self.volume
        except OSError:
            pass

    def _open(self):
        folder = "music" if getattr(sys, "frozen", False) else "build/music"
        executable = resource_path(folder) / "Player.exe"
        try:
            process = subprocess.Popen(
                [str(executable), str(self.profile), str(self.volume)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                text=True, encoding="ascii", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError:
            self.state = "unavailable"
            return
        self.process = process
        self.state = "loading"
        events = self.events

        def listen():
            with process.stdout:
                for line in process.stdout:
                    events.put((process, line.strip()))
            events.put((process, "closed"))

        threading.Thread(target=listen, daemon=True).start()

    def toggle(self):
        self.poll()
        if self.process is None or self.state in ("failed", "unavailable", "blocked"):
            self.close()
            self._open()
        elif self.state in ("playing", "loading"):
            self._send("pause")
        else:
            self._send("play")

    def _send(self, command):
        try:
            self.process.stdin.write(command + "\n")
            self.process.stdin.flush()
        except OSError:
            self.close()

    def poll(self):
        while True:
            try:
                process, status = self.events.get_nowait()
            except queue.Empty:
                return
            if process is not self.process:
                continue
            if status == "closed":
                process.stdin.close()
                self.process = None
                if self.state != "unavailable":
                    self.state = "stopped"
            elif status.startswith("volume ") and status[7:].isdigit():
                self.reported_volume = int(status[7:])
            elif status in ("playing", "paused", "blocked", "failed", "unavailable"):
                self.state = status

    def close(self):
        self.save_volume()
        self.reported_volume = None
        process, self.process = self.process, None
        self.state = "stopped"
        if process is not None:
            try:
                process.stdin.close()
            except OSError:
                pass
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=2)
