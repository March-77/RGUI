from __future__ import annotations

from pathlib import Path
from queue import Empty, Queue
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

from rgui.openers import open_file_at_line
from rgui.search import RipgrepSearcher, SearchEvent, SearchMatch


APP_TITLE = "RGUI"
MAX_BATCH_SIZE = 200


class RGUIApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title(APP_TITLE)
        self.geometry("1220x760")
        self.minsize(960, 560)
        self.configure(fg_color="#0a0d0a")

        self.searcher = RipgrepSearcher()
        self.events: Queue[SearchEvent] = Queue()
        self.current_search_id = 0
        self.result_count = 0
        self.tag_index = 0

        self.directory_var = tk.StringVar(value=str(Path.cwd()))
        self.query_var = tk.StringVar()
        self.status_var = tk.StringVar(value=self._build_rg_status())

        self._build_layout()
        self._schedule_event_drain()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self, corner_radius=18, fg_color="#111611", border_width=1, border_color="#1f2f1f")
        top.grid(row=0, column=0, padx=18, pady=(18, 10), sticky="ew")
        top.grid_columnconfigure(1, weight=1)
        top.grid_columnconfigure(3, weight=1)

        title = ctk.CTkLabel(
            top,
            text="RGUI  TERMINAL SEARCH",
            font=ctk.CTkFont(family="Consolas", size=22, weight="bold"),
            text_color="#8eed8e",
        )
        title.grid(row=0, column=0, columnspan=5, padx=18, pady=(16, 8), sticky="w")

        directory_label = ctk.CTkLabel(top, text="目录", text_color="#9db59d")
        directory_label.grid(row=1, column=0, padx=(18, 10), pady=12, sticky="w")

        directory_entry = ctk.CTkEntry(
            top,
            textvariable=self.directory_var,
            height=40,
            corner_radius=10,
            fg_color="#0b100b",
            border_color="#294429",
            text_color="#dff7df",
            font=ctk.CTkFont(family="Consolas", size=14),
        )
        directory_entry.grid(row=1, column=1, padx=(0, 10), pady=12, sticky="ew")

        browse_button = ctk.CTkButton(
            top,
            text="浏览",
            width=92,
            height=40,
            corner_radius=10,
            fg_color="#173217",
            hover_color="#214821",
            command=self._choose_directory,
        )
        browse_button.grid(row=1, column=2, padx=(0, 18), pady=12)

        query_label = ctk.CTkLabel(top, text="搜索", text_color="#9db59d")
        query_label.grid(row=2, column=0, padx=(18, 10), pady=(0, 16), sticky="w")

        self.query_entry = ctk.CTkEntry(
            top,
            textvariable=self.query_var,
            height=42,
            corner_radius=10,
            placeholder_text="输入关键字后回车，例如 TODO、class User、error",
            fg_color="#0b100b",
            border_color="#2d4f2d",
            text_color="#dff7df",
            placeholder_text_color="#637963",
            font=ctk.CTkFont(family="Consolas", size=15),
        )
        self.query_entry.grid(row=2, column=1, columnspan=2, padx=(0, 10), pady=(0, 16), sticky="ew")
        self.query_entry.bind("<Return>", self._on_search_enter)

        search_button = ctk.CTkButton(
            top,
            text="Search",
            width=110,
            height=42,
            corner_radius=10,
            fg_color="#1c5f1c",
            hover_color="#2b7f2b",
            command=self.start_search,
        )
        search_button.grid(row=2, column=3, padx=(0, 10), pady=(0, 16), sticky="e")

        stop_button = ctk.CTkButton(
            top,
            text="Stop",
            width=92,
            height=42,
            corner_radius=10,
            fg_color="#4e1d1d",
            hover_color="#6c2929",
            command=self.stop_search,
        )
        stop_button.grid(row=2, column=4, padx=(0, 18), pady=(0, 16))

        middle = ctk.CTkFrame(self, corner_radius=18, fg_color="#0f130f", border_width=1, border_color="#1c291c")
        middle.grid(row=1, column=0, padx=18, pady=(0, 18), sticky="nsew")
        middle.grid_rowconfigure(1, weight=1)
        middle.grid_columnconfigure(0, weight=1)

        status_bar = ctk.CTkFrame(middle, fg_color="#111611", corner_radius=14)
        status_bar.grid(row=0, column=0, padx=14, pady=(14, 10), sticky="ew")
        status_bar.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(
            status_bar,
            textvariable=self.status_var,
            anchor="w",
            justify="left",
            font=ctk.CTkFont(family="Consolas", size=13),
            text_color="#8fb48f",
        )
        self.status_label.grid(row=0, column=0, padx=14, pady=10, sticky="ew")

        text_frame = ctk.CTkFrame(middle, fg_color="#080b08", corner_radius=14)
        text_frame.grid(row=1, column=0, padx=14, pady=(0, 14), sticky="nsew")
        text_frame.grid_rowconfigure(0, weight=1)
        text_frame.grid_columnconfigure(0, weight=1)

        self.results_text = tk.Text(
            text_frame,
            wrap="none",
            undo=False,
            bg="#070a07",
            fg="#c7f9c7",
            insertbackground="#8eed8e",
            selectbackground="#1f6f1f",
            selectforeground="#f3fff3",
            relief="flat",
            borderwidth=0,
            padx=16,
            pady=16,
            font=("Consolas", 12),
        )
        self.results_text.grid(row=0, column=0, sticky="nsew")

        yscroll = ctk.CTkScrollbar(text_frame, orientation="vertical", command=self.results_text.yview)
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll = ctk.CTkScrollbar(text_frame, orientation="horizontal", command=self.results_text.xview)
        xscroll.grid(row=1, column=0, sticky="ew")

        self.results_text.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set, cursor="xterm")
        self.results_text.tag_configure("header", foreground="#5f915f")
        self.results_text.tag_configure("match_text", foreground="#bfffbf")
        self.results_text.tag_configure("meta", foreground="#d8d071")
        self.results_text.tag_configure("hint", foreground="#6e886e")
        self.results_text.tag_configure(
            "file_link",
            foreground="#6cf06c",
            underline=True,
        )
        self.results_text.insert("end", "RGUI ready. 输入搜索内容后按 Enter。\n", ("header",))
        self.results_text.insert("end", "点击绿色文件名可打开文件。\n", ("hint",))
        self.results_text.configure(state="disabled")

        self.query_entry.focus_set()

    def _build_rg_status(self) -> str:
        version = self.searcher.version()
        if self.searcher.is_available():
            return f"[rg] {version} | 状态: 就绪"
        return "[rg] 未安装或不在 PATH 中 | 状态: 无法搜索"

    def _schedule_event_drain(self) -> None:
        self.after(40, self._drain_events)

    def _drain_events(self) -> None:
        handled = 0

        while handled < MAX_BATCH_SIZE:
            try:
                event = self.events.get_nowait()
            except Empty:
                break

            handled += 1
            self._handle_event(event)

        self._schedule_event_drain()

    def _handle_event(self, event: SearchEvent) -> None:
        if event.search_id and event.search_id != self.current_search_id:
            return

        if event.kind == "started":
            payload = event.payload if isinstance(event.payload, dict) else {}
            directory = payload.get("directory", "")
            query = payload.get("query", "")
            self.status_var.set(f"[search] scanning {directory} | query={query!r}")
            return

        if event.kind == "match" and isinstance(event.payload, SearchMatch):
            self._append_match(event.payload)
            return

        if event.kind == "done" and isinstance(event.payload, dict):
            count = int(event.payload.get("count", 0))
            elapsed = float(event.payload.get("elapsed", 0.0))
            self.status_var.set(f"[done] {count} 条结果 | {elapsed:.2f}s")
            if count == 0:
                self._append_message("未找到匹配结果。\n", "hint")
            return

        if event.kind == "cancelled" and isinstance(event.payload, dict):
            count = int(event.payload.get("count", 0))
            elapsed = float(event.payload.get("elapsed", 0.0))
            self.status_var.set(f"[cancelled] 已停止 | 已收到 {count} 条结果 | {elapsed:.2f}s")
            self._append_message("搜索已取消。\n", "hint")
            return

        if event.kind == "error" and isinstance(event.payload, str):
            self.status_var.set("[error] 搜索失败")
            self._append_message(f"{event.payload}\n", "meta")

    def _append_match(self, match: SearchMatch) -> None:
        self.result_count += 1
        relative_path = self._display_path(match.path)

        self.results_text.configure(state="normal")
        self.results_text.insert("end", f"[{self.result_count:05d}] ", ("meta",))

        tag_name = f"file_link_{self.tag_index}"
        self.tag_index += 1

        self.results_text.insert("end", relative_path, ("file_link", tag_name))

        self.results_text.tag_bind(tag_name, "<Enter>", lambda _event: self.results_text.configure(cursor="hand2"))
        self.results_text.tag_bind(tag_name, "<Leave>", lambda _event: self.results_text.configure(cursor="xterm"))
        self.results_text.tag_bind(
            tag_name,
            "<Button-1>",
            lambda _event, p=match.path, line=match.line_number: self._open_match(p, line),
        )

        self.results_text.insert(
            "end",
            f":{match.line_number}:{match.column}  {match.text}\n",
            ("match_text",),
        )
        self.results_text.configure(state="disabled")
        self.results_text.see("end")

        self.status_var.set(f"[streaming] 已接收 {self.result_count} 条结果")

    def _append_message(self, text: str, tag: str) -> None:
        self.results_text.configure(state="normal")
        self.results_text.insert("end", text, (tag,))
        self.results_text.configure(state="disabled")
        self.results_text.see("end")

    def _display_path(self, path: Path) -> str:
        directory = Path(self.directory_var.get()).resolve()

        try:
            return str(path.resolve().relative_to(directory))
        except (OSError, ValueError):
            return str(path)

    def _open_match(self, path: Path, line_number: int) -> None:
        ok, message = open_file_at_line(path, line_number)
        if ok:
            self.status_var.set(message)
        else:
            self.status_var.set("[open] 失败")
            self._append_message(f"{message}\n", "meta")

    def _choose_directory(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.directory_var.get() or str(Path.cwd()))
        if selected:
            self.directory_var.set(selected)

    def _on_search_enter(self, _event: tk.Event) -> str:
        self.start_search()
        return "break"

    def start_search(self) -> None:
        query = self.query_var.get().strip()
        directory = Path(self.directory_var.get()).expanduser()

        if not self.searcher.is_available():
            self.status_var.set("[rg] 未安装，无法搜索")
            self._append_message("未检测到 ripgrep (rg)。请安装后再启动搜索。\n", "meta")
            return

        if not query:
            self.status_var.set("[search] 请输入关键字")
            return

        if not directory.exists() or not directory.is_dir():
            self.status_var.set("[search] 目录无效")
            self._append_message(f"目录不存在或不可用: {directory}\n", "meta")
            return

        self.result_count = 0
        self._clear_results()
        search_id = self.searcher.search(directory.resolve(), query, self.events)
        if search_id is not None:
            self.current_search_id = search_id

    def stop_search(self) -> None:
        self.searcher.stop()

    def _clear_results(self) -> None:
        self.tag_index = 0
        self.results_text.configure(state="normal")
        self.results_text.delete("1.0", "end")
        self.results_text.insert("end", "FILE                                   LINE:COL  CONTENT\n", ("header",))
        self.results_text.insert(
            "end",
            "--------------------------------------------------------------------------\n",
            ("header",),
        )
        self.results_text.configure(state="disabled")

    def _on_close(self) -> None:
        self.searcher.stop(wait=True)
        self.destroy()


def main() -> None:
    app = RGUIApp()
    app.mainloop()
