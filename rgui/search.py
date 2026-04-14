from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from queue import Queue
import re
import shutil
import subprocess
import threading
import time


@dataclass(slots=True)
class SearchMatch:
    path: Path
    line_number: int
    column: int
    text: str


@dataclass(slots=True)
class SearchEvent:
    search_id: int
    kind: str
    payload: object | None = None


class RipgrepSearcher:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._process: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._search_id = 0

    @staticmethod
    def rg_path() -> str | None:
        return shutil.which("rg")

    @classmethod
    def is_available(cls) -> bool:
        return cls.rg_path() is not None

    @classmethod
    def version(cls) -> str:
        rg = cls.rg_path()
        if rg is None:
            return "ripgrep (rg) not found"

        try:
            completed = subprocess.run(
                [rg, "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError:
            return "ripgrep (rg) not found"

        first_line = completed.stdout.splitlines()[0] if completed.stdout else ""
        return first_line or "ripgrep available"

    def search(self, directory: Path, query: str, events: Queue[SearchEvent]) -> int | None:
        if not self.is_available():
            events.put(SearchEvent(0, "error", "未检测到 ripgrep (rg)。请先安装 rg 并确保它在 PATH 中。"))
            return None

        if self._thread and self._thread.is_alive():
            self.stop(wait=True)

        with self._lock:
            self._search_id += 1
            search_id = self._search_id

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_search,
            name="ripgrep-search-thread",
            daemon=True,
            args=(search_id, directory, query, events),
        )
        self._thread.start()
        return search_id

    def stop(self, wait: bool = False) -> None:
        self._stop_event.set()

        with self._lock:
            process = self._process

        if process and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                process.kill()
            except OSError:
                pass

        if wait and self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _run_search(self, search_id: int, directory: Path, query: str, events: Queue[SearchEvent]) -> None:
        rg = self.rg_path()
        if rg is None:
            events.put(SearchEvent(search_id, "error", "未检测到 ripgrep (rg)。请先安装 rg 并确保它在 PATH 中。"))
            return

        command = [
            rg,
            "--vimgrep",
            "--line-buffered",
            "--smart-case",
            "--hidden",
            "--follow",
            "--glob",
            "!.git/**",
            "--color",
            "never",
            "--",
            query,
            str(directory),
        ]

        started_at = time.perf_counter()
        events.put(SearchEvent(search_id, "started", {"command": command, "directory": str(directory), "query": query}))

        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            events.put(SearchEvent(search_id, "error", f"无法启动 rg: {exc}"))
            return

        with self._lock:
            self._process = process

        count = 0
        error_lines: list[str] = []

        assert process.stdout is not None
        assert process.stderr is not None

        for raw_line in process.stdout:
            if self._stop_event.is_set():
                break

            match = self._parse_match(raw_line.rstrip("\n"))
            if match is None:
                continue

            count += 1
            events.put(SearchEvent(search_id, "match", match))

        if self._stop_event.is_set() and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass

        stderr_text = process.stderr.read()
        if stderr_text:
            error_lines = [line for line in stderr_text.splitlines() if line.strip()]

        return_code = process.wait()
        elapsed = time.perf_counter() - started_at

        with self._lock:
            self._process = None

        if self._stop_event.is_set():
            events.put(SearchEvent(search_id, "cancelled", {"count": count, "elapsed": elapsed}))
            return

        if return_code not in (0, 1):
            message = "\n".join(error_lines) if error_lines else f"rg exited with code {return_code}"
            events.put(SearchEvent(search_id, "error", message))
            return

        events.put(
            SearchEvent(
                search_id,
                "done",
                {
                    "count": count,
                    "elapsed": elapsed,
                    "stderr": error_lines,
                    "return_code": return_code,
                },
            )
        )

    @staticmethod
    def _parse_match(line: str) -> SearchMatch | None:
        match = re.match(r"^(.*):(\d+):(\d+):(.*)$", line)
        if match is None:
            return None

        path_str, line_no_str, column_str, text = match.groups()

        try:
            line_number = int(line_no_str)
            column = int(column_str)
        except ValueError:
            return None

        return SearchMatch(
            path=Path(path_str),
            line_number=line_number,
            column=column,
            text=text,
        )
