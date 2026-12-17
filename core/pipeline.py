"""把各模組串成完整流程；CLI 與網頁共用。核心不依賴 streamlit。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd

from . import auditor, config_io, exporter
from .charts import chart_png
from .copywriter import base as copywriter
from .data_loader import read_csv
from .facts import ChartData, compute_facts
from .models import AuditReport, CopyDraft, DataFacts, ProjectConfig
from .render.mpl_page import PageContext, RenderResult, render_all, render_page
from .validator import ValidationResult, validate


@dataclass
class Analysis:
    cfg: ProjectConfig
    df_raw: pd.DataFrame
    validation: ValidationResult
    facts: Optional[DataFacts] = None
    charts: dict[str, ChartData] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.validation.ok


def analyze(df: pd.DataFrame, cfg: ProjectConfig) -> Analysis:
    """步驟 3–5：資料檢查 → 統計摘要 → 圖表資料。檢查有錯誤時停止。"""
    v = validate(df, cfg)
    a = Analysis(cfg=cfg, df_raw=df, validation=v)
    if v.ok:
        a.facts, a.charts = compute_facts(df, v.filtered, cfg)
        for cd in a.charts.values():
            for note in cd.notes:
                if note not in v.warnings:
                    v.warnings.append(note)
    return a


def write_copy(a: Analysis, keys: Optional[dict] = None, engine: Optional[str] = None,
               models: Optional[dict] = None) -> CopyDraft:
    """keys 例：{"groq": "...", "gemini": None}；沒有 key 就用範本。"""
    return copywriter.generate(a.facts, a.cfg, keys=keys, engine=engine, models=models)


def run_audit(a: Analysis, draft: CopyDraft, comments: Optional[dict[int, str]] = None) -> AuditReport:
    return auditor.audit(draft, a.facts, a.cfg, comments)


def page_context(a: Analysis, draft: CopyDraft) -> PageContext:
    return PageContext(cfg=a.cfg, draft=draft, key_value=a.facts.key_value if a.facts else None, charts=a.charts)


def render(a: Analysis, draft: CopyDraft, page: Optional[int] = None) -> dict[int, RenderResult]:
    ctx = page_context(a, draft)
    if page:
        return {page: render_page(page, ctx)}
    return render_all(ctx)


def raw_charts(a: Analysis) -> dict[str, bytes]:
    return {f"{w}_chart": chart_png(cd, w, title=True) for w, cd in a.charts.items()}


def package(a: Analysis, draft: CopyDraft, report: AuditReport, slides: dict[int, bytes],
            include_charts: bool = True) -> tuple[str, bytes]:
    md = auditor.to_markdown(report, a.cfg, draft.engine)
    data = exporter.build_zip(slides, draft.caption, md, config_io.to_yaml(a.cfg),
                              raw_charts(a) if include_charts else None)
    return exporter.zip_filename(a.cfg.topic), data


def load_example(config_path: str | Path) -> tuple[ProjectConfig, pd.DataFrame]:
    """讀 config.yaml，CSV 以設定檔所在資料夾為基準。"""
    config_path = Path(config_path)
    cfg = config_io.load(config_path)
    df, _ = read_csv(config_path.parent / cfg.data.file, cfg.data.encoding)
    return cfg, df
