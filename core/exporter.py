"""在記憶體中打包 ZIP（不落地暫存檔）。"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import date
from typing import Optional

from .render.mpl_page import PAGE_NAMES

BAD_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def zip_filename(topic: str, when: Optional[date] = None) -> str:
    when = when or date.today()
    safe = BAD_CHARS.sub("_", topic.strip()) or "carousel"
    return f"{safe}_{when:%Y%m%d}.zip"


def build_zip(slides: dict[int, bytes], caption: str, audit_md: str, config_yaml: str,
              charts: Optional[dict[str, bytes]] = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, png in sorted(slides.items()):
            z.writestr(f"slides/{PAGE_NAMES[n]}.png", png)
        z.writestr("caption.txt", caption)
        z.writestr("audit_report.md", audit_md)
        z.writestr("config.yaml", config_yaml)
        for name, png in (charts or {}).items():
            z.writestr(f"charts/{name}.png", png)
    return buf.getvalue()
