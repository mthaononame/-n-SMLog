# -*- coding: utf-8 -*-
"""Nhật ký ứng dụng: ghi vào logs/smartlog.log (xoay vòng 1 MB x 3 tệp) để tra lỗi khi người dùng báo."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from .config import LOG_LEVEL

FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(folder: Optional[Path] = None) -> Optional[Path]:
    """Gắn bộ ghi tệp cho logger 'smartlog'. Trả về đường dẫn tệp nhật ký (None nếu không ghi được)."""
    from . import app_root

    logger = logging.getLogger("smartlog")
    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
    folder = folder or app_root() / "logs"
    path = folder / "smartlog.log"
    if any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        return path
    try:
        folder.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    except OSError:
        return None
    h.setFormatter(logging.Formatter(FORMAT))
    logger.addHandler(h)
    return path
