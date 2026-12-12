"""
Tkinter desktop interface for the Solar Brick Charging Test Station.

    python ui.py
"""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import config as cfg
from main2 import build_plc
from test_engine import TEST_MAP, TESTS, TestRunner

# ------------------------------------------------------------------ Styling
BG_PAGE = "#F4F6F9"
BG_CARD = "#FFFFFF"
TEXT_PRIMARY = "#1B2430"
TEXT_MUTED = "#6B7685"
BORDER_LINE = "#DDE2E8"
HEADER_NAVY = "#14213D"

COLOR_SOLAR = "#F4A000"
COLOR_GRID = "#2F6FDE"
COLOR_DISCHARGE = "#7B61FF"
COLOR_SHORT_CIRCUIT = "#D93838"
COLOR_IDLE = "#C9D0D8"

COLOR_PASS = "#1E9E5A"
COLOR_FAIL = "#D93838"
COLOR_WARN = "#E08A00"
RELAY_OFF_FILL = "#E3E7EC"

TEST_ACCENT_COLORS = {
    "SOLAR": COLOR_SOLAR,
    "GRID": COLOR_GRID,
    "DISCHARGE": COLOR_DISCHARGE,
    "SHORT_CIRCUIT": COLOR_SHORT_CIRCUIT,
}

UPCOMING_TINT_COLORS = {
    COLOR_SOLAR: "#FBDFA0",
    COLOR_GRID: "#B9CFF5",
    COLOR_DISCHARGE: "#D4CBFF",
    COLOR_SHORT_CIRCUIT: "#F5B9B9",
    COLOR_IDLE: "#E6EAEE",
}

FONT_FAMILY = "Segoe UI"
FONT_APP_TITLE = (FONT_FAMILY, 15, "bold")
FONT_HEADING = (FONT_FAMILY, 10, "bold")
FONT_BODY = (FONT_FAMILY, 10)
FONT_SMALL = (FONT_FAMILY, 9)
FONT_VERDICT = (FONT_FAMILY, 19, "bold")
FONT_METRIC = (FONT_FAMILY, 18, "bold")
FONT_LIVE_VALUE = (FONT_FAMILY, 32, "bold")
FONT_LIVE_STATUS = (FONT_FAMILY, 12, "bold")

STAGE_DESCRIPTIONS = {
    "PRE_SOLAR": "Waiting for first test stage",
    "SOLAR": "Solar charging test",
    "GRID": "Grid charging test",
    "DISCHARGE": "Discharge load test (NI7 / V10.6)",
    "SHORT_CIRCUIT": "Short-circuit protection test (NI6 / V10.5)",
    "DEAD_TIME": "Dead-time gap (all relays off)",
    "POST_STAGE": "Sequence completion tail",
}

RELAY_LABELS = [
    ("Q1", "Solar Src", COLOR_SOLAR),
    ("Q2", "Grid Src", COLOR_GRID),
    ("Q3", "Solar Bus", COLOR_SOLAR),
    ("Q4", "Grid Bus", COLOR_GRID),
    ("Q5", "Short-Ckt", COLOR_SHORT_CIRCUIT),
    ("Q6", "Disch 1", COLOR_DISCHARGE),
    ("Q7", "Disch 2", COLOR_DISCHARGE),
    ("Q8", "Disch 3", COLOR_DISCHARGE),
]


def create_section_card(parent, section_title: str):
    """Build a white card with a title and return (outer_frame, content_frame)."""
    outer_frame = tk.Frame(parent, bg=BG_CARD, highlightbackground=BORDER_LINE, highlightthickness=1)
    tk.Label(
        outer_frame,
        text=section_title.upper(),
        font=FONT_HEADING,
        fg=TEXT_MUTED,
        bg=BG_CARD,
    ).pack(anchor="w", padx=14, pady=(10, 4))

    content_frame = tk.Frame(outer_frame, bg=BG_CARD)
    content_frame.pack(fill="both", expand=True, padx=14, pady=(0, 12))
    return outer_frame, content_frame


class SequenceTimeline(tk.Canvas):
    CANVAS_HEIGHT = 64

    def __init__(self, parent):
        """Create the timeline canvas and redraw it whenever it is resized."""
        super().__init__(parent, height=self.CANVAS_HEIGHT, bg=BG_CARD, highlightthickness=0)
        self.elapsed_seconds = None
        self.target_test = None
        self.bind("<Configure>", lambda _event: self.redraw())

    def active_duration(self) -> float:
        """Return the run length in seconds for the selected test or the full sequence."""
        if self.target_test and self.target_test in TEST_MAP:
            return float(getattr(TEST_MAP[self.target_test], "SINGLE_DURATION", 30.0))
        return float(cfg.SEQUENCE_DURATION)

    def _time_to_x(self, seconds: float, canvas_width: int) -> float:
        """Convert a time in seconds to an x position on the canvas."""
        duration = max(self.active_duration(), 1.0)
        return 4 + (canvas_width - 8) * seconds / duration

    def redraw(self):
        """Redraw the coloured stage bars, time ticks, and the moving cursor."""
        self.delete("all")
        width = self.winfo_width()
        if width < 20:
            return

        total_dur = self.active_duration()
        segments = []

        if self.target_test and self.target_test in TEST_MAP:
            t_cfg = TEST_MAP[self.target_test]
            accent = TEST_ACCENT_COLORS.get(t_cfg.NAME, COLOR_GRID)
            relay_summary = " + ".join(t_cfg.RELAYS)
            coils_list = getattr(t_cfg, "COILS", [getattr(t_cfg, "COIL", cfg.START_COIL)])
            segments.append(
                (0.0, total_dur, accent, f"{t_cfg.NAME}  ({relay_summary}  ·  Coils {coils_list})")
            )
        else:
            cursor_time = 0.0
            for test_cfg in cfg.ENABLED_TESTS:
                if test_cfg.ON_AT > cursor_time:
                    segments.append((cursor_time, test_cfg.ON_AT, COLOR_IDLE, ""))
                accent = TEST_ACCENT_COLORS.get(test_cfg.NAME, COLOR_GRID)
                relay_summary = " + ".join(test_cfg.RELAYS)
                segments.append((test_cfg.ON_AT, test_cfg.OFF_AT, accent, f"{test_cfg.NAME}  ({relay_summary})"))
                cursor_time = test_cfg.OFF_AT
            if cursor_time < total_dur:
                segments.append((cursor_time, total_dur, COLOR_IDLE, ""))

        bar_top, bar_bottom = 8, 36
        tick_marks = {0.0, total_dur}

        for start_s, end_s, accent_color, label_text in segments:
            tick_marks.add(start_s)
            tick_marks.add(end_s)
            x_start = self._time_to_x(start_s, width)
            x_end = self._time_to_x(end_s, width)
            is_upcoming = self.elapsed_seconds is not None and self.elapsed_seconds < start_s
            fill_color = UPCOMING_TINT_COLORS.get(accent_color, COLOR_IDLE) if is_upcoming else accent_color

            self.create_rectangle(
                x_start, bar_top, x_end, bar_bottom,
                fill=fill_color,
                outline=BG_CARD,
                width=2,
            )
            if label_text:
                self.create_text(
                    (x_start + x_end) / 2,
                    (bar_top + bar_bottom) / 2,
                    text=label_text,
                    fill="white",
                    font=FONT_HEADING,
                )

        for tick_s in sorted(tick_marks):
            text_anchor = "w" if tick_s == 0 else ("e" if tick_s == total_dur else "center")
            self.create_text(
                self._time_to_x(tick_s, width),
                bar_bottom + 14,
                text=f"{tick_s:g}s",
                fill=TEXT_MUTED,
                font=FONT_SMALL,
                anchor=text_anchor,
            )

        if self.elapsed_seconds is not None:
            clamped_s = min(self.elapsed_seconds, total_dur)
            cursor_x = self._time_to_x(clamped_s, width)
            self.create_line(cursor_x, bar_top - 6, cursor_x, bar_bottom + 4, fill=HEADER_NAVY, width=3)
            self.create_polygon(
                cursor_x - 6, bar_top - 8,
                cursor_x + 6, bar_top - 8,
                cursor_x, bar_top - 1,
                fill=HEADER_NAVY,
            )

    def set_target_test(self, target_test):
        """Switch the timeline to a single test (or None for the full sequence) and redraw."""
        self.target_test = target_test
        self.elapsed_seconds = None
        self.redraw()

    def update_elapsed_time(self, elapsed_seconds):
        """Move the cursor to the current elapsed time and redraw."""
        self.elapsed_seconds = elapsed_seconds
        self.redraw()


class RelayIndicator(tk.Frame):
    def __init__(self, parent, relay_name: str, role_caption: str, active_color: str):
        """Create one round lamp with the relay name and role underneath."""
        super().__init__(parent, bg=BG_CARD)
        self.active_color = active_color
        self.light_canvas = tk.Canvas(self, width=38, height=38, bg=BG_CARD, highlightthickness=0)
        self.light_canvas.pack()
        self.lamp_oval = self.light_canvas.create_oval(
            4, 4, 34, 34, fill=RELAY_OFF_FILL, outline=BORDER_LINE, width=2
        )
        tk.Label(self, text=relay_name, font=FONT_SMALL, fg=TEXT_PRIMARY, bg=BG_CARD).pack()
        tk.Label(self, text=role_caption, font=(FONT_FAMILY, 8), fg=TEXT_MUTED, bg=BG_CARD).pack()

    def set_energized(self, is_on: bool, has_fault: bool = False):
        """Light the lamp in its colour when on (red if faulted), or grey when off."""
        if is_on and has_fault:
            fill_color = COLOR_FAIL
        elif is_on:
            fill_color = self.active_color
        else:
            fill_color = RELAY_OFF_FILL

        border_color = fill_color if is_on else BORDER_LINE
        self.light_canvas.itemconfig(self.lamp_oval, fill=fill_color, outline=border_color)


class TestResultCard(tk.Frame):
    def __init__(self, parent, test_name: str, accent_color: str):
        """Create a result card with a coloured side bar, verdict, metrics, and reason labels."""
        super().__init__(parent, bg=BG_CARD, highlightbackground=BORDER_LINE, highlightthickness=1)
        accent_bar = tk.Frame(self, bg=accent_color, width=6)
        accent_bar.pack(side="left", fill="y")

        content = tk.Frame(self, bg=BG_CARD)
        content.pack(side="left", fill="both", expand=True, padx=14, pady=6)

        tk.Label(content, text=f"{test_name} TEST", font=FONT_HEADING, fg=TEXT_MUTED, bg=BG_CARD).pack(anchor="w")
        self.verdict_label = tk.Label(content, text="—", font=FONT_VERDICT, fg=TEXT_MUTED, bg=BG_CARD)
        self.verdict_label.pack(anchor="w")

        self.metrics_label = tk.Label(content, text="Not run", font=FONT_BODY, fg=TEXT_PRIMARY, bg=BG_CARD, justify="left")
        self.metrics_label.pack(anchor="w")

        self.reason_label = tk.Label(
            content, text="", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD, wraplength=320, justify="left"
        )
        self.reason_label.pack(anchor="w", pady=(4, 0))

    def reset_display(self, skipped: bool = False):
        """Clear the card to its waiting state, or mark it as skipped."""
        self.verdict_label.config(text="SKIPPED" if skipped else "—", fg=TEXT_MUTED)
        self.metrics_label.config(text="Not selected" if skipped else "Waiting…")
        self.reason_label.config(text="")

    def show_live_progress(self, graded_count: int, failed_count: int):
        """Show how many settled samples so far are within limits."""
        if graded_count == 0:
            return
        status_color = COLOR_WARN if failed_count else COLOR_PASS
        self.verdict_label.config(text="RUNNING", fg=status_color)
        self.metrics_label.config(text=f"{graded_count - failed_count}/{graded_count} settled samples in limits")

    def show_final_verdict(self, stage_result):
        """Show the final PASS/FAIL, the averages, and the reason for this stage."""
        verdict_color = COLOR_PASS if stage_result.verdict == "PASS" else COLOR_FAIL
        self.verdict_label.config(text=stage_result.verdict, fg=verdict_color)
        self.metrics_label.config(
            text=f"Avg  {stage_result.avg_v:.2f} V   {stage_result.avg_i:.3f} A   {stage_result.avg_w:.1f} W"
        )
        self.reason_label.config(text=stage_result.reason)


class ChargingTestApp(tk.Tk):
    def __init__(self):
        """Create the main window, set up state variables, build the layout, and start event polling."""
        super().__init__()
        self.title("Solar Brick – Charging Test Station")
        self.configure(bg=BG_PAGE)
        self.minsize(1040, 780)
        self.geometry("1120x800")

        self.event_queue = queue.Queue()
        self.stop_signal = threading.Event()
        self.runner_thread = None
        self.is_closing = False
        self.latest_csv_path = None
        self.last_logged_stage = None
        self.active_run_duration = float(cfg.SEQUENCE_DURATION)
        self.sample_counts = {name: [0, 0] for name in TESTS}

        self.selected_test = tk.StringVar(value="ALL (Full Sequence)")

        self._build_layout()
        self._handle_test_selection_change()
        self.protocol("WM_DELETE_WINDOW", self._handle_window_close)
        self.after(100, self._poll_worker_events)

    def _get_target_test(self):
        """Return the chosen test name, or None when the full sequence is selected."""
        val = self.selected_test.get()
        return None if val.startswith("ALL") else val

    def _build_layout(self):
        """Build every widget in the window: header, controls, timeline, relays, results, and footer."""
        top_banner = tk.Frame(self, bg=HEADER_NAVY)
        top_banner.pack(fill="x")
        tk.Label(
            top_banner,
            text="Solar Brick  ·  Charging Test Station",
            font=FONT_APP_TITLE,
            fg="white",
            bg=HEADER_NAVY,
        ).pack(side="left", padx=18, pady=12)

        self.connection_badge = tk.Label(
            top_banner,
            text=f"LOGO!  {cfg.PLC_IP}:{cfg.PLC_PORT}",
            font=FONT_HEADING,
            fg="#AFC3E6",
            bg=HEADER_NAVY,
        )
        self.connection_badge.pack(side="right", padx=18)

        workspace = tk.Frame(self, bg=BG_PAGE)
        workspace.pack(fill="both", expand=True, padx=16, pady=14)
        workspace.columnconfigure(0, weight=1)
        workspace.columnconfigure(1, weight=1)

        # Row 0: Run Controls
        controls_card, controls_body = create_section_card(workspace, "Test Controls")
        controls_card.grid(row=0, column=0, columnspan=2, sticky="ew")

        tk.Label(controls_body, text="Test Mode:", font=FONT_HEADING, bg=BG_CARD, fg=TEXT_PRIMARY).pack(
            side="left", padx=(0, 4)
        )
        test_combo = ttk.Combobox(
            controls_body,
            textvariable=self.selected_test,
            values=["ALL (Full Sequence)", *TESTS],
            width=20,
            state="readonly",
        )
        test_combo.pack(side="left")
        test_combo.bind("<<ComboboxSelected>>", lambda _e: self._handle_test_selection_change())

        self.coil_info_label = tk.Label(controls_body, text="", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD)
        self.coil_info_label.pack(side="left", padx=(8, 0))

        self.stop_button = tk.Button(
            controls_body,
            text="■  STOP",
            font=FONT_HEADING,
            bg=COLOR_FAIL,
            fg="white",
            activebackground="#B52A2A",
            activeforeground="white",
            relief="flat",
            padx=14,
            pady=6,
            state="disabled",
            command=self._stop_test,
        )
        self.stop_button.pack(side="right")

        self.start_button = tk.Button(
            controls_body,
            text="▶  START TEST",
            font=FONT_HEADING,
            bg=COLOR_PASS,
            fg="white",
            activebackground="#16804A",
            activeforeground="white",
            relief="flat",
            padx=14,
            pady=6,
            command=self._start_test,
        )
        self.start_button.pack(side="right", padx=8)

        # Row 1: Sequence Timeline
        safety_s = getattr(cfg, "SAFETY_DELAY_S", 2.0)
        timeline_card, timeline_body = create_section_card(
            workspace, f"Sequence  (Sample every {cfg.SAMPLE_PERIOD:g}s  ·  Safety dead-time {safety_s:g}s)"
        )
        timeline_card.grid(row=1, column=0, columnspan=2, sticky="ew", pady=12)

        timeline_header = tk.Frame(timeline_body, bg=BG_CARD)
        timeline_header.pack(fill="x")

        self.stage_title_label = tk.Label(timeline_header, text="Idle", font=FONT_METRIC, fg=TEXT_PRIMARY, bg=BG_CARD)
        self.stage_title_label.pack(side="left")

        self.elapsed_clock_label = tk.Label(
            timeline_header,
            text=f"0.0 / {cfg.SEQUENCE_DURATION:g} s",
            font=FONT_METRIC,
            fg=TEXT_MUTED,
            bg=BG_CARD,
        )
        self.elapsed_clock_label.pack(side="right")

        self.sequence_timeline = SequenceTimeline(timeline_body)
        self.sequence_timeline.pack(fill="x", pady=(8, 0))

        # Row 2 Left: Live Relay Outputs (Q1-Q8) & Telemetry
        outputs_card, outputs_body = create_section_card(workspace, "PLC Relays (Q1-Q8) & Live Telemetry")
        outputs_card.grid(row=2, column=0, sticky="nsew", padx=(0, 6))

        relay_row = tk.Frame(outputs_body, bg=BG_CARD)
        relay_row.pack(anchor="w")

        self.relay_indicators = {}
        for relay_name, role_caption, active_color in RELAY_LABELS:
            indicator = RelayIndicator(relay_row, relay_name, role_caption, active_color)
            indicator.pack(side="left", padx=(0, 8))
            self.relay_indicators[relay_name] = indicator

        live_row = tk.Frame(outputs_body, bg=BG_CARD)
        live_row.pack(anchor="w", pady=(14, 0))

        self.live_value_labels = {}
        for key, caption, unit in (("V", "VOLTAGE", "V"), ("I", "CURRENT", "A"), ("P", "POWER", "W")):
            tile = tk.Frame(live_row, bg=BG_CARD)
            tile.pack(side="left", padx=(0, 22))
            tk.Label(tile, text=caption, font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD).pack(anchor="w")
            value_row = tk.Frame(tile, bg=BG_CARD)
            value_row.pack(anchor="w")
            value_label = tk.Label(value_row, text="—", font=FONT_LIVE_VALUE, fg=TEXT_MUTED, bg=BG_CARD)
            value_label.pack(side="left")
            tk.Label(value_row, text=f" {unit}", font=FONT_HEADING, fg=TEXT_MUTED, bg=BG_CARD).pack(
                side="left", anchor="s", pady=(0, 8)
            )
            self.live_value_labels[key] = value_label

        self.sample_status_label = tk.Label(
            outputs_body, text="", font=FONT_LIVE_STATUS, fg=TEXT_MUTED, bg=BG_CARD, wraplength=420, justify="left"
        )
        self.sample_status_label.pack(anchor="w", pady=(2, 0))

        tk.Label(outputs_body, text="EVENT LOG", font=FONT_HEADING, fg=TEXT_MUTED, bg=BG_CARD).pack(
            anchor="w", pady=(12, 2)
        )
        self.event_log_box = tk.Listbox(
            outputs_body,
            height=6,
            font=FONT_SMALL,
            bg=BG_PAGE,
            fg=TEXT_PRIMARY,
            bd=0,
            highlightthickness=0,
            activestyle="none",
        )
        self.event_log_box.pack(fill="both", expand=True)

        # Row 2 Right: Scrollable Per-Test Result Cards
        results_card, results_body = create_section_card(workspace, "Averaged Test Results")
        results_card.grid(row=2, column=1, sticky="nsew", padx=(6, 0))

        results_canvas = tk.Canvas(results_body, bg=BG_CARD, highlightthickness=0)
        results_scrollbar = ttk.Scrollbar(results_body, orient="vertical", command=results_canvas.yview)
        scrollable_cards_frame = tk.Frame(results_canvas, bg=BG_CARD)

        scrollable_cards_frame.bind(
            "<Configure>",
            lambda _e: results_canvas.configure(scrollregion=results_canvas.bbox("all")),
        )
        canvas_window = results_canvas.create_window((0, 0), window=scrollable_cards_frame, anchor="nw")
        results_canvas.bind(
            "<Configure>",
            lambda e: results_canvas.itemconfig(canvas_window, width=e.width),
        )
        results_canvas.configure(yscrollcommand=results_scrollbar.set)

        def _on_mousewheel(event):
            """Scroll the results list with the mouse wheel."""
            results_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        results_canvas.bind("<Enter>", lambda _e: results_canvas.bind_all("<MouseWheel>", _on_mousewheel))
        results_canvas.bind("<Leave>", lambda _e: results_canvas.unbind_all("<MouseWheel>"))

        results_canvas.pack(side="left", fill="both", expand=True)
        results_scrollbar.pack(side="right", fill="y")

        self.result_cards = {}
        for idx, test_cfg in enumerate(cfg.ENABLED_TESTS):
            accent = TEST_ACCENT_COLORS.get(test_cfg.NAME, COLOR_GRID)
            card_widget = TestResultCard(scrollable_cards_frame, test_cfg.NAME, accent)
            card_widget.pack(fill="x", pady=(0 if idx == 0 else 8, 0))
            self.result_cards[test_cfg.NAME] = card_widget

        workspace.rowconfigure(2, weight=1)

        # Row 3: Overall Verdict Banner
        self.overall_banner = tk.Label(
            workspace,
            text="No test run yet",
            font=FONT_METRIC,
            fg=TEXT_MUTED,
            bg=BG_CARD,
            highlightbackground=BORDER_LINE,
            highlightthickness=1,
            pady=10,
        )
        self.overall_banner.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 0))

        # Bottom Status Bar
        footer_bar = tk.Frame(self, bg=BG_CARD, highlightbackground=BORDER_LINE, highlightthickness=1)
        footer_bar.pack(fill="x", side="bottom")

        self.footer_status_label = tk.Label(footer_bar, text="Ready", font=FONT_SMALL, fg=TEXT_MUTED, bg=BG_CARD)
        self.footer_status_label.pack(side="left", padx=12, pady=5)

        tk.Button(
            footer_bar,
            text="Open results folder",
            font=FONT_SMALL,
            relief="flat",
            bg=BG_CARD,
            fg=COLOR_GRID,
            cursor="hand2",
            command=self._open_results_folder,
        ).pack(side="right", padx=8)

    # ---------------------------------------------------------- actions
    def _handle_test_selection_change(self):
        """Update the timeline, run duration, and coil info when a different test is chosen."""
        target = self._get_target_test()
        self.sequence_timeline.set_target_test(target)
        self.active_run_duration = self.sequence_timeline.active_duration()
        self.elapsed_clock_label.config(text=f"0.0 / {self.active_run_duration:g} s")

        if target and target in TEST_MAP:
            t_cfg = TEST_MAP[target]
            coils = getattr(t_cfg, "COILS", [getattr(t_cfg, "COIL", cfg.START_COIL)])
            vm_bits = [f"V{c // 8}.{c % 8}" for c in coils]
            self.coil_info_label.config(text=f"Coils {coils} ({', '.join(vm_bits)})")
        else:
            c = int(cfg.START_COIL)
            self.coil_info_label.config(text=f"Coil [{c}] (V{c // 8}.{c % 8})")

    def _set_controls_running(self, is_running: bool):
        """Enable the Stop button while running and the Start button otherwise."""
        self.start_button.config(state="disabled" if is_running else "normal")
        self.stop_button.config(state="normal" if is_running else "disabled")

    def _start_test(self):
        """Reset the display, connect to the PLC, and start the test in a background thread."""
        try:
            target = self._get_target_test()
            plc = build_plc()

            self.stop_signal.clear()
            self.sample_counts = {name: [0, 0] for name in TESTS}
            for name, card_widget in self.result_cards.items():
                card_widget.reset_display(skipped=(target is not None and name != target))
            for indicator in self.relay_indicators.values():
                indicator.set_energized(False)
            self._reset_live_readings()

            safety_s = getattr(cfg, "SAFETY_DELAY_S", 2.0)
            self.overall_banner.config(
                text=f"Safety pre-check ({safety_s:g}s dead-time)…", fg=TEXT_MUTED, bg=BG_CARD
            )
            self.sequence_timeline.set_target_test(target)
            self.sequence_timeline.update_elapsed_time(0.0)
            self.active_run_duration = self.sequence_timeline.active_duration()
            self.event_log_box.delete(0, "end")
            self.last_logged_stage = None
            self.footer_status_label.config(text=f"Resetting coils & waiting {safety_s:g}s safety dead-time…")
            self._set_controls_running(True)

            runner = TestRunner(
                plc,
                stop_event=self.stop_signal,
                on_sample=lambda sample: self.event_queue.put(("sample", sample)),
                target_test=target,
            )
            self.latest_csv_path = runner.csv_path

            def execute_runner():
                """Run the test on the worker thread and post the result or error to the queue."""
                try:
                    self.event_queue.put(("done", runner.run()))
                except Exception as exc:
                    self.event_queue.put(("error", str(exc)))

            self.runner_thread = threading.Thread(target=execute_runner, daemon=True)
            self.runner_thread.start()
        except Exception as exc:
            self._on_test_error(str(exc))

    def _reset_live_readings(self):
        """Blank the big readings and reset the stage title and clock for a new run."""
        for label in self.live_value_labels.values():
            label.config(text="—", fg=TEXT_MUTED)
        self.sample_status_label.config(text="", fg=TEXT_MUTED)
        self.stage_title_label.config(text="Starting…")
        self.elapsed_clock_label.config(text=f"0.0 / {self.sequence_timeline.active_duration():g} s")

    def _stop_test(self):
        """Ask the running test to stop safely."""
        self.stop_signal.set()
        self.footer_status_label.config(text="Stopping – safe reverse de-energize & dead-time…")

    def _open_results_folder(self):
        """Open the results folder in the system file browser."""
        folder_path = os.path.abspath(cfg.RESULTS_DIR)
        os.makedirs(folder_path, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(folder_path)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", folder_path])

    def _handle_window_close(self):
        """Close the window, first asking to stop the test if one is running."""
        if self.runner_thread and self.runner_thread.is_alive():
            if not messagebox.askyesno("Test in progress", "A test is currently running. Stop it and exit?"):
                return
            self.stop_signal.set()
            self.is_closing = True
            return
        self.destroy()

    # ------------------------------------------------------------ events
    def _poll_worker_events(self):
        """Check the queue every 100 ms and pass samples, results, and errors to their handlers."""
        try:
            while True:
                event_kind, payload = self.event_queue.get_nowait()
                if event_kind == "sample":
                    self._on_sample_received(payload)
                elif event_kind == "done":
                    self._on_test_completed(payload)
                elif event_kind == "error":
                    self._on_test_error(payload)
        except queue.Empty:
            pass

        if self.is_closing and not (self.runner_thread and self.runner_thread.is_alive()):
            self.destroy()
            return
        self.after(100, self._poll_worker_events)

    def _on_sample_received(self, sample):
        """Update the timeline, relay lamps, live readings, event log, and result cards for one sample."""
        self.overall_banner.config(text="Test running…", fg=TEXT_MUTED, bg=BG_CARD)
        self.sequence_timeline.update_elapsed_time(sample.elapsed)
        self.elapsed_clock_label.config(text=f"{sample.elapsed:.1f} / {self.active_run_duration:g} s")
        self.stage_title_label.config(text=STAGE_DESCRIPTIONS.get(sample.expected, sample.expected))
        self.footer_status_label.config(text=f"Logging to {self.latest_csv_path}")

        if sample.q and not sample.q.startswith("?"):
            has_fault = sample.state == "FAULT"
            relay_names = ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8")
            for idx, relay_name in enumerate(relay_names):
                if idx < len(sample.q) and relay_name in self.relay_indicators:
                    self.relay_indicators[relay_name].set_energized(sample.q[idx] == "1", has_fault)

        status_color = {
            "PASS": COLOR_PASS,
            "FAIL": COLOR_FAIL,
            "COMM_ERROR": COLOR_FAIL,
            "SETTLING": COLOR_WARN,
            "SWITCHING": COLOR_WARN,
        }.get(sample.result, TEXT_MUTED)

        for key, text in (
            ("V", f"{sample.volts:.2f}"),
            ("I", f"{sample.amps:.3f}"),
            ("P", f"{sample.watts:.1f}"),
        ):
            self.live_value_labels[key].config(text=text, fg=status_color)
        self.sample_status_label.config(text=f"{sample.result}  ·  {sample.note}", fg=status_color)

        if sample.state != self.last_logged_stage and sample.state != "?":
            self._append_event_log(f"{sample.elapsed:5.1f} s   Stage → {sample.state}  (Q={sample.q})", TEXT_PRIMARY)
            self.last_logged_stage = sample.state

        if sample.result in ("FAIL", "COMM_ERROR"):
            self._append_event_log(f"{sample.elapsed:5.1f} s   {sample.result}: {sample.note}", COLOR_FAIL)

        if sample.result in ("PASS", "FAIL") and sample.state in self.result_cards:
            counts = self.sample_counts[sample.state]
            counts[0] += 1
            counts[1] += int(sample.result == "FAIL")
            self.result_cards[sample.state].show_live_progress(*counts)

    def _append_event_log(self, message: str, text_color: str):
        """Add a coloured line to the event log and scroll to it."""
        self.event_log_box.insert("end", message)
        self.event_log_box.itemconfig("end", fg=text_color)
        self.event_log_box.see("end")

    def _on_test_completed(self, summary):
        """Show the final verdicts on each card and the overall PASS/FAIL banner."""
        self._set_controls_running(False)
        for test_name, stage_result in summary.tests.items():
            if test_name in self.result_cards:
                self.result_cards[test_name].show_final_verdict(stage_result)

        all_passed = summary.overall == "PASS"
        notes = []
        if summary.faults:
            notes.append(f"{summary.faults} sequence/interlock faults")
        if summary.comm_errors:
            notes.append(f"{summary.comm_errors} comm errors")
        if summary.aborted:
            notes.append(summary.aborted.lower())

        banner_text = ("OVERALL PASS" if all_passed else "OVERALL FAIL") + (
            f"   ·   {', '.join(notes)}" if notes else ""
        )
        self.overall_banner.config(
            text=banner_text,
            fg="white",
            bg=COLOR_PASS if all_passed else COLOR_FAIL,
        )
        self.footer_status_label.config(text=f"Saved {summary.csv_path}")

    def _on_test_error(self, error_message: str):
        """Show a failure banner and an error dialog when the test could not run."""
        self._set_controls_running(False)
        self.overall_banner.config(text="Could not run test", fg="white", bg=COLOR_FAIL)
        self.footer_status_label.config(text=error_message)
        if not self.is_closing:
            messagebox.showerror("Test error", error_message)


if __name__ == "__main__":
    ChargingTestApp().mainloop()
