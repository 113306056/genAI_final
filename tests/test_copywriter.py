import json
from types import SimpleNamespace

from core import theme
from core.auditor import audit
from core.copywriter import base
from core.copywriter.gemini import GeminiCopywriter
from core.copywriter.template import TemplateCopywriter
from core.facts import compute_facts


def test_template_passes_audit(example):
    name, cfg, df = example
    from core import pipeline

    a = pipeline.analyze(df, cfg)
    d = TemplateCopywriter().generate(a.facts, a.cfg)
    r = audit(d, a.facts, a.cfg)
    assert r.missing == 0, [(i.field, i.raw) for i in r.items if i.status == "missing"]


def test_template_limits(example):
    name, cfg, df = example
    from core import pipeline

    a = pipeline.analyze(df, cfg)
    d = TemplateCopywriter().generate(a.facts, a.cfg)
    assert len(d.cover_sub) <= theme.LIMITS["cover_sub"]
    assert len(d.context) <= theme.LIMITS["context"]
    assert len(d.main_insight) <= theme.LIMITS["main_insight"]
    assert len(d.compare_insight) <= theme.LIMITS["compare_insight"]
    assert all(len(t) <= theme.LIMITS["takeaway"] for t in d.takeaways if t not in cfg.takeaway)
    assert len(d.caption) <= theme.LIMITS["caption"]


def test_template_seed_reproducible(small_df, small_cfg):
    f, _ = compute_facts(small_df, small_df, small_cfg)
    assert TemplateCopywriter().generate(f, small_cfg) == TemplateCopywriter().generate(f, small_cfg)


class FakeModels:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def generate_content(self, **kw):
        self.calls += 1
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(text=r)


def _client(responses):
    return SimpleNamespace(models=FakeModels(responses))


GOOD = json.dumps({
    "cover_sub": "用數據看測試", "context": "價格中位數 90 元。", "main_insight": "最低 70 元。",
    "compare_insight": "B 比 A 高。", "takeaways": ["先看低點"], "method": "測試方法",
}, ensure_ascii=False)


def test_gemini_parses_json(small_df, small_cfg):
    f, _ = compute_facts(small_df, small_df, small_cfg)
    client = _client([GOOD])
    d = GeminiCopywriter("fake", client=client).generate(f, small_cfg)
    assert d.engine == "gemini" and d.main_insight == "最低 70 元。" and d.cover_title == small_cfg.hook
    assert client.models.calls == 1
    assert "#" in d.caption


def test_gemini_retry_then_success(small_df, small_cfg):
    f, _ = compute_facts(small_df, small_df, small_cfg)
    client = _client([TimeoutError("timed out"), GOOD])
    d = GeminiCopywriter("fake", client=client).generate(f, small_cfg)
    assert d.engine == "gemini" and client.models.calls == 2


def test_gemini_timeout_falls_back(monkeypatch, small_df, small_cfg):
    f, _ = compute_facts(small_df, small_df, small_cfg)
    client = _client([TimeoutError("timed out"), TimeoutError("timed out")])
    orig = GeminiCopywriter.__init__

    def patched(self, api_key, model=None, client_=None):
        orig(self, api_key, model=model, client=client)

    monkeypatch.setattr(GeminiCopywriter, "__init__", patched)
    d = base.generate(f, small_cfg, keys={"gemini": "fake"}, engine="auto")
    assert d.engine == "template" and "逾時" in d.note


def test_bad_key_falls_back(monkeypatch, small_df, small_cfg):
    f, _ = compute_facts(small_df, small_df, small_cfg)
    client = _client([Exception("400 API key not valid"), Exception("400 API key not valid")])
    orig = GeminiCopywriter.__init__
    monkeypatch.setattr(GeminiCopywriter, "__init__",
                        lambda self, api_key, model=None: orig(self, api_key, model=model, client=client))
    d = base.generate(f, small_cfg, keys={"gemini": "wrong"}, engine="gemini")
    assert d.engine == "template" and "API Key 無效" in d.note


def test_engine_choice():
    assert base.choose_engine("template", {"groq": "k"})[0] == "template"
    assert base.choose_engine("auto", {"groq": "k", "gemini": "g"})[0] == "groq"
    assert base.choose_engine("auto", {"gemini": "g"})[0] == "gemini"
    assert base.choose_engine("auto", {})[0] == "template"
    assert base.choose_engine("gemini", {"groq": "k"})[0] == "template"
    assert base.choose_engine("groq", {"groq": "k"})[0] == "groq"


def test_prompt_forbids_other_numbers(small_df, small_cfg):
    from core.copywriter.prompt import build_prompt

    f, _ = compute_facts(small_df, small_df, small_cfg)
    p = build_prompt(f, small_cfg)
    assert "只能使用「可用數字清單」" in p and "嚴禁自行推算" in p


class FakeGroqCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=r))])


def test_groq_parses_json_with_strict_schema(small_df, small_cfg):
    from core.copywriter.groq import GroqCopywriter

    f, _ = compute_facts(small_df, small_df, small_cfg)
    comp = FakeGroqCompletions([GOOD])
    client = SimpleNamespace(chat=SimpleNamespace(completions=comp))
    d = GroqCopywriter("fake", client=client).generate(f, small_cfg)
    assert d.engine == "groq" and d.main_insight == "最低 70 元。"
    rf = comp.calls[0]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["schema"]["additionalProperties"] is False


def test_groq_rate_limit_falls_back(monkeypatch, small_df, small_cfg):
    from core.copywriter.groq import GroqCopywriter

    f, _ = compute_facts(small_df, small_df, small_cfg)
    comp = FakeGroqCompletions([Exception("Error code: 429 rate limit"), Exception("Error code: 429 rate limit")])
    client = SimpleNamespace(chat=SimpleNamespace(completions=comp))
    orig = GroqCopywriter.__init__
    monkeypatch.setattr(GroqCopywriter, "__init__",
                        lambda self, api_key, model=None: orig(self, api_key, model=model, client=client))
    d = base.generate(f, small_cfg, keys={"groq": "k"}, engine="auto")
    assert d.engine == "template" and "超過免費額度" in d.note


def test_groq_regenerate_single_field(small_df, small_cfg):
    from core.copywriter.groq import GroqCopywriter

    f, _ = compute_facts(small_df, small_df, small_cfg)
    comp = FakeGroqCompletions([GOOD, json.dumps({"main_insight": "新的一句"}, ensure_ascii=False)])
    client = SimpleNamespace(chat=SimpleNamespace(completions=comp))
    g = GroqCopywriter("fake", client=client)
    d = g.regenerate_field("main_insight", g.generate(f, small_cfg), f, small_cfg)
    assert d.main_insight == "新的一句" and d.context == "價格中位數 90 元。"
