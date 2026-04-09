#!/usr/bin/env python3
"""Desktop frontend for Media Sorter."""

from __future__ import annotations

import contextlib
import sys
import threading
import webbrowser
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ModuleNotFoundError as exc:
    if exc.name == "tkinter":
        print(
            "Missing dependency: tkinter.\n"
            "On Ubuntu/Debian run: sudo apt update && sudo apt install -y python3-tk",
            file=sys.stderr,
        )
        raise SystemExit(1)
    raise

from media_sorter import Stats, sort_media

FOOTER_LINK_TEXT = "Visit My Website"
FOOTER_URL = "https://www.bib3k.me/"


class MediaSorterApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Media Sorter")
        self.geometry("980x690")
        self.minsize(860, 620)
        self.configure(bg="#f2f3f8")

        self.source_var = tk.StringVar()
        self.destination_var = tk.StringVar()
        self.duplicates_var = tk.StringVar()
        self.dry_run_var = tk.BooleanVar(value=True)
        self.keep_duplicates_var = tk.BooleanVar(value=False)

        self._apply_style()
        self._build_layout()

    def _apply_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Header.TLabel", background="#f2f3f8", foreground="#1b2432", font=("Segoe UI", 24, "bold"))
        style.configure("SubHeader.TLabel", background="#f2f3f8", foreground="#576074", font=("Segoe UI", 11))
        style.configure("Section.TLabel", background="#ffffff", foreground="#1b2432", font=("Segoe UI", 11, "bold"))
        style.configure("Body.TLabel", background="#ffffff", foreground="#2e3645", font=("Segoe UI", 10))
        style.configure("Small.TLabel", background="#ffffff", foreground="#5a6375", font=("Segoe UI", 9))

        style.configure(
            "Primary.TButton",
            font=("Segoe UI", 11, "bold"),
            foreground="#ffffff",
            background="#005f99",
            borderwidth=0,
            padding=(14, 10),
        )
        style.map("Primary.TButton", background=[("active", "#0d7dbf"), ("disabled", "#8aa8bc")])

        style.configure("Secondary.TButton", font=("Segoe UI", 10), padding=(12, 8))

    def _build_layout(self) -> None:
        wrapper = ttk.Frame(self, style="Card.TFrame", padding=0)
        wrapper.pack(fill="both", expand=True, padx=18, pady=18)

        top_band = tk.Canvas(wrapper, height=118, bg="#f2f3f8", highlightthickness=0)
        top_band.pack(fill="x")
        top_band.create_oval(-120, -180, 320, 240, fill="#89c5e3", outline="")
        top_band.create_oval(160, -170, 620, 240, fill="#f9d57f", outline="")
        top_band.create_oval(570, -180, 980, 260, fill="#8f95ff", outline="")

        title_frame = ttk.Frame(wrapper, style="Card.TFrame", padding=(24, 0, 24, 0))
        title_frame.place(x=0, y=10, relwidth=1)
        ttk.Label(title_frame, text="Media Sorter", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            title_frame,
            text="Organize photos and videos by year and month with duplicate cleanup.",
            style="SubHeader.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        content = ttk.Frame(wrapper, style="Card.TFrame", padding=24)
        content.pack(fill="both", expand=True)

        form = ttk.Frame(content, style="Card.TFrame")
        form.pack(fill="x")

        self._folder_row(form, "Source Folder (target to scan)", self.source_var, self._choose_source).pack(fill="x", pady=(0, 14))
        self._folder_row(form, "Destination Folder", self.destination_var, self._choose_destination).pack(fill="x", pady=(0, 10))
        self._folder_row(form, "Duplicates Folder", self.duplicates_var, self._choose_duplicates).pack(fill="x", pady=(0, 10))

        options = ttk.Frame(content, style="Card.TFrame")
        options.pack(fill="x", pady=(6, 14))

        ttk.Checkbutton(
            options,
            text="Dry run (preview only, no file changes)",
            variable=self.dry_run_var,
        ).pack(anchor="w")
        ttk.Checkbutton(
            options,
            text="Keep duplicates in Duplicates Folder",
            variable=self.keep_duplicates_var,
        ).pack(anchor="w", pady=(4, 0))

        actions = ttk.Frame(content, style="Card.TFrame")
        actions.pack(fill="x")

        self.run_btn = ttk.Button(actions, text="Start Sorting", style="Primary.TButton", command=self._run_sorter)
        self.run_btn.pack(side="left")

        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(actions, textvariable=self.status_var, style="Body.TLabel").pack(side="left", padx=(14, 0))

        footer = ttk.Frame(actions, style="Card.TFrame")
        footer.pack(side="right")
        ttk.Label(footer, text="Built with Media Sorter", style="Body.TLabel").pack(side="left", padx=(0, 8))
        link = tk.Label(
            footer,
            text=FOOTER_LINK_TEXT,
            fg="#005f99",
            bg="#ffffff",
            cursor="hand2",
            font=("Segoe UI", 10, "underline"),
        )
        link.pack(side="left")
        link.bind("<Button-1>", self._open_website)

        stats_frame = ttk.Frame(content, style="Card.TFrame")
        stats_frame.pack(fill="x", pady=(16, 14))

        self.metric_vars = {
            "Moved": tk.StringVar(value="0"),
            "Deleted": tk.StringVar(value="0"),
            "Kept": tk.StringVar(value="0"),
            "Scanned": tk.StringVar(value="0"),
            "Skipped": tk.StringVar(value="0"),
        }

        for idx, (name, var) in enumerate(self.metric_vars.items()):
            card = ttk.Frame(stats_frame, style="Card.TFrame", padding=(14, 12))
            card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 10, 0))
            ttk.Label(card, text=name, style="Section.TLabel").pack(anchor="w")
            ttk.Label(card, textvariable=var, style="Header.TLabel").pack(anchor="w", pady=(8, 0))
            stats_frame.grid_columnconfigure(idx, weight=1)

        ttk.Label(content, text="Progress", style="Section.TLabel").pack(anchor="w")
        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_bar = ttk.Progressbar(content, orient="horizontal", mode="determinate", maximum=100, variable=self.progress_var)
        self.progress_bar.pack(fill="x", pady=(8, 2))

        self.current_file_var = tk.StringVar(value="No run yet")
        ttk.Label(content, textvariable=self.current_file_var, style="Small.TLabel").pack(anchor="w", pady=(0, 2))

    def _folder_row(self, parent: ttk.Frame, label: str, var: tk.StringVar, browse_cb) -> ttk.Frame:
        row = ttk.Frame(parent, style="Card.TFrame")
        ttk.Label(row, text=label, style="Section.TLabel").pack(anchor="w")

        entry_row = ttk.Frame(row, style="Card.TFrame")
        entry_row.pack(fill="x", pady=(6, 0))

        entry = ttk.Entry(entry_row, textvariable=var)
        entry.pack(side="left", fill="x", expand=True)

        ttk.Button(entry_row, text="Browse", style="Secondary.TButton", command=browse_cb).pack(side="left", padx=(8, 0))
        return row

    def _choose_source(self) -> None:
        path = filedialog.askdirectory(title="Select source folder")
        if path:
            self.source_var.set(path)

    def _choose_destination(self) -> None:
        path = filedialog.askdirectory(title="Select destination folder")
        if path:
            self.destination_var.set(path)
            if not self.duplicates_var.get().strip():
                self.duplicates_var.set(str(Path(path) / "_duplicates"))

    def _choose_duplicates(self) -> None:
        path = filedialog.askdirectory(title="Select duplicates folder")
        if path:
            self.duplicates_var.set(path)

    def _set_running(self, running: bool) -> None:
        if running:
            self.run_btn.configure(state="disabled")
            self.status_var.set("Sorting in progress...")
        else:
            self.run_btn.configure(state="normal")

    def _open_website(self, _event: tk.Event) -> None:
        webbrowser.open_new_tab(FOOTER_URL)

    def _update_progress(self, current: int, total: int, path: Path, action: str) -> None:
        if total <= 0:
            self.progress_var.set(0.0)
        else:
            self.progress_var.set((current / total) * 100.0)

        self.current_file_var.set(f"{action}: {path.name}")

    def _run_sorter(self) -> None:
        source = Path(self.source_var.get().strip())
        destination = Path(self.destination_var.get().strip())
        duplicates_path_raw = self.duplicates_var.get().strip()

        if not source.exists() or not source.is_dir():
            messagebox.showerror("Invalid Source", "Please choose a valid source folder.")
            return

        if not destination:
            messagebox.showerror("Invalid Destination", "Please choose a destination folder.")
            return

        if self.keep_duplicates_var.get() and not duplicates_path_raw:
            self.duplicates_var.set(str(destination / "_duplicates"))
            duplicates_path_raw = self.duplicates_var.get().strip()

        duplicates_dir = Path(duplicates_path_raw) if duplicates_path_raw else None

        self._set_running(True)
        self.progress_var.set(0.0)
        self.current_file_var.set("Starting...")

        def worker() -> None:
            stats: Stats | None = None
            error: Exception | None = None

            try:
                destination.mkdir(parents=True, exist_ok=True)
                with contextlib.redirect_stdout(sys.stdout):
                    stats = sort_media(
                        source_dir=source,
                        destination_dir=destination,
                        delete_duplicates=not self.keep_duplicates_var.get(),
                        dry_run=self.dry_run_var.get(),
                        duplicates_dir=(duplicates_dir if self.keep_duplicates_var.get() else None),
                        progress_callback=lambda c, t, p, a: self.after(0, self._update_progress, c, t, p, a),
                    )
            except Exception as exc:
                error = exc

            self.after(0, lambda: self._on_worker_done(stats, error))

        threading.Thread(target=worker, daemon=True).start()

    def _on_worker_done(self, stats: Stats | None, error: Exception | None) -> None:
        self._set_running(False)

        if error is not None:
            self.status_var.set("Run failed")
            self.current_file_var.set(f"Error: {error}")
            messagebox.showerror("Sorting Error", str(error))
            return

        if stats is None:
            self.status_var.set("Run failed")
            self.current_file_var.set("Run failed")
            return

        self.progress_var.set(100.0 if stats.scanned > 0 else 0.0)
        self.current_file_var.set("Completed")

        self.metric_vars["Moved"].set(str(stats.organized))
        self.metric_vars["Deleted"].set(str(stats.duplicates_deleted))
        self.metric_vars["Kept"].set(str(stats.duplicates_kept))
        self.metric_vars["Scanned"].set(str(stats.scanned))
        self.metric_vars["Skipped"].set(str(stats.skipped))

        if self.dry_run_var.get():
            self.status_var.set("Dry run completed")
            messagebox.showinfo(
                "Dry Run Complete",
                "Preview finished.\n"
                f"Moved (simulated): {stats.organized}\n"
                f"Deleted (simulated): {stats.duplicates_deleted}\n"
                f"Kept (simulated): {stats.duplicates_kept}",
            )
        else:
            self.status_var.set("Sorting completed")
            messagebox.showinfo(
                "Sorting Complete",
                f"Moved: {stats.organized}\nDeleted duplicates: {stats.duplicates_deleted}\nKept duplicates: {stats.duplicates_kept}",
            )


def main() -> int:
    app = MediaSorterApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
