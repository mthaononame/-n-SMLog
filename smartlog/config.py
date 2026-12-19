# -*- coding: utf-8 -*-
"""Cấu hình dùng chung. Giá trị mặc định có thể đổi bằng biến môi trường, không cần sửa mã nguồn.

SMARTLOG_OSRM_URL   máy chủ OSRM (mặc định máy chủ công cộng của Project OSRM; doanh nghiệp nên tự dựng máy chủ)
SMARTLOG_LOG_LEVEL  mức ghi nhật ký: DEBUG, INFO (mặc định), WARNING, ERROR
"""
import os

from build_travel_matrix import DEFAULT_OSRM_URL as _PUBLIC_OSRM   # TV4

OSRM_URL: str = os.environ.get("SMARTLOG_OSRM_URL", "").strip() or _PUBLIC_OSRM
LOG_LEVEL: str = os.environ.get("SMARTLOG_LOG_LEVEL", "INFO").strip().upper() or "INFO"
