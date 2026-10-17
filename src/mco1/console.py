import itertools
import os
import sys
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import TextIO

INDENT = "  "
CLEAR_LINE = "\r\033[K"
SPINNER_INTERVAL_SECONDS = 0.08
LINK_LABEL_WIDTH = 10
STYLE_CODES = {
    "bold": "1",
    "dim": "2",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "cyan": "36",
}
UNICODE_SYMBOLS = {
    "ok": "✓",
    "warn": "!",
    "fail": "✗",
    "arrow": "➜",
    "frames": "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏",
}
ASCII_SYMBOLS = {
    "ok": "+",
    "warn": "!",
    "fail": "x",
    "arrow": ">",
    "frames": "-\\|/",
}
OUTCOME_STYLES = {"ok": "green", "warn": "yellow", "fail": "red"}

_lock = threading.RLock()
_spinner: "Spinner | None" = None


def is_interactive(stream: TextIO) -> bool:
    return stream.isatty()


def uses_color(stream: TextIO) -> bool:
    return is_interactive(stream) and "NO_COLOR" not in os.environ


def symbols(stream: TextIO) -> dict[str, str]:
    encoding = (getattr(stream, "encoding", None) or "").lower()
    return UNICODE_SYMBOLS if encoding.startswith("utf") else ASCII_SYMBOLS


def styled(text: str, *styles: str, stream: TextIO | None = None) -> str:
    target = stream or sys.stdout
    if not styles or not uses_color(target):
        return text
    codes = ";".join(STYLE_CODES[style] for style in styles)
    return f"\033[{codes}m{text}\033[0m"


def emit(text: str = "", stream: TextIO | None = None) -> None:
    target = stream or sys.stdout
    with _lock:
        if _spinner is not None and target is sys.stdout and is_interactive(target):
            target.write(CLEAR_LINE)
        print(text, file=target, flush=True)


def format_seconds(seconds: float) -> str:
    if seconds < 1:
        return f"{seconds * 1000:.0f} ms"
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, remainder = divmod(round(seconds), 60)
    return f"{minutes} min {remainder} s"


def line(outcome: str, text: str, seconds: float | None = None) -> str:
    mark = styled(symbols(sys.stdout)[outcome], OUTCOME_STYLES[outcome])
    if seconds is None:
        return f"{INDENT}{mark} {text}"
    return f"{INDENT}{mark} {text}  {styled(format_seconds(seconds), 'dim')}"


def banner(name: str, subtitle: str = "") -> None:
    title = styled(name, "bold", "cyan")
    emit(f"\n{INDENT}{title}  {styled(subtitle, 'dim')}\n")


def info(text: str) -> None:
    emit(f"{INDENT}{text}")


def detail(text: str) -> None:
    emit(f"{INDENT}{INDENT}{styled(text, 'dim')}")


def success(text: str, seconds: float | None = None) -> None:
    emit(line("ok", text, seconds))


def warning(text: str) -> None:
    emit(line("warn", text))


def failure(text: str, stream: TextIO | None = None) -> None:
    emit(line("fail", text), stream or sys.stderr)


def link(label: str, url: str) -> None:
    arrow = styled(symbols(sys.stdout)["arrow"], "green")
    name = styled(f"{label}:".ljust(LINK_LABEL_WIDTH), "bold")
    emit(f"{INDENT}{arrow}  {name}{styled(url, 'cyan')}")


def hint(text: str) -> None:
    emit(f"{INDENT}{styled(text, 'dim')}")


class Spinner:
    def __init__(self, label: str) -> None:
        self.label = label
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.spin, daemon=True)

    def spin(self) -> None:
        frames = itertools.cycle(symbols(sys.stdout)["frames"])
        while not self.stopped.wait(SPINNER_INTERVAL_SECONDS):
            with _lock:
                frame = styled(next(frames), "cyan")
                sys.stdout.write(f"{CLEAR_LINE}{INDENT}{frame} {self.label}")
                sys.stdout.flush()

    def start(self) -> None:
        if is_interactive(sys.stdout):
            self.thread.start()

    def stop(self) -> None:
        self.stopped.set()
        if self.thread.is_alive():
            self.thread.join()
        with _lock:
            if is_interactive(sys.stdout):
                sys.stdout.write(CLEAR_LINE)


@contextmanager
def task(label: str) -> Generator[None]:
    global _spinner
    if _spinner is not None:
        yield
        return
    spinner = Spinner(label)
    _spinner = spinner
    started = time.perf_counter()
    outcome = "fail"
    spinner.start()
    try:
        yield
        outcome = "ok"
    finally:
        spinner.stop()
        _spinner = None
        emit(line(outcome, label, time.perf_counter() - started))


def run_cli(title: str, subtitle: str, work: Callable[[], None], done: str) -> int:
    banner(title, subtitle)
    started = time.perf_counter()
    try:
        work()
    except ValueError as error:
        failure(str(error))
        return 1
    success(done, time.perf_counter() - started)
    return 0
