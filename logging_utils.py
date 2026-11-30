"""
Centralized rotating file logging and uncaught exception hooks for Yamli Everywhere.
Ensures runtime diagnostics are preserved even when packaged with --noconsole.
"""

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import threading

LOG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "YamliEverywhere"
LOG_FILE = LOG_DIR / "yamli.log"

_init_lock = threading.Lock()
_configured = False
_hooks_installed = False


def _configure_root_logger() -> logging.Logger:
    global _configured
    root_logger = logging.getLogger("yamli")
    if _configured:
        return root_logger

    with _init_lock:
        if _configured:
            return root_logger
        root_logger.setLevel(logging.INFO)
        root_logger.propagate = False
        if not any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
            try:
                LOG_DIR.mkdir(parents=True, exist_ok=True)
                handler = RotatingFileHandler(
                    LOG_FILE,
                    maxBytes=1_000_000,
                    backupCount=2,
                    encoding="utf-8",
                    delay=True,
                )
                handler.setFormatter(
                    logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
                )
                root_logger.addHandler(handler)
            except Exception:
                root_logger.addHandler(logging.NullHandler())
        _configured = True
    return root_logger


def get_logger(name: str) -> logging.Logger:
    """Returns a child logger under the 'yamli' rotating file logger."""
    _configure_root_logger()
    short = name.replace("yamli.", "")
    return logging.getLogger(f"yamli.{short}")


def install_exception_hooks() -> None:
    """Captures uncaught main-thread and worker-thread exceptions to the log file."""
    global _hooks_installed
    if _hooks_installed:
        return
    logger = get_logger("crash")

    def _sys_hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))

    def _thread_hook(args):
        logger.critical(
            "Uncaught exception in thread %s",
            getattr(args.thread, "name", "unknown"),
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    sys.excepthook = _sys_hook
    if hasattr(threading, "excepthook"):
        threading.excepthook = _thread_hook
    _hooks_installed = True
