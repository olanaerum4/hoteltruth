"""Blind sammenligning av LLM-leverandører på ekte transkripsjoner.

Kjører samme valg av øyeblikk med flere modeller og lager en HTML-rapport der
modellene heter «Modell A/B/C» i tilfeldig rekkefølge per video. Du gir hvert
klipp en karakter, og først når du trykker «Vis fasit» ser du hvilken modell som
var hvem, sammen med snittkarakter, kostnad og tid.

    uv run python -m core.llm.compare data/storage/jobs/*/transcript.json \\
        --backends anthropic openai gemini --out compare-report

En backend kan få egen modell: `anthropic:claude-sonnet-5-5`.
"""

from __future__ import annotations

import argparse
import html
import json
import random
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.config import Settings
from core.errors import KlippError
from core.llm.budget import LLMBudget
from core.llm.client import LLMClient, build_client
from core.llm.pricing import cost_usd
from core.llm.select import select_moments
from core.transcribe.base import Transcript

_MODEL_FIELD = {
    "anthropic": "anthropic_model",
    "openai": "openai_model",
    "gemini": "gemini_model",
}


@dataclass
class Run:
    backend: str
    model: str
    video: str
    clips: list[dict[str, Any]] = field(default_factory=list)
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    cost_usd: float | None = None
    error: str | None = None


def parse_backend(spec: str, settings: Settings) -> tuple[str, Settings]:
    """`openai` eller `openai:gpt-6-luna` → (navn, innstillinger med riktig modell)."""
    backend, _, model = spec.partition(":")
    if backend not in (*_MODEL_FIELD, "fake"):
        raise ValueError(f"ukjent backend: {backend}")
    if model:
        settings = settings.model_copy(update={_MODEL_FIELD[backend]: model})
    return backend, settings


def model_name(backend: str, settings: Settings) -> str:
    return "fake" if backend == "fake" else str(getattr(settings, _MODEL_FIELD[backend]))


def clip_text(transcript: Transcript, start: float, end: float) -> str:
    return " ".join(
        w.text.strip() for w in transcript.words if w.start >= start - 0.01 and w.end <= end + 0.01
    )


def run_one(
    transcript: Transcript,
    *,
    video: str,
    backend: str,
    settings: Settings,
    client_factory: Callable[[Settings, str], LLMClient] = build_client,
) -> Run:
    model = model_name(backend, settings)
    run = Run(backend=backend, model=model, video=video)
    budget = LLMBudget(
        max_calls=settings.llm_max_calls_per_job, max_tokens=settings.llm_max_tokens_per_job
    )
    t0 = time.monotonic()
    try:
        moments = select_moments(
            transcript,
            client_factory(settings, backend),
            budget,
            count=settings.clip_count,
            min_seconds=settings.clip_min_seconds,
            max_seconds=settings.clip_max_seconds,
            max_revisions=settings.llm_max_revisions,
            max_output_tokens=settings.llm_max_output_tokens,
            chunk_seconds=settings.llm_chunk_seconds,
            overlap_seconds=settings.llm_chunk_overlap_seconds,
        )
        run.clips = [
            {**m.to_dict(), "text": clip_text(transcript, m.start, m.end)} for m in moments
        ]
    except KlippError as exc:
        run.error = str(exc)
    run.seconds = round(time.monotonic() - t0, 2)
    run.calls = budget.calls
    run.input_tokens = budget.input_tokens
    run.output_tokens = budget.output_tokens
    run.cost_usd = cost_usd(model, budget.input_tokens, budget.output_tokens)
    return run


def compare(
    videos: Sequence[tuple[str, Transcript]],
    specs: Sequence[str],
    settings: Settings,
    *,
    client_factory: Callable[[Settings, str], LLMClient] = build_client,
) -> list[Run]:
    runs: list[Run] = []
    for spec in specs:
        backend, s = parse_backend(spec, settings)
        for name, transcript in videos:
            runs.append(
                run_one(
                    transcript,
                    video=name,
                    backend=backend,
                    settings=s,
                    client_factory=client_factory,
                )
            )
    return runs


def _fmt_time(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def render_report(runs: Sequence[Run], *, seed: int | None = None) -> tuple[str, dict[str, Any]]:
    """Lager blind HTML-rapport og fasit. Fasiten ligger også kodet i HTML-en (for «Vis fasit»)."""
    rng = random.Random(seed)  # noqa: S311 - stokking, ikke kryptografi
    videos: dict[str, list[Run]] = {}
    for r in runs:
        videos.setdefault(r.video, []).append(r)
    key: dict[str, dict[str, str]] = {}
    sections: list[str] = []
    for vi, (video, vruns) in enumerate(videos.items()):
        order = list(vruns)
        rng.shuffle(order)
        key[video] = {}
        cols: list[str] = []
        for i, r in enumerate(order):
            label = chr(ord("A") + i)
            key[video][label] = f"{r.backend}:{r.model}"
            items: list[str] = []
            for ci, c in enumerate(r.clips):
                rid = f"v{vi}-{label}-{ci}"
                stars = "".join(
                    f'<label><input type="radio" name="{rid}" value="{n}" data-video="{vi}" '
                    f'data-label="{label}">{n}</label>'
                    for n in range(1, 6)
                )
                items.append(
                    f'<li class="clip"><div class="meta">{_fmt_time(c["start"])}–'
                    f"{_fmt_time(c['end'])} · {c['end'] - c['start']:.0f} s</div>"
                    f"<h4>{html.escape(c['title'])}</h4>"
                    f'<p class="hook">Hook: {html.escape(c["hook"])}</p>'
                    f"<details><summary>Hele teksten</summary><p>{html.escape(c['text'])}</p></details>"
                    f'<div class="rate" role="radiogroup" aria-label="Karakter">{stars}</div></li>'
                )
            body = (
                f'<p class="err">Feilet: {html.escape(r.error)}</p>'
                if r.error
                else ("<ol>" + "".join(items) + "</ol>" if items else "<p>Ingen klipp.</p>")
            )
            cols.append(
                f'<section class="col"><h3>Modell {label} '
                f'<span class="reveal" hidden data-video="{vi}" data-label="{label}"></span></h3>'
                f'<p class="stats reveal-stats" hidden>{r.calls} kall · '
                f"{r.input_tokens:,} inn / {r.output_tokens:,} ut tokens · {r.seconds:.1f} s · "
                f"{f'${r.cost_usd:.4f}' if r.cost_usd is not None else 'ukjent pris'}</p>"
                f"{body}</section>"
            )
        sections.append(
            f'<article><h2>{html.escape(video)}</h2><div class="cols">{"".join(cols)}</div></article>'
        )
    key_by_index = {str(i): key[v] for i, v in enumerate(videos)}
    doc = _TEMPLATE.replace("{{SECTIONS}}", "".join(sections)).replace(
        "{{KEY}}", html.escape(json.dumps(key_by_index), quote=True)
    )
    return doc, key


_TEMPLATE = """<!doctype html>
<html lang="nb"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Blind modelltest</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;margin:0;padding:24px;background:#f6f6fb;color:#1b1b2f}
h1{margin:0 0 4px}.lead{color:#555;margin:0 0 24px}
article{background:#fff;border-radius:12px;padding:16px 20px;margin-bottom:24px;box-shadow:0 1px 3px #0001}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}
.col{border:1px solid #e4e4ef;border-radius:10px;padding:12px}
.col h3{margin:0 0 6px}.clip{margin-bottom:14px}.clip h4{margin:2px 0}
.meta{font-size:13px;color:#666}.hook{margin:2px 0;color:#333}.err{color:#b00020}
.rate label{margin-right:8px;font-size:14px}.stats{font-size:13px;color:#4b2ee0}
.reveal{font-weight:400;color:#4b2ee0;font-size:14px}
button{font:inherit;background:#4b2ee0;color:#fff;border:0;border-radius:8px;padding:10px 16px;cursor:pointer}
table{border-collapse:collapse;margin-top:12px}td,th{padding:6px 12px;border-bottom:1px solid #ddd;text-align:left}
</style></head><body>
<h1>Blind modelltest</h1>
<p class="lead">Gi hvert klipp 1–5 (5 = ville postet det med en gang). Modellene er stokket per video.
Trykk «Vis fasit» når du er ferdig. Karakterene lagres i nettleseren.</p>
{{SECTIONS}}
<button id="reveal">Vis fasit</button>
<div id="summary"></div>
<script>
const KEY = JSON.parse(document.body.dataset.key || "{}");
const store = "blind-test:" + location.pathname;
const saved = JSON.parse(localStorage.getItem(store) || "{}");
document.querySelectorAll(".rate input").forEach((el) => {
  if (saved[el.name] === el.value) el.checked = true;
  el.addEventListener("change", () => { saved[el.name] = el.value; localStorage.setItem(store, JSON.stringify(saved)); });
});
document.getElementById("reveal").addEventListener("click", () => {
  const scores = {};
  document.querySelectorAll(".reveal").forEach((el) => { el.textContent = "= " + KEY[el.dataset.video][el.dataset.label]; el.hidden = false; });
  document.querySelectorAll(".reveal-stats").forEach((el) => { el.hidden = false; });
  document.querySelectorAll(".rate input:checked").forEach((el) => {
    const m = KEY[el.dataset.video][el.dataset.label];
    (scores[m] = scores[m] || []).push(Number(el.value));
  });
  const rows = Object.entries(scores).map(([m, s]) => [m, s.reduce((a, b) => a + b, 0) / s.length, s.length])
    .sort((a, b) => b[1] - a[1]);
  document.getElementById("summary").innerHTML = rows.length
    ? "<table><tr><th>Modell</th><th>Snitt</th><th>Antall vurdert</th></tr>" +
      rows.map(([m, avg, n]) => `<tr><td>${m}</td><td>${avg.toFixed(2)}</td><td>${n}</td></tr>`).join("") + "</table>"
    : "<p>Ingen karakterer gitt ennå.</p>";
});
</script>
</body></html>
"""
# Fasiten legges på <body data-key="...">, så den ikke synes i teksten før man trykker.
_TEMPLATE = _TEMPLATE.replace("<body>", '<body data-key="{{KEY}}">', 1)


def write_report(runs: Sequence[Run], out_dir: Path, *, seed: int | None = None) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc, key = render_report(runs, seed=seed)
    (out_dir / "report.html").write_text(doc, encoding="utf-8")
    (out_dir / "key.json").write_text(json.dumps(key, indent=2), encoding="utf-8")
    (out_dir / "results.json").write_text(
        json.dumps([r.__dict__ for r in runs], indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return out_dir / "report.html"


def summary_lines(runs: Sequence[Run]) -> list[str]:
    by_model: dict[str, list[Run]] = {}
    for r in runs:
        by_model.setdefault(f"{r.backend}:{r.model}", []).append(r)
    lines = []
    for m, rs in by_model.items():
        costs = [r.cost_usd for r in rs if r.cost_usd is not None]
        failed = sum(1 for r in rs if r.error)
        cost = f"${sum(costs):.4f}" if costs else "ukjent pris"
        lines.append(
            f"{m}: {len(rs)} videoer, {failed} feilet, {sum(r.calls for r in rs)} kall, "
            f"{sum(r.seconds for r in rs):.1f} s, {cost}"
        )
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("transcripts", nargs="+", type=Path, help="transcript.json-filer")
    ap.add_argument(
        "--backends",
        nargs="+",
        default=["anthropic", "openai", "gemini"],
        help="f.eks. anthropic openai:gpt-6-luna gemini",
    )
    ap.add_argument("--out", type=Path, default=Path("compare-report"))
    ap.add_argument("--seed", type=int, default=None, help="fast stokking (reproduserbar)")
    args = ap.parse_args(argv)

    settings = Settings()
    videos = [(p.parent.name or p.stem, Transcript.load(p)) for p in args.transcripts]
    runs = compare(videos, args.backends, settings)
    report = write_report(runs, args.out, seed=args.seed)
    for line in summary_lines(runs):
        print(line)
    print(f"Rapport: {report}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
