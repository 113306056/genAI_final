"""命令列版本：python cli.py examples/airbnb_nyc/config_revenue.yaml

不開網頁、直接用 YAML + CSV 產出完整 ZIP（6 張 PNG + caption + 稽核報告 + 設定檔）。
API Key 從環境變數 GROQ_API_KEY / GEMINI_API_KEY 讀取（也會讀專案根目錄的 .env）；沒有就用範本。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from core import auditor, pipeline


def load_dotenv(path: Path) -> None:
    """讀 .env（KEY=VALUE），不覆蓋已存在的環境變數；不需要額外套件。"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="數據看生活：半自動化數據分析產圖系統（CLI）")
    ap.add_argument("config", help="config.yaml 路徑（CSV 放在同一個資料夾）")
    ap.add_argument("--out", default="outputs", help="輸出資料夾（預設 outputs/）")
    ap.add_argument("--engine", choices=["auto", "groq", "gemini", "template"], help="覆寫設定檔的文案引擎")
    ap.add_argument("--stage", choices=["charts", "copy", "all"], default="all",
                    help="charts：只出兩張圖；copy：圖 + 文案 JSON + 稽核報告；all：完整 ZIP")
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cfg, df = pipeline.load_example(args.config)
    a = pipeline.analyze(df, cfg)
    for w in a.validation.warnings:
        print(f"[警告] {w}")
    if not a.ok:
        for e in a.validation.errors:
            print(f"[錯誤] {e}", file=sys.stderr)
        return 1

    for name, png in pipeline.raw_charts(a).items():
        (out / f"{name}.png").write_bytes(png)
    print(f"圖表已輸出到 {out}/")
    if args.stage == "charts":
        return 0

    load_dotenv(Path(__file__).with_name(".env"))
    keys = {"groq": os.environ.get("GROQ_API_KEY"), "gemini": os.environ.get("GEMINI_API_KEY")}
    models = {"groq": os.environ.get("GROQ_MODEL"), "gemini": os.environ.get("GEMINI_MODEL")}
    draft = pipeline.write_copy(a, keys=keys, engine=args.engine, models=models)
    print(f"文案引擎：{draft.engine}（{draft.note}）")
    report = pipeline.run_audit(a, draft)
    (out / "copy.json").write_text(json.dumps(draft.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "audit_report.md").write_text(auditor.to_markdown(report, cfg, draft.engine), encoding="utf-8")
    print(f"稽核：✅ {report.count('ok')}　⚠️ {report.count('whitelist')}　🔴 {report.missing}")
    if args.stage == "copy":
        return 0

    results = pipeline.render(a, draft)
    for r in results.values():
        for w in r.warnings:
            print(f"[排版] {w}")
    name, data = pipeline.package(a, draft, report, {n: r.png for n, r in results.items()})
    (out / name).write_bytes(data)
    print(f"完成：{out / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
