import io
import zipfile

from PIL import Image

from core import pipeline
from core.exporter import zip_filename
from core.models import CopyDraft
from core.render.mpl_page import fit


def test_six_pages_size(example):
    _, cfg, df = example
    a = pipeline.analyze(df, cfg)
    d = pipeline.write_copy(a, engine="template")
    res = pipeline.render(a, d)
    assert sorted(res) == [1, 2, 3, 4, 5, 6]
    for r in res.values():
        assert Image.open(io.BytesIO(r.png)).size == (1080, 1350)


def test_long_text_shrinks_and_warns(small_df, small_cfg):
    a = pipeline.analyze(small_df, small_cfg)
    d = CopyDraft(cover_title="測試", context="很長的背景說明" * 40, main_insight="短", compare_insight="短",
                  takeaways=["一"], method="m")
    res = pipeline.render(a, d, page=2)[2]
    assert any("截斷" in w for w in res.warnings)
    lines, px, state = fit("稍微長一點的文字" * 3, 40, 400, 200)
    assert state in ("shrunk", "truncated", "")


def test_zip_contents(small_df, small_cfg):
    a = pipeline.analyze(small_df, small_cfg)
    d = pipeline.write_copy(a, engine="template")
    r = pipeline.run_audit(a, d)
    slides = {n: rr.png for n, rr in pipeline.render(a, d).items()}
    name, data = pipeline.package(a, d, r, slides)
    z = zipfile.ZipFile(io.BytesIO(data))
    names = set(z.namelist())
    assert {"slides/01_cover.png", "slides/06_sources.png", "caption.txt", "audit_report.md", "config.yaml",
            "charts/main_chart.png"} <= names
    assert name.startswith("測試主題_") and name.endswith(".zip")
    blob = b"".join(z.read(n) for n in names if not n.endswith(".png"))
    assert b"GEMINI_API_KEY" not in blob and b"api_key" not in blob.lower()


def test_zip_filename_sanitized():
    from datetime import date

    assert zip_filename('a/b:c?d e', date(2026, 12, 20)) == "a_b_c_d_e_20261220.zip"
