"""用真的 Groq API 跑一次（情境 2）。沒有 GROQ_API_KEY 時自動略過，不會在 CI 失敗。

執行：GROQ_API_KEY=... python -m pytest tests/test_groq_live.py -s
（或把 key 放在專案根目錄的 .env，這個檔案已被 .gitignore 排除）
"""
import os
from pathlib import Path

import pytest

from core import pipeline

ROOT = Path(__file__).resolve().parent.parent


def _key():
    if os.environ.get("GROQ_API_KEY"):
        return os.environ["GROQ_API_KEY"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("GROQ_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"')
    return None


@pytest.mark.skipif(not _key(), reason="沒有 GROQ_API_KEY")
def test_groq_live_example():
    cfg, df = pipeline.load_example(ROOT / "examples/airbnb_nyc/config_revenue.yaml")
    a = pipeline.analyze(df, cfg)
    d = pipeline.write_copy(a, keys={"groq": _key()}, engine="groq")
    assert d.engine == "groq", d.note
    r = pipeline.run_audit(a, d)
    print("\n".join(f"{k}: {v}" for k, v in d.to_dict().items()))
    print(f"稽核：✅ {r.count('ok')} ⚠️ {r.count('whitelist')} 🔴 {r.missing}",
          [(i.field, i.raw) for i in r.items if i.status == "missing"])
