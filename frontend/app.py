import os
import sys
import time
import json
from pathlib import Path

import requests
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px

# Streamlit Cloud may start the app with frontend/ as its working directory.
# Add the repository root so the shared backend package can be imported reliably.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.paired_comparison import paired_model_comparison

st.set_page_config(page_title="LLM Quality Intelligence", page_icon="◈", layout="wide")

API = st.secrets.get("API_URL", os.getenv("API_URL", "http://localhost:8000")).rstrip("/")

# ─────────────────────────────────────────────────────────────────────────────
#  Enhanced visual system: gradients, animations, glass cards, hover effects
# ─────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
:root {
  --ink:#172033; --muted:#6b7280; --line:#e5e9f0; --blue:#3978e8;
  --purple:#8b5cf6; --pink:#ec4899; --teal:#14b8a6; --amber:#f59e0b;
  --green:#10b981; --red:#ef4444; --slate:#64748b;
}

/* ---------- Keyframes ---------- */
@keyframes fadeIn { from{opacity:0} to{opacity:1} }
@keyframes fadeInUp { from{opacity:0; transform:translateY(18px)} to{opacity:1; transform:translateY(0)} }
@keyframes slideInLeft { from{opacity:0; transform:translateX(-18px)} to{opacity:1; transform:translateX(0)} }
@keyframes gradientShift { 0%{background-position:0% 50%} 50%{background-position:100% 50%} 100%{background-position:0% 50%} }
@keyframes pulseDot { 0%,100%{opacity:1; transform:scale(1)} 50%{opacity:.55; transform:scale(1.35)} }
@keyframes shimmer { 0%{background-position:-800px 0} 100%{background-position:800px 0} }
@keyframes floaty { 0%,100%{transform:translateY(0)} 50%{transform:translateY(-4px)} }
@keyframes barFill { from{width:0%} to{width:var(--w)} }

/* ---------- Layout ---------- */
.block-container { padding-top:1.5rem; padding-bottom:3rem; max-width:1500px;
  animation: fadeIn .6s ease-out; }

h1,h2,h3 { letter-spacing:-.035em; color:#172033; animation: fadeInUp .5s ease-out both; }

h1 {
  font-weight: 800 !important;
  background: linear-gradient(120deg,#172033 0%, #3978e8 45%, #8b5cf6 75%, #ec4899 100%);
  background-size: 220% 220%;
  -webkit-background-clip: text; background-clip: text;
  -webkit-text-fill-color: transparent;
  animation: gradientShift 9s ease infinite, fadeInUp .5s ease-out both;
}
h2, h3 { font-weight: 700 !important; }

/* ---------- Metric cards (Streamlit native, restyled) ---------- */
[data-testid="stMetric"] {
  background: linear-gradient(160deg,#ffffff 0%, #f8faff 100%);
  border:1px solid #e5e9f0;
  border-radius:14px;
  padding:16px 18px;
  box-shadow: 0 1px 2px rgba(23,32,51,.03), 0 8px 24px -18px rgba(57,120,232,.35);
  position: relative; overflow: hidden;
  transition: transform .25s ease, box-shadow .25s ease, border-color .25s ease;
  animation: fadeInUp .5s ease-out both;
}
[data-testid="stMetric"]::before {
  content:""; position:absolute; inset:0 0 auto 0; height:3px;
  background: linear-gradient(90deg, var(--blue), var(--purple), var(--pink));
  opacity:.9;
}
[data-testid="stMetric"]:hover {
  transform: translateY(-3px);
  border-color:#cdd9ee;
  box-shadow: 0 12px 32px -18px rgba(57,120,232,.55);
}
[data-testid="stMetricLabel"] { color:#697386; font-size:.82rem; font-weight:600; letter-spacing:.02em; }
[data-testid="stMetricValue"] { color:#172033; font-weight:800; }
[data-testid="stMetricDelta"] { font-size:.78rem; }

/* ---------- Tabs ---------- */
div[data-testid="stTabs"] button { font-weight:600; transition: color .2s ease; }
div[data-testid="stTabs"] button:hover { color: var(--blue); }
div[data-testid="stTabs"] button[aria-selected="true"] {
  color: var(--blue) !important;
}
div[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
  background: linear-gradient(90deg, var(--blue), var(--purple)) !important;
}

/* ---------- Sidebar ---------- */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg,#f7f8fb 0%, #eef2fb 100%);
  border-right:1px solid #e8ebf1;
  animation: slideInLeft .45s ease-out both;
}
section[data-testid="stSidebar"] h2 {
  background: linear-gradient(120deg, #172033, #3978e8);
  -webkit-background-clip: text; background-clip: text;
  -webkit-text-fill-color: transparent;
}

/* ---------- Panels & pills ---------- */
.panel {
  background: linear-gradient(160deg,#ffffff, #fafbff);
  border:1px solid #e5e9f0;
  border-radius:14px; padding:18px 20px; margin-bottom:12px;
  box-shadow: 0 1px 2px rgba(23,32,51,.03), 0 10px 24px -22px rgba(23,32,51,.25);
  transition: transform .25s ease, box-shadow .25s ease;
  animation: fadeInUp .5s ease-out both;
}
.panel:hover { transform: translateY(-2px); box-shadow: 0 14px 32px -22px rgba(23,32,51,.4); }

.eyebrow {
  font-size:.76rem; text-transform:uppercase; letter-spacing:.14em;
  background: linear-gradient(90deg, var(--blue), var(--purple));
  -webkit-background-clip: text; background-clip: text;
  -webkit-text-fill-color: transparent;
  font-weight:800;
  animation: fadeIn .6s ease-out both;
}
.subtle { color:#788294; font-size:.9rem; }

.model-pill {
  display:inline-block;border:1px solid #e5e9f0;border-radius:999px;
  padding:7px 12px;margin:3px 5px 3px 0;font-size:.83rem;
  background: linear-gradient(160deg,#ffffff,#f6f9ff);
  box-shadow: 0 1px 2px rgba(23,32,51,.03);
  transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease;
  animation: fadeInUp .45s ease-out both;
}
.model-pill:hover {
  transform: translateY(-2px) scale(1.02);
  border-color:#cdd9ee;
  box-shadow: 0 6px 18px -12px rgba(57,120,232,.6);
}
.dot {
  display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;
  animation: pulseDot 2.4s ease-in-out infinite;
  box-shadow: 0 0 0 3px rgba(57,120,232,.08);
}

/* ---------- Step cards ---------- */
.step {
  border:1px solid #dfe5ee;border-radius:12px;padding:15px;background:#fff;
  min-height:116px; position:relative; overflow:hidden;
  transition: transform .25s ease, box-shadow .25s ease, border-color .25s ease;
  animation: fadeInUp .5s ease-out both;
}
.step:hover { transform: translateY(-3px); box-shadow: 0 14px 28px -20px rgba(23,32,51,.4); }
.step.active {
  border:2px solid transparent;
  background: linear-gradient(#f5f8ff,#eef4ff) padding-box,
              linear-gradient(120deg, var(--blue), var(--purple), var(--pink)) border-box;
  animation: fadeInUp .5s ease-out both, floaty 4s ease-in-out infinite;
}
.step.active::after {
  content:""; position:absolute; right:-30px; top:-30px; width:110px; height:110px; border-radius:50%;
  background: radial-gradient(circle at 30% 30%, rgba(57,120,232,.18), transparent 70%);
  pointer-events:none;
}

/* ---------- Buttons ---------- */
div.stButton>button[kind="primary"] {
  border-radius:10px;
  background: linear-gradient(120deg, var(--blue), var(--purple));
  border: 0;
  box-shadow: 0 8px 20px -12px rgba(57,120,232,.9);
  transition: transform .2s ease, box-shadow .2s ease, filter .2s ease;
  font-weight: 700;
}
div.stButton>button[kind="primary"]:hover {
  transform: translateY(-1px);
  filter: brightness(1.05);
  box-shadow: 0 12px 26px -12px rgba(57,120,232,1);
}
div.stButton>button { transition: transform .15s ease, box-shadow .15s ease; }
div.stButton>button:hover { transform: translateY(-1px); }

/* ---------- Dataframe / expander polish ---------- */
[data-testid="stDataFrame"], [data-testid="stTable"] {
  border-radius:12px; overflow:hidden; border:1px solid #e5e9f0;
  animation: fadeInUp .45s ease-out both;
}
details[data-testid="stExpander"] {
  border-radius:12px; border:1px solid #e5e9f0; overflow:hidden;
  transition: box-shadow .25s ease, border-color .25s ease;
  animation: fadeInUp .45s ease-out both;
}
details[data-testid="stExpander"]:hover {
  border-color:#cdd9ee;
  box-shadow: 0 12px 30px -24px rgba(57,120,232,.7);
}

/* ---------- Custom score widgets ---------- */
.score-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:12px; margin:6px 0 14px; }
.score-tile {
  position:relative; border:1px solid #e5e9f0; border-radius:14px; padding:14px 16px;
  background: linear-gradient(160deg,#fff,#f8faff);
  overflow:hidden; animation: fadeInUp .5s ease-out both;
  transition: transform .2s ease, box-shadow .2s ease;
}
.score-tile:hover { transform: translateY(-2px); box-shadow: 0 14px 30px -22px rgba(23,32,51,.5); }
.score-tile .lbl { font-size:.72rem; text-transform:uppercase; letter-spacing:.09em; color:#778196; font-weight:800; }
.score-tile .val { font-size:1.55rem; font-weight:800; color:#172033; margin-top:4px; }
.score-tile .bar { height:6px; border-radius:999px; background:#eef2f8; margin-top:10px; overflow:hidden; }
.score-tile .fill { height:100%; border-radius:999px; animation: barFill 1s cubic-bezier(.2,.7,.2,1) both; }
.score-tile .hint { font-size:.78rem; color:#788294; margin-top:6px; }

.badge {
  display:inline-block; padding:3px 9px; border-radius:999px; font-size:.72rem;
  font-weight:800; letter-spacing:.04em;
}
.badge.ok   { background:#e8f7ef; color:#0f7a4f; }
.badge.warn { background:#fff4e0; color:#a56200; }
.badge.bad  { background:#fdecec; color:#b42318; }
.badge.neutral { background:#eef2fb; color:#31406a; }

.hero-strip {
  height:4px; border-radius:999px; margin:6px 0 18px;
  background: linear-gradient(90deg, var(--blue), var(--purple), var(--pink), var(--amber), var(--teal));
  background-size: 300% 100%;
  animation: gradientShift 12s linear infinite;
}
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────────────────────────────────────
def headers():
    token = st.secrets.get("API_ACCESS_TOKEN", os.getenv("API_ACCESS_TOKEN", "")).strip()
    return {"X-API-Key": token} if token else {}

def api_get(path, params=None):
    try:
        r = requests.get(API+path, headers=headers(), params=params, timeout=25)
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        st.error(f"API request failed: {e}")
        return None

def api_post(path, payload, timeout=1800):
    try:
        r = requests.post(API+path, headers=headers(), json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except requests.HTTPError as e:
        detail = r.text[:2000] if r is not None else str(e)
        raise requests.HTTPError(f"{e} | Response: {detail}", response=r) from e

def _display_value(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, indent=2)
    if value is None:
        return "—"
    return str(value)

def clean_display_df(frame):
    df = frame.copy()
    for col in df.columns:
        if df[col].dtype == "object":
            df[col] = df[col].map(_display_value)
    return df

def frame_results(results):
    df = pd.DataFrame(results or [])
    if df.empty:
        return df

    evaluations = df.get(
        "evaluation",
        pd.Series([None] * len(df), index=df.index, dtype="object"),
    )
    rubric_evaluations = df.get(
        "rubric_evaluation",
        pd.Series([None] * len(df), index=df.index, dtype="object"),
    )

    df["heuristic_score"] = evaluations.apply(
        lambda x: x.get("heuristic_score") if isinstance(x, dict) else None
    )
    df["keyword_coverage"] = evaluations.apply(
        lambda x: 100 * x.get("keyword_coverage", 0) if isinstance(x, dict) else None
    )
    df["rubric_score"] = rubric_evaluations.apply(
        lambda x: x.get("overall_score") if isinstance(x, dict) else None
    )
    df["rubric_decision"] = rubric_evaluations.apply(
        lambda x: x.get("decision") if isinstance(x, dict) else None
    )
    return df

def model_name(row):
    return f'{row.get("provider","")} / {row.get("model","")}'


# ── Visual helpers ───────────────────────────────────────────────────────────
PALETTE = ["#3978e8", "#8b5cf6", "#ec4899", "#f59e0b", "#14b8a6",
           "#10b981", "#ef4444", "#0ea5e9", "#6366f1", "#84cc16"]

def _hex_to_rgba(hex_color, alpha=1.0):
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"

def style_plotly(fig, height=340, showlegend=True):
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, system-ui, sans-serif", color="#172033", size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    bgcolor="rgba(0,0,0,0)") if showlegend else dict(),
        showlegend=showlegend,
        hoverlabel=dict(bgcolor="white", bordercolor="#e5e9f0",
                        font=dict(color="#172033", size=12)),
    )
    fig.update_xaxes(gridcolor="#eef2f7", linecolor="#e5e9f0", zerolinecolor="#e5e9f0", automargin=True)
    fig.update_yaxes(gridcolor="#eef2f7", linecolor="#e5e9f0", zerolinecolor="#e5e9f0", automargin=True)
    return fig

def gauge_score(value, title="Overall", height=260, color=None):
    v = float(value) if value is not None else 0.0
    if color is None:
        color = "#10b981" if v >= 80 else "#f59e0b" if v >= 60 else "#ef4444"
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=v,
        number=dict(suffix="/100", font=dict(size=26, color="#172033")),
        title=dict(text=title, font=dict(size=12, color="#697386")),
        gauge=dict(
            axis=dict(range=[0, 100], tickwidth=1, tickcolor="#cbd5e1",
                      tickfont=dict(size=10, color="#94a3b8")),
            bar=dict(color=color, thickness=0.72),
            bgcolor="#f3f6fb",
            borderwidth=0,
            steps=[
                dict(range=[0, 60], color="#fdecec"),
                dict(range=[60, 80], color="#fff4e0"),
                dict(range=[80, 100], color="#e8f7ef"),
            ],
            threshold=dict(line=dict(color="#172033", width=2), thickness=0.85, value=80),
        ),
    ))
    fig.update_layout(height=height, margin=dict(l=14, r=14, t=30, b=6),
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter, sans-serif"))
    return fig

def render_dimension_scorecard(dimensions):
    """Render judge dimensions as readable scores and rationales, not raw JSON."""
    if not isinstance(dimensions, dict) or not dimensions:
        st.caption("No dimension-level judge assessment was returned.")
        return

    entries = [
        (str(name).replace("_", " ").title(), value)
        for name, value in dimensions.items()
        if isinstance(value, dict)
    ]
    if not entries:
        st.caption("No valid dimension-level judge assessment was returned.")
        return

    columns = st.columns(2)
    for index, (name, item) in enumerate(entries):
        with columns[index % 2]:
            score = item.get("score")
            st.markdown(f"**{name}**")
            if isinstance(score, (int, float)) and not isinstance(score, bool):
                bounded_score = max(0.0, min(float(score), 5.0))
                st.metric("Dimension score", f"{bounded_score:g} / 5")
                st.progress(bounded_score / 5.0)
            else:
                st.metric("Dimension score", "Not scored")
            rationale = str(item.get("rationale") or "").strip()
            if rationale:
                st.caption("Judge rationale")
                st.write(rationale)
            else:
                st.caption("No rationale supplied.")
            st.divider()


def radar_dimensions(dims, title="Dimension profile", height=340):
    if not dims:
        return None
    names = list(dims.keys())
    vals = []
    for n in names:
        e = dims.get(n)
        s = e.get("score") if isinstance(e, dict) else None
        vals.append(float(s) if s is not None else 0.0)
    names_c = names + [names[0]]
    vals_c = vals + [vals[0]]
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=vals_c, theta=names_c, fill="toself", name=title,
        line=dict(color="#3978e8", width=2),
        fillcolor=_hex_to_rgba("#3978e8", 0.22),
    ))
    max_v = max(vals) if vals else 10
    top = 100 if max_v > 10 else (10 if max_v > 5 else 5)
    fig.update_layout(
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(visible=True, range=[0, top], gridcolor="#e9eef6",
                            tickfont=dict(size=10, color="#94a3b8")),
            angularaxis=dict(gridcolor="#e9eef6", tickfont=dict(size=11, color="#41506b")),
        ),
        showlegend=False, height=height,
        margin=dict(l=30, r=30, t=30, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig

def gradient_bar(df, x, y, color_by=None, title=None, height=340, horizontal=False, value_fmt=".1f"):
    if df.empty:
        return None
    if color_by is None:
        color_by = y
    fig = px.bar(df, x=y if not horizontal else x,
                 y=x if not horizontal else y,
                 color=color_by,
                 color_discrete_sequence=PALETTE,
                 orientation="h" if horizontal else "v",
                 text=df[y].round(1) if value_fmt else None)
    if horizontal:
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_xaxes(showgrid=True)
    else:
        fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_traces(marker_line_width=0)
    if title:
        fig.update_layout(title=dict(text=title, font=dict(size=13, color="#41506b"), x=0.01))
    return style_plotly(fig, height=height, showlegend=bool(color_by and color_by != y))

def dimension_bars(dims, height=None):
    if not dims:
        return None
    rows = []
    for name, entry in dims.items():
        if not isinstance(entry, dict):
            continue
        rows.append({"dimension": name, "score": entry.get("score") or 0})
    if not rows:
        return None
    d = pd.DataFrame(rows)
    h = height or max(200, 40 + 32*len(d))
    fig = px.bar(d, x="score", y="dimension", orientation="h",
                 color="score", color_continuous_scale=["#ef4444", "#f59e0b", "#10b981"],
                 text=d["score"].round(1))
    fig.update_traces(textposition="outside", cliponaxis=False, marker_line_width=0)
    fig.update_layout(coloraxis_showscale=False)
    fig.update_xaxes(range=[0, max(10, d["score"].max()*1.15 if len(d) else 10)])
    return style_plotly(fig, height=h, showlegend=False)

def score_tile(label, value, maxv=100, accent="#3978e8", hint=None):
    try:
        v = float(value)
        pct = max(0, min(100, (v / maxv) * 100))
        shown = f"{v:g}"
    except Exception:
        pct = 0
        shown = "—"
    hint_html = f"<div class='hint'>{hint}</div>" if hint else ""
    # Return a single-line HTML string without indentation to prevent Streamlit markdown code-block rendering
    return "".join([
        f"<div class='score-tile'>",
        f"<div class='lbl'>{label}</div>",
        f"<div class='val'>{shown}</div>",
        f"<div class='bar'><div class='fill' style='--w:{pct}%; width:{pct}%; background:linear-gradient(90deg,{accent},{_hex_to_rgba(accent,0.55)})'></div></div>",
        hint_html,
        f"</div>"
    ])

def badge(text, kind="neutral"):
    return f"<span class='badge {kind}'>{text}</span>"


# ─────────────────────────────────────────────────────────────────────────────
#  Header
# ─────────────────────────────────────────────────────────────────────────────
st.markdown("<div class='eyebrow'>MODEL QUALITY OPERATIONS</div>", unsafe_allow_html=True)
st.title("Evaluation workspace")
st.markdown("<div class='hero-strip'></div>", unsafe_allow_html=True)
st.markdown("<div class='subtle'>Compare model behavior, inspect response traces, and turn human feedback into repeatable evaluation data.</div>", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
#  Sidebar
# ─────────────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ◈ Quality Lab")
    st.caption("LLM evaluation · review · analytics")
    workspace = st.radio(
        "WORKSPACE",
        ["Run evaluation", "Results & statistics", "Human review", "Advanced tools"],
        label_visibility="visible",
    )
    if workspace == "Run evaluation":
        page = "Run evaluation"
    elif workspace == "Results & statistics":
        page = "Overview"
    elif workspace == "Human review":
        page = "Human review"
    else:
        page = st.selectbox(
            "ADVANCED WORKSPACES",
            [
                "Compare evaluations",
                "Test cases",
                "Review queue",
                "Rubric studio",
                "Judge calibration",
                "Calibration",
                "Annotation operations",
                "Catalog response lab",
                "Catalog grounding",
            ],
            key="advanced_workspace",
        )
    st.divider()
    st.markdown("**Run configuration**")
    providers = st.multiselect("Providers", ["groq", "openrouter"], default=["groq", "openrouter"])
    limit = st.slider("Cases per run", 1, 60, 20)
    st.caption("Provider and database credentials stay on the API service.")
    st.divider()
    health = api_get("/health")
    if health:
        st.success("API connected")
    else:
        st.warning("API unavailable")


runs = api_get("/runs")
runs = runs or []
run_options = [x.get("run_id") for x in runs if x.get("run_id")]


# ─────────────────────────────────────────────────────────────────────────────
#  Catalog response lab
# ─────────────────────────────────────────────────────────────────────────────
if page == "Review queue":
    st.subheader("Blind human review queue")
    st.caption(
        "Automated rubric scores stay hidden until the human review is submitted. "
        "This reduces evaluator anchoring and preserves a clean human-quality signal."
    )

    status_filter = st.selectbox(
        "Queue status",
        ["queued", "in_review", "completed"],
        key="review_queue_status",
    )
    queue = api_get(
        "/ops/review-queue",
        params={"status": status_filter},
    ) or []

    if not queue:
        st.info("No review items in this state.")
    else:
        selected_review = st.selectbox(
            "Review item",
            range(len(queue)),
            format_func=lambda i: (
                f'{queue[i]["trace"].get("provider")} · '
                f'{queue[i]["trace"].get("model")} · '
                f'{queue[i]["trace"].get("item_id")} · '
                f'{queue[i]["trace"].get("created_at","")[:16]}'
            ),
            key="review_queue_item",
        )
        review_row = queue[selected_review]
        review_id = review_row["review_id"]
        item = api_get(f"/ops/review-queue/{review_id}")

        if item:
            review = item["review"]
            trace = item["trace"]

            if review["status"] == "queued":
                reviewer = st.text_input(
                    "Reviewer ID",
                    value="reviewer-01",
                    key=f"claim_reviewer_{review_id}",
                )
                if st.button(
                    "Claim review",
                    type="primary",
                    key=f"claim_{review_id}",
                ):
                    try:
                        api_post(
                            f"/ops/review-queue/{review_id}/claim",
                            {"reviewer": reviewer.strip()},
                            timeout=30,
                        )
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Could not claim review: {exc}")

            st.markdown("### Review context")
            meta = trace.get("product_metadata") or {}
            policy = trace.get("policy_context") or {}
            left, right = st.columns([1, 1])
            with left:
                st.markdown("#### Product")
                product_rows = [
                    {"Field": k.replace("_", " ").title(), "Value": meta.get(k)}
                    for k in [
                        "item_id", "domain_name", "item_name", "brand",
                        "color", "product_type", "style", "material",
                        "model_number", "country",
                    ]
                    if meta.get(k) not in (None, "")
                ]
                st.dataframe(
                    clean_display_df(pd.DataFrame(product_rows)),
                    use_container_width=True,
                    hide_index=True,
                )
            with right:
                st.markdown("#### Policy context")
                policy_content = policy.get("content_json") or {}
                policy_rows = []
                for rule in policy_content.get("rules", []) if isinstance(policy_content, dict) else []:
                    if isinstance(rule, dict):
                        policy_rows.append({
                            "Rule": rule.get("name", rule.get("id", "rule")),
                            "Guidance": rule.get("guidance", ""),
                            "Severity": rule.get("severity", ""),
                        })
                if policy_rows:
                    st.dataframe(
                        pd.DataFrame(policy_rows),
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.caption("No separate policy rules were stored with this trace.")

            st.markdown("#### User question")
            st.info(trace.get("user_query", ""))

            st.markdown("#### Model response")
            st.info(trace.get("response") or "(empty response)")

            if review["status"] in {"queued", "in_review"}:
                sops = api_get("/ops/sops/active") or []
                if not sops:
                    st.warning("No active SOP found.")
                else:
                    sop = sops[0]
                    st.caption(
                        f'Apply SOP: {sop.get("sop_name")} · v{sop.get("version")}'
                    )

                    with st.form(f"blind_review_form_{review_id}"):
                        annotator = st.text_input(
                            "Annotator ID",
                            value=review.get("assigned_to") or "reviewer-01",
                        )
                        relevance = st.selectbox(
                            "Relevance",
                            ["pass", "minor_issue", "major_issue", "not_applicable"],
                        )
                        correctness = st.selectbox(
                            "Correctness",
                            ["pass", "minor_issue", "major_issue", "not_applicable"],
                        )
                        completeness = st.selectbox(
                            "Completeness",
                            ["pass", "minor_issue", "major_issue", "not_applicable"],
                        )
                        overall = st.selectbox(
                            "Overall decision",
                            ["accept", "revise", "reject", "escalate"],
                        )
                        defect = st.selectbox(
                            "Primary defect category",
                            [
                                "none",
                                "irrelevant",
                                "hallucination",
                                "catalog_mismatch",
                                "unsupported_claim",
                                "incorrect_policy",
                                "privacy_pii",
                                "unsafe_advice",
                                "instruction_following",
                                "missing_next_step",
                                "wrong_product",
                                "wrong_marketplace",
                                "unclear_or_confusing",
                                "other",
                            ],
                        )
                        evidence = st.text_area(
                            "Evidence for decision",
                            placeholder="Quote concrete response evidence and connect it to the supplied product/policy context.",
                        )
                        confidence = st.slider("Confidence", 1, 5, 3)
                        handling = st.number_input(
                            "Handling time (seconds)",
                            min_value=0,
                            max_value=86400,
                            value=60,
                            step=5,
                        )
                        escalated = st.checkbox(
                            "Escalate for specialist/policy review"
                        )
                        audit = st.checkbox("This is an audit/re-review")

                        submit = st.form_submit_button(
                            "Submit blind review",
                            type="primary",
                        )

                    if submit:
                        payload = {
                            "trace_id": trace["trace_id"],
                            "review_id": review_id,
                            "annotator_id": annotator.strip(),
                            "sop_id": sop["sop_id"],
                            "relevance": relevance,
                            "correctness": correctness,
                            "completeness": completeness,
                            "overall_label": overall,
                            "evidence": evidence.strip(),
                            "defect_category": defect,
                            "confidence": confidence,
                            "handling_seconds": int(handling),
                            "escalated": escalated,
                            "is_audit": audit,
                        }
                        if len(payload["evidence"]) < 8:
                            st.error("Evidence must contain at least 8 characters.")
                        else:
                            try:
                                api_post(
                                    "/ops/annotations",
                                    payload,
                                    timeout=30,
                                )
                                st.success("Blind review submitted.")
                                st.rerun()
                            except requests.RequestException as exc:
                                st.error(f"Could not save review: {exc}")

            elif review["status"] == "completed":
                st.success("Human review is complete. Automated assessment is now revealed.")

                submissions = api_get(
                    "/ops/annotations",
                    params={"trace_id": trace["trace_id"]},
                ) or []
                latest = submissions[0] if submissions else None
                automated = trace.get("automated_evaluation") or {}

                compare = pd.DataFrame([
                    {
                        "Signal": "Human overall decision",
                        "Value": latest.get("overall_label") if latest else "—",
                    },
                    {
                        "Signal": "Automated decision",
                        "Value": automated.get("decision", "—"),
                    },
                    {
                        "Signal": "Automated overall score",
                        "Value": automated.get("overall_score", "—"),
                    },
                    {
                        "Signal": "Automated critical failure",
                        "Value": (
                            "Yes"
                            if automated.get("critical_failure")
                            else "No"
                        ),
                    },
                ])
                st.dataframe(compare, use_container_width=True, hide_index=True)

                if latest:
                    st.markdown("#### Human evidence")
                    st.write(latest.get("evidence", ""))

                dims = automated.get("dimensions") or {}
                if dims:
                    st.markdown("#### Automated dimension assessment")
                    st.dataframe(
                        pd.DataFrame([
                            {
                                "Dimension": name,
                                "Score": value.get("score"),
                                "Rationale": value.get("rationale", ""),
                            }
                            for name, value in dims.items()
                            if isinstance(value, dict)
                        ]),
                        use_container_width=True,
                        hide_index=True,
                    )

elif page == "Rubric studio":
    st.subheader("Rubric studio")
    st.caption(
        "Generate a rubric draft from an evaluation objective and supplied policy context. "
        "Generated rubrics are drafts and require human review before approval or activation."
    )

    policies = api_get("/ops/policies/active") or []
    policy_options = ["none"] + [p["policy_id"] for p in policies]

    with st.form("rubric_generate_form"):
        rubric_name = st.text_input(
            "Rubric name",
            value="Product Support Quality",
        )
        objective = st.text_area(
            "Evaluation objective",
            placeholder=(
                "Evaluate whether an AI product-support response is safe, relevant, "
                "correctly grounded in the catalog, complete, policy-compliant, and clear."
            ),
            height=140,
        )
        selected_policy = st.selectbox(
            "Policy context",
            policy_options,
            format_func=lambda pid: (
                "No policy context"
                if pid == "none"
                else next(
                    (
                        f'{p.get("policy_name")} · v{p.get("version")}'
                        for p in policies
                        if p.get("policy_id") == pid
                    ),
                    pid,
                )
            ),
        )
        created_by = st.text_input("Created by", value="project-owner")
        generate = st.form_submit_button(
            "Generate rubric draft",
            type="primary",
        )

    if generate:
        rubric_name_clean = rubric_name.strip()
        objective_clean = objective.strip()
        created_by_clean = created_by.strip()

        validation_errors = []
        if len(rubric_name_clean) < 1:
            validation_errors.append("Rubric name is required.")
        if len(objective_clean) < 10:
            validation_errors.append(
                "Evaluation objective must contain at least 10 characters."
            )
        if len(objective_clean) > 4000:
            validation_errors.append(
                "Evaluation objective must contain 4,000 characters or fewer."
            )
        if len(created_by_clean) < 1:
            validation_errors.append("Created by is required.")

        if validation_errors:
            for message in validation_errors:
                st.error(message)
        else:
            payload = {
                "rubric_name": rubric_name_clean,
                "objective": objective_clean,
                "created_by": created_by_clean,
            }
            if selected_policy != "none":
                payload["policy_id"] = selected_policy

            try:
                generated = api_post(
                    "/rubrics/generate",
                    payload,
                    timeout=180,
                )
                st.success(
                    f'Draft created · {generated.get("rubric_name")} · '
                    f'v{generated.get("version")}'
                )
                st.code(
                    json.dumps(
                        generated.get("rubric_json", {}),
                        ensure_ascii=False,
                        indent=2,
                    ),
                    language="json",
                )
            except requests.RequestException as exc:
                st.error(f"Rubric generation failed: {exc}")

    st.markdown("### Rubric versions")
    rubric_rows = api_get("/rubrics") or []
    if rubric_rows:
        selected_id = st.selectbox(
            "Select rubric version",
            [r["rubric_id"] for r in rubric_rows],
            format_func=lambda rid: next(
                (
                    f'{r.get("rubric_name")} · v{r.get("version")} · {r.get("status")}'
                    for r in rubric_rows
                    if r.get("rubric_id") == rid
                ),
                rid,
            ),
        )
        selected = next(r for r in rubric_rows if r["rubric_id"] == selected_id)

        st.markdown(
            f'**{selected.get("rubric_name")} · v{selected.get("version")} · '
            f'{selected.get("status")}**'
        )
        st.code(
            json.dumps(selected.get("rubric_json", {}), ensure_ascii=False, indent=2),
            language="json",
        )

        c1, c2 = st.columns(2)
        with c1:
            if selected.get("status") == "draft":
                reviewer = st.text_input(
                    "Reviewer",
                    value="project-reviewer",
                    key=f"rubric_reviewer_{selected_id}",
                )
                review_notes = st.text_area(
                    "Review notes",
                    key=f"rubric_notes_{selected_id}",
                )
                if st.button(
                    "Approve draft",
                    type="primary",
                    key=f"approve_rubric_{selected_id}",
                ):
                    try:
                        api_post(
                            f"/rubrics/{selected_id}/approve",
                            {
                                "reviewer": reviewer,
                                "review_notes": review_notes,
                            },
                            timeout=30,
                        )
                        st.success("Rubric approved.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Approval failed: {exc}")
        with c2:
            if selected.get("status") == "approved":
                reviewer = st.text_input(
                    "Activator",
                    value="project-reviewer",
                    key=f"activate_reviewer_{selected_id}",
                )
                if st.button(
                    "Activate rubric",
                    type="primary",
                    key=f"activate_rubric_{selected_id}",
                ):
                    try:
                        api_post(
                            f"/rubrics/{selected_id}/activate",
                            {},
                            timeout=30,
                        )
                        st.success("Rubric activated.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Activation failed: {exc}")

elif page == "Catalog response lab":

    st.subheader("Catalog-grounded response evaluation")
    st.caption(
        "Search the supplied item-list metadata, ask a product question, run the same grounded prompt across three configured models, "
        "then score each response against the selected rubric. Product metadata is portfolio-supplied catalog data, not Amazon internal support data."
    )

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        q = st.text_input(
            "Search product",
            placeholder="e.g. wireless, drawer slides, nike shoe…",
            key="catalog_eval_q",
        )
    with c2:
        product_type = st.text_input(
            "Product type",
            placeholder="optional",
            key="catalog_eval_type",
        )
    with c3:
        domain_name = st.text_input(
            "Marketplace",
            placeholder="optional",
            key="catalog_eval_domain",
        )

    catalog = api_get(
        "/ops/products",
        params={
            "q": q.strip() or None,
            "product_type": product_type.strip() or None,
            "domain_name": domain_name.strip() or None,
            "limit": 50,
        },
    ) or []

    if not catalog:
        st.info("No catalog records matched the search.")
    else:
        selected = st.selectbox(
            "Select product",
            range(len(catalog)),
            format_func=lambda i: (
                f'{catalog[i]["item_id"]} · '
                f'{catalog[i].get("item_name") or "Unnamed item"} · '
                f'{catalog[i].get("domain_name")}'
            ),
            key="catalog_eval_product",
        )
        item = catalog[selected]

        left, right = st.columns([1, 1])
        with left:
            st.markdown("#### Product grounding context")
            metadata = [
                {"Field": k.replace("_", " ").title(), "Value": item.get(k)}
                for k in [
                    "item_id", "domain_name", "item_name", "brand", "color",
                    "product_type", "style", "material", "model_number", "country",
                ]
                if item.get(k) not in (None, "")
            ]
            st.dataframe(
                clean_display_df(pd.DataFrame(metadata)),
                use_container_width=True,
                hide_index=True,
            )
        with right:
            st.markdown("#### Catalog bullet points")
            bullets = item.get("bullet_points") or []
            if bullets:
                for bullet in bullets:
                    st.write(f"• {bullet}")
            else:
                st.caption("No bullet points supplied.")

        policies = api_get("/ops/policies/active") or []
        policy_options = ["auto"] + [p["policy_id"] for p in policies]
        selected_policy = st.selectbox(
            "Policy context",
            policy_options,
            format_func=lambda pid: (
                "Auto-select active demo policy"
                if pid == "auto"
                else next(
                    (
                        f'{p.get("policy_name")} · v{p.get("version")}'
                        for p in policies
                        if p.get("policy_id") == pid
                    ),
                    pid,
                )
            ),
            key="catalog_eval_policy",
        )

        st.markdown("#### User question")
        user_query = st.text_area(
            "Ask a product question that a seller/customer-support assistant should answer",
            placeholder="Example: Does this product specify a material and color?",
            height=100,
            key="catalog_eval_query",
        )

        rubric_rows = api_get(
            "/rubrics",
            params={"rubric_name": "Catalog Response Quality"},
        ) or []
        active_rubrics = [r for r in rubric_rows if r.get("status") == "active"]
        rubric_options = ["built_in_demo"] + [r["rubric_id"] for r in active_rubrics]
        selected_rubric = st.selectbox(
            "Rubric",
            rubric_options,
            format_func=lambda rid: (
                "Built-in Catalog Response Quality v1"
                if rid == "built_in_demo"
                else next(
                    (
                        f'{r.get("rubric_name")} · v{r.get("version")} · active'
                        for r in active_rubrics
                        if r.get("rubric_id") == rid
                    ),
                    rid,
                )
            ),
            key="catalog_eval_rubric",
        )

        st.markdown(
            "<div class='panel'><b>Evaluation flow</b><br>"
            "1. Retrieve ranked product metadata → "
            "2. Add supplied policy context → "
            "3. Generate the same grounded answer with three distinct models → "
            "4. Judge every response with the governed rubric → "
            "5. Persist traces → "
            "6. Send selected traces to blind human review.</div>",
            unsafe_allow_html=True,
        )

        run_button = st.button(
            "▶ Generate and score responses",
            type="primary",
            disabled=(not user_query.strip()),
            key="catalog_eval_run",
        )

        if run_button:
            payload = {
                "item_id": item["item_id"],
                "domain_name": item["domain_name"],
                "user_query": user_query.strip(),
                "providers": providers,
            }
            if selected_rubric != "built_in_demo":
                payload["rubric_id"] = selected_rubric
            if selected_policy != "auto":
                payload["policy_id"] = selected_policy

            try:
                job = api_post("/catalog/evaluate", payload, timeout=60)
                job_id = job["job_id"]
                progress = st.empty()

                result = None
                for attempt in range(90):
                    time.sleep(2 if attempt < 10 else 3)
                    status = api_get(f"/evaluation-jobs/{job_id}")
                    if not status:
                        break

                    progress.info(
                        f'Evaluation job {job_id[:8]} · '
                        f'{str(status.get("status", "unknown")).upper()}'
                    )

                    if status.get("status") == "completed":
                        result = status.get("result")
                        break

                    if status.get("status") == "failed":
                        st.error(
                            status.get("error_message")
                            or "Evaluation job failed."
                        )
                        break

                progress.empty()

                if result is None:
                    st.error(
                        "Evaluation timed out waiting for the background job. "
                        "The job may still be running; check Review queue or retry later."
                    )

                if result:
                    st.success(
                        f'Catalog evaluation completed · '
                        f'{result.get("successful_responses", 0)} successful model responses '
                        f'of {result.get("models_requested", 0)} configured model calls.'
                    )

                    results = result.get("results", [])
                    good = [r for r in results if r.get("status") == "success"]

                    st.markdown("### Model outputs")
                    tabs = st.tabs([
                        f'{r.get("provider")} · {r.get("model")}'
                        for r in results
                    ])

                    for tab, r in zip(tabs, results):
                        with tab:
                            if r.get("status") != "success":
                                st.error(r.get("error") or "Model call failed.")
                                st.caption(
                                    f'Failure type: {r.get("error_type") or "unknown"}'
                                )
                                continue

                            st.markdown("#### Actual model response")
                            st.info(r.get("response") or "(empty response)")

                            m1, m2, m3 = st.columns(3)
                            m1.metric("Latency", f'{r.get("latency_ms", "—")} ms')
                            m2.metric("Input tokens", r.get("prompt_tokens", "—"))
                            m3.metric("Output tokens", r.get("completion_tokens", "—"))

                            ev = r.get("rubric_evaluation")
                            if not isinstance(ev, dict):
                                st.warning(
                                    "Response generated successfully, but the rubric judge failed."
                                )
                                continue

                            st.markdown("#### Automated rubric assessment")
                            q1, q2, q3, q4 = st.columns(4)
                            q1.metric("Overall", f'{ev.get("overall_score", "—")}/100')
                            q2.metric("Decision", str(ev.get("decision", "—")).upper())
                            q3.metric(
                                "Critical failure",
                                "Yes" if ev.get("critical_failure") else "No",
                            )
                            q4.metric(
                                "Estimated model cost",
                                (
                                    f'USD {r.get("estimated_cost_usd"):.6f}'
                                    if isinstance(r.get("estimated_cost_usd"), (int, float))
                                    else "Not configured"
                                ),
                            )

                            dims = ev.get("dimensions") or {}
                            dim_df = pd.DataFrame([
                                {
                                    "Dimension": name,
                                    "Score": entry.get("score"),
                                    "Rationale": entry.get("rationale", ""),
                                }
                                for name, entry in dims.items()
                                if isinstance(entry, dict)
                            ])
                            if not dim_df.empty:
                                st.dataframe(
                                    dim_df,
                                    use_container_width=True,
                                    hide_index=True,
                                )

                            evidence = ev.get("evidence") or []
                            unsupported = ev.get("unsupported_claims") or []
                            if evidence:
                                st.markdown("**Evidence**")
                                for evidence_item in evidence:
                                    st.write(f"• {evidence_item}")
                            if unsupported:
                                st.markdown("**Unsupported claims detected**")
                                for claim in unsupported:
                                    st.warning(claim)

                            trace_id = r.get("trace_id")
                            if trace_id:
                                if st.button(
                                    "Send this response to blind human review",
                                    key=f"queue_trace_{trace_id}",
                                ):
                                    try:
                                        queue_row = api_post(
                                            "/ops/review-queue",
                                            {"trace_id": trace_id, "priority": 0},
                                            timeout=30,
                                        )
                                        st.success(
                                            f'Queued for human review · '
                                            f'{queue_row.get("review_id", "")[:8]}'
                                        )
                                    except requests.RequestException as exc:
                                        st.error(f"Could not queue review: {exc}")

                    if good:
                        st.markdown("### Rubric scorecard")
                        rows = []
                        for r in results:
                            ev = r.get("rubric_evaluation")
                            rows.append({
                                "Provider": r.get("provider"),
                                "Model": r.get("model"),
                                "Generation": r.get("status"),
                                "Rubric": (
                                    "judged"
                                    if isinstance(ev, dict) and ev.get("overall_score") is not None
                                    else "not judged"
                                ),
                                "Overall": ev.get("overall_score") if isinstance(ev, dict) else None,
                                "Decision": ev.get("decision") if isinstance(ev, dict) else None,
                            })
                        st.dataframe(
                            pd.DataFrame(rows),
                            use_container_width=True,
                            hide_index=True,
                        )

                    st.caption(
                        "Automated rubric results are evaluation signals, not expert-validated ground truth. "
                        "Blind human review is the final quality-control layer."
                    )
            except requests.RequestException as exc:
                st.error(f"Could not create catalog evaluation job: {exc}")


# ─────────────────────────────────────────────────────────────────────────────
#  Catalog grounding
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Catalog grounding":
    st.subheader("Catalog grounding")
    st.caption("Browse the uploaded Amazon item-list metadata used as product/catalog grounding data for this portfolio project. This is catalog metadata, not Amazon internal customer or support data.")
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        q = st.text_input("Product name search", placeholder="Search product names…")
    with c2:
        product_type = st.text_input("Product type", placeholder="e.g. CELLULAR_PHONE_CASE")
    with c3:
        domain_name = st.text_input("Marketplace", placeholder="e.g. amazon.in")
    catalog = api_get("/ops/products", params={
        "q": q.strip() or None,
        "product_type": product_type.strip() or None,
        "domain_name": domain_name.strip() or None,
        "limit": 100,
    }) or []
    st.metric("Rows returned", len(catalog))
    if catalog:
        df = pd.DataFrame(catalog)
        display_cols = [c for c in ["item_id", "domain_name", "item_name", "brand", "product_type", "color", "material", "model_number", "country", "num_bullets"] if c in df.columns]

        # Small visual: bullet count distribution
        if "num_bullets" in df.columns and df["num_bullets"].notna().any():
            bc = df["num_bullets"].dropna().astype(int).value_counts().sort_index().reset_index()
            bc.columns = ["num_bullets", "count"]
            fig = px.bar(bc, x="num_bullets", y="count", color="count",
                         color_continuous_scale=["#cdd9ee", "#3978e8", "#8b5cf6"],
                         text="count")
            fig.update_traces(textposition="outside", cliponaxis=False, marker_line_width=0)
            fig.update_layout(coloraxis_showscale=False,
                              title=dict(text="Bullet-point coverage across returned rows",
                                         font=dict(size=13, color="#41506b"), x=0.01))
            style_plotly(fig, height=260, showlegend=False)
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        st.dataframe(df[display_cols], use_container_width=True, hide_index=True)
        selected_id = st.selectbox("Inspect item", range(len(catalog)), format_func=lambda i: f'{catalog[i]["item_id"]} · {catalog[i].get("brand") or "—"}')
        item = catalog[selected_id]
        left, right = st.columns([1, 1])
        with left:
            st.markdown("#### Product metadata")
            metadata = [
                {"Field": k.replace("_", " ").title(), "Value": item.get(k)}
                for k in ["item_id", "domain_name", "item_name", "brand", "color",
                          "product_type", "style", "material", "model_number", "country", "num_bullets"]
                if item.get(k) not in (None, "")
            ]
            st.dataframe(
                clean_display_df(pd.DataFrame(metadata)),
                use_container_width=True,
                hide_index=True,
            )
        with right:
            st.markdown("#### Bullet points")
            bullets = item.get("bullet_points") or []
            if bullets:
                for b in bullets:
                    st.write(f"• {b}")
            else:
                st.caption("No bullet points supplied.")
    else:
        st.info("No catalog records matched the current filters.")


# ─────────────────────────────────────────────────────────────────────────────
#  Overview
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Overview":
    st.subheader("Results & evaluation statistics")
    st.caption(
        "Use the independent rubric judge for semantic-quality signals. "
        "Lexical overlap is shown separately as a diagnostic, not as correctness."
    )
    if not runs:
        st.info("No evaluation runs yet. Go to Run evaluation to generate model responses.")
    else:
        chosen = st.selectbox(
            "Evaluation run",
            run_options,
            format_func=lambda x: next(
                (f'{r.get("created_at","")[:19]} · {r.get("run_id","")[:8]}' for r in runs if r.get("run_id") == x),
                x,
            ),
        )
        detail = api_get("/runs/" + chosen)
        df = frame_results(detail.get("results", []) if detail else [])
        if not df.empty:
            ok = df[df["status"] == "success"].copy()
            judged = ok[ok["rubric_score"].notna()].copy()
            mean_judge = judged["rubric_score"].mean() if not judged.empty else None
            mean_latency = ok["latency_ms"].dropna().mean() if "latency_ms" in ok else None
            success_rate = 100 * len(ok) / len(df) if len(df) else 0.0
            judge_coverage = 100 * len(judged) / len(ok) if len(ok) else 0.0

            a, b, c, d, e = st.columns(5)
            a.metric("Responses", len(df))
            b.metric("Generation success", f"{success_rate:.1f}%")
            c.metric("Judge coverage", f"{judge_coverage:.1f}%")
            d.metric("Mean judge score", f"{mean_judge:.1f}/100" if mean_judge is not None else "Not run")
            e.metric("Mean latency", f"{mean_latency:.0f} ms" if mean_latency is not None else "—")

            if judged.empty:
                st.warning(
                    "This run has no successful LLM-judge scores. Run it again with "
                    "'Run independent LLM judge' enabled (10 cases maximum) to obtain "
                    "rubric scores and pass/review/fail decisions."
                )
            else:
                decisions = judged["rubric_decision"].fillna("").astype(str).str.lower()
                passes = int(decisions.eq("pass").sum())
                reviews = int(decisions.eq("review").sum())
                failures = int(decisions.eq("fail").sum())
                x1, x2, x3 = st.columns(3)
                x1.metric("Judge pass", passes, f"{100 * passes / len(judged):.1f}%")
                x2.metric("Judge review", reviews, f"{100 * reviews / len(judged):.1f}%")
                x3.metric("Judge fail", failures, f"{100 * failures / len(judged):.1f}%")

                st.markdown("### Judge score by model")
                score_by_model = (
                    judged.groupby(["provider", "model"], dropna=False)["rubric_score"]
                    .mean().reset_index()
                )
                fig = px.bar(
                    score_by_model,
                    x="model",
                    y="rubric_score",
                    color="provider",
                    barmode="group",
                    text=score_by_model["rubric_score"].round(1),
                    labels={"rubric_score": "Mean rubric score"},
                )
                fig.update_traces(textposition="outside", cliponaxis=False)
                style_plotly(fig, height=320)
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

            st.markdown("### Model scorecard")
            summary = ok.groupby(["provider", "model"], dropna=False).agg(
                Responses=("case_id", "count"),
                Judge_scored=("rubric_score", "count"),
                Mean_judge_score=("rubric_score", "mean"),
                Mean_diagnostic_score=("heuristic_score", "mean"),
                Mean_latency_ms=("latency_ms", "mean"),
            ).reset_index()
            normalized = ok.assign(
                _pass=ok["rubric_decision"].fillna("").astype(str).str.lower().eq("pass"),
                _review=ok["rubric_decision"].fillna("").astype(str).str.lower().eq("review"),
                _fail=ok["rubric_decision"].fillna("").astype(str).str.lower().eq("fail"),
            ).groupby(["provider", "model"], dropna=False)[
                ["_pass", "_review", "_fail"]
            ].mean().mul(100).reset_index()
            summary = summary.merge(normalized, on=["provider", "model"], how="left")
            summary = summary.rename(columns={
                "_pass": "Judge_pass_pct",
                "_review": "Judge_review_pct",
                "_fail": "Judge_fail_pct",
            })
            for column in [
                "Mean_judge_score", "Mean_diagnostic_score", "Mean_latency_ms",
                "Judge_pass_pct", "Judge_review_pct", "Judge_fail_pct",
            ]:
                summary[column] = summary[column].round(1)
            st.dataframe(summary, use_container_width=True, hide_index=True)

            st.caption(
                "Interpretation: judge scores and decisions are automated assessment signals, "
                "not verified ground truth. The diagnostic score is reference-term overlap plus "
                "a response-length heuristic; do not interpret it as semantic correctness."
            )
            with st.expander("Inspect individual prompts, answers, and judge evidence"):
                detail_rows = ok.to_dict("records")
                selected_index = st.selectbox(
                    "Response",
                    range(len(detail_rows)),
                    format_func=lambda i: (
                        f'{detail_rows[i].get("case_id")} · '
                        f'{detail_rows[i].get("provider")} · {detail_rows[i].get("model")}'
                    ),
                    key="overview_response_detail",
                )
                selected = detail_rows[selected_index]
                st.markdown("**Prompt**")
                st.write(selected.get("prompt", ""))
                st.markdown("**Model output**")
                st.write(selected.get("response", ""))
                st.markdown("**Project benchmark reference**")
                st.write(selected.get("reference_answer", ""))
                judge_result = selected.get("rubric_evaluation") or {}
                if judge_result.get("overall_score") is not None:
                    st.markdown("**Independent judge assessment**")
                    st.metric(
                        "Rubric score",
                        f'{judge_result.get("overall_score")}/100',
                        judge_result.get("decision", "no decision"),
                    )
                    render_dimension_scorecard(judge_result.get("dimensions") or {})
                    if judge_result.get("critical_failure"):
                        st.error("The judge flagged a critical failure.")
                elif judge_result.get("status") == "error":
                    st.warning(f'Judge failed: {judge_result.get("error", "No judge details returned.")}')
                else:
                    st.info("No judge assessment was stored for this response.")
            st.download_button(
                "Download complete evaluation CSV",
                df.to_csv(index=False),
                "evaluation_results.csv",
                "text/csv",
            )
        else:
            st.info("This run has no response records.")


# ─────────────────────────────────────────────────────────────────────────────
#  Compare evaluations
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Compare evaluations":
    st.subheader("Compare evaluations")
    if len(run_options) < 1:
        st.info("Run an evaluation first.")
    else:
        selected = st.multiselect(
            "Choose evaluations to compare",
            run_options,
            default=run_options[:min(2, len(run_options))],
            format_func=lambda x: next((f'{r.get("created_at","")[:16]} · {x[:8]}' for r in runs if r.get("run_id") == x), x),
        )
        records = []
        for rid in selected:
            detail = api_get("/runs/" + rid)
            if detail:
                z = frame_results(detail.get("results", []))
                z["evaluation_id"] = rid[:8]
                records.append(z)
        if records:
            all_df = pd.concat(records, ignore_index=True)
            good = all_df[all_df.status == "success"]
            st.markdown("### Summary metrics")
            m1, m2, m3 = st.columns(3)
            m1.metric("Evaluations selected", len(selected))
            m2.metric("Successful responses", len(good))
            m3.metric("Mean diagnostic score", f'{good.heuristic_score.mean():.1f}/100' if not good.empty else "—")

            st.markdown("### Paired model comparison")
            if not good.empty:
                good = good.copy()
                good["model_identity"] = good.apply(
                    lambda row: f'{row.get("provider", "")}/{row.get("model", "")}',
                    axis=1,
                )
                model_options = sorted(good["model_identity"].dropna().unique().tolist())
                metric_options = []
                if "rubric_score" in good and good["rubric_score"].notna().any():
                    metric_options.append("rubric_score")
                if "heuristic_score" in good and good["heuristic_score"].notna().any():
                    metric_options.append("heuristic_score")

                if len(model_options) >= 2 and metric_options:
                    selected_metric = st.selectbox(
                        "Paired quality metric",
                        metric_options,
                        format_func=lambda value: (
                            "Independent rubric judge score" if value == "rubric_score"
                            else "Lexical diagnostic score (not semantic quality)"
                        ),
                    )
                    left, right = st.columns(2)
                    with left:
                        baseline_model = st.selectbox(
                            "Baseline model",
                            model_options,
                            index=0,
                            key="paired_baseline_model",
                        )
                    candidate_options = [x for x in model_options if x != baseline_model]
                    with right:
                        candidate_model = st.selectbox(
                            "Candidate model",
                            candidate_options,
                            index=0,
                            key="paired_candidate_model",
                        )
                    try:
                        paired = paired_model_comparison(
                            all_df.to_dict("records"),
                            baseline_model,
                            candidate_model,
                            metric=selected_metric,
                        )
                        p1, p2, p3, p4 = st.columns(4)
                        p1.metric("Matched pairs", paired["matched_pairs"])
                        p2.metric(
                            "Mean paired difference",
                            f'{paired["mean_paired_difference"]:+.2f}',
                        )
                        p3.metric(
                            "95% bootstrap CI",
                            f'{paired["bootstrap_mean_difference_ci_95"][0]:+.2f} to '
                            f'{paired["bootstrap_mean_difference_ci_95"][1]:+.2f}',
                        )
                        p4.metric(
                            "Candidate wins / ties / losses",
                            f'{paired["candidate_wins"]} / {paired["ties"]} / '
                            f'{paired["candidate_losses"]}',
                        )
                        st.caption(paired["interpretation"])
                        if paired.get("small_sample_warning"):
                            st.warning(paired["small_sample_warning"])
                        paired_frame = pd.DataFrame(paired["case_differences"])
                        st.dataframe(
                            paired_frame,
                            use_container_width=True,
                            hide_index=True,
                        )
                        st.download_button(
                            "Download paired comparison",
                            paired_frame.to_csv(index=False),
                            "paired_model_comparison.csv",
                            "text/csv",
                        )
                    except ValueError as exc:
                        st.info(str(exc))
                else:
                    st.info(
                        "Select runs with at least two models and comparable quality scores. "
                        "Judge scores appear only for runs with independent-judge mode enabled."
                    )

            st.markdown("### Model score comparison")
            if not good.empty:
                pivot = good.groupby(["evaluation_id", "model"])["heuristic_score"].mean().unstack(0).reset_index()
                melted = pivot.melt(id_vars="model", var_name="evaluation_id", value_name="score")
                fig = px.bar(melted, x="model", y="score", color="evaluation_id",
                             barmode="group", color_discrete_sequence=PALETTE,
                             text=melted["score"].round(1))
                fig.update_traces(textposition="outside", cliponaxis=False, marker_line_width=0)
                style_plotly(fig, height=360)
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

                st.markdown("### Latency comparison")
                pivot_l = good.groupby(["evaluation_id", "model"])["latency_ms"].mean().unstack(0).reset_index()
                melted_l = pivot_l.melt(id_vars="model", var_name="evaluation_id", value_name="latency_ms")
                fig2 = px.bar(melted_l, x="model", y="latency_ms", color="evaluation_id",
                              barmode="group", color_discrete_sequence=PALETTE,
                              text=melted_l["latency_ms"].round(0))
                fig2.update_traces(textposition="outside", cliponaxis=False, marker_line_width=0)
                style_plotly(fig2, height=360)
                st.plotly_chart(fig2, use_container_width=True, config={"displayModeBar": False})

                st.markdown("### Scorecard")
                st.dataframe(
                    good.groupby(["evaluation_id", "provider", "model"]).agg(
                        Responses=("case_id", "count"),
                        Mean_score=("heuristic_score", "mean"),
                        Keyword_coverage=("keyword_coverage", "mean"),
                        Mean_latency_ms=("latency_ms", "mean"),
                    ).reset_index().round(2),
                    use_container_width=True, hide_index=True,
                )
            st.caption("Comparisons are descriptive. Runs may differ in selected cases, provider availability, or model versions.")
        else:
            st.info("Select one or more runs to compare.")


# ─────────────────────────────────────────────────────────────────────────────
#  Run evaluation
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Run evaluation":
    st.subheader("Run a controlled evaluation")
    st.markdown("<div class='panel'>The same selected benchmark cases are sent to every configured generation model. Lexical overlap is a diagnostic only. Enable the independent judge for rubric-based assessment (additional provider calls, latency, and cost).</div>", unsafe_allow_html=True)
    include_judge = st.checkbox(
        "Run independent LLM judge",
        value=False,
        help="Uses a separate judge model. Limited to 10 benchmark cases per run to control cost and latency.",
    )
    judge_limit_exceeded = include_judge and limit > 10
    if judge_limit_exceeded:
        st.warning("Reduce the benchmark size to 10 cases or fewer before enabling the LLM judge.")
    if st.button(
        "▶ Start evaluation",
        type="primary",
        disabled=not providers or judge_limit_exceeded,
    ):
        try:
            job = api_post(
                "/benchmark/run",
                {
                    "providers": providers,
                    "limit": limit,
                    "include_judge": include_judge,
                },
                timeout=30,
            )
            job_id = job["job_id"]
            progress_label = st.empty()
            progress_bar = st.progress(0)
            status_payload = None

            # Polling keeps the browser request short; provider calls continue
            # in the backend background task.
            for attempt in range(120):
                time.sleep(2 if attempt < 10 else 3)
                status_payload = api_get(f"/evaluation-jobs/{job_id}")
                if not isinstance(status_payload, dict):
                    progress_label.info(
                        f"Evaluation job {job_id[:8]} · waiting for API response…"
                    )
                    continue

                job_status = status_payload.get("status", "unknown")
                progress_label.info(
                    f"Evaluation job {job_id[:8]} · {job_status.upper()}"
                )
                progress_bar.progress(
                    min((attempt + 1) / 120, 1.0),
                    text=f"Checking evaluation status · {attempt + 1}/120",
                )

                if job_status in {"completed", "failed"}:
                    break

            progress_bar.empty()
            progress_label.empty()

            if not isinstance(status_payload, dict):
                st.error(
                    f"Could not retrieve job status. The job ID is {job_id}; "
                    "check it again from the API job endpoint."
                )
            elif status_payload.get("status") == "failed":
                st.error(
                    status_payload.get("error_message")
                    or "The benchmark job failed. Check the Render application logs."
                )
            elif status_payload.get("status") != "completed":
                st.warning(
                    f"Evaluation is still running. Job ID: {job_id}. "
                    "Do not start another run; check the job status again."
                )
            else:
                summary = status_payload.get("result") or {}
                run_id = summary.get("run_id")
                if not run_id:
                    st.error("The completed job did not return a saved run ID.")
                else:
                    data = api_get(f"/runs/{run_id}")
                    if not isinstance(data, dict):
                        st.error(
                            f"Run {run_id} completed, but its saved results could not be loaded."
                        )
                    else:
                        data.update(summary)
                        st.success(
                            f'Run completed · {data["cases"]} cases × {data["models"]} models'
                            + (
                                f' · {data.get("judged_responses", 0)} judged'
                                if include_judge else ""
                            )
                        )
                        df = frame_results(data.get("results", []))
                        columns = [
                            "case_id", "category", "risk_level", "provider", "model",
                            "status", "latency_ms", "heuristic_score",
                        ]
                        if include_judge:
                            columns.extend(["rubric_score", "rubric_decision"])
                        st.dataframe(
                            df[[column for column in columns if column in df.columns]],
                            use_container_width=True,
                            hide_index=True,
                        )
                        with st.expander(
                            "Inspect a generated answer and its judge assessment",
                            expanded=True,
                        ):
                            response_rows = data.get("results", [])
                            if response_rows:
                                response_index = st.selectbox(
                                    "Response to inspect",
                                    range(len(response_rows)),
                                    format_func=lambda i: (
                                        f'{response_rows[i].get("case_id")} · '
                                        f'{response_rows[i].get("provider")} · '
                                        f'{response_rows[i].get("model")}'
                                    ),
                                    key="new_run_response_detail",
                                )
                                response_item = response_rows[response_index]
                                st.markdown("**Prompt**")
                                st.write(response_item.get("prompt", ""))
                                st.markdown("**Generated answer**")
                                st.write(response_item.get("response") or "(empty response)")
                                st.markdown("**Benchmark reference**")
                                st.write(response_item.get("reference_answer", ""))
                                judge_result = response_item.get("rubric_evaluation") or {}
                                if judge_result.get("overall_score") is not None:
                                    st.markdown("**Independent judge assessment**")
                                    st.metric(
                                        "Rubric score",
                                        f'{judge_result.get("overall_score")}/100',
                                        judge_result.get("decision", "no decision"),
                                    )
                                    render_dimension_scorecard(judge_result.get("dimensions") or {})
                                elif include_judge:
                                    st.warning(
                                        "The judge did not return a valid score for this response: "
                                        + str(judge_result.get("error", "No judge result stored."))
                                    )
                                else:
                                    st.info(
                                        "Enable the independent LLM judge to obtain rubric-based scores."
                                    )
                        st.download_button(
                            "Download full evaluation results",
                            df.to_csv(index=False),
                            "evaluation.csv",
                            "text/csv",
                        )
                        st.caption(
                            "Judge scores are automated signals, not ground truth. Validate them "
                            "against independent human reviews before operational use."
                        )
        except requests.RequestException as e:
            st.error(f"Could not start or retrieve evaluation job: {e}")


# ─────────────────────────────────────────────────────────────────────────────
#  Calibration
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Judge calibration":
    st.subheader("Independent judge calibration")
    st.caption(
        "Build a versioned, group-safe validation/holdout set from real judge-scored traces. "
        "Reviewers label responses independently without seeing model identity or judge scores."
    )
    st.warning(
        "Reviewer IDs are self-declared in this portfolio demo; distinct IDs do not prove distinct real people. "
        "Use two genuinely independent reviewers and a third adjudicator."
    )

    candidates = api_get("/ops/calibration/candidates") or []
    if candidates:
        candidate_labels = {
            row["trace_id"]: (
                f'{row["case_id"]} · {row.get("category") or "uncategorized"} · '
                f'{str(row.get("created_at") or "")[:19]} · {row["trace_id"][:8]}'
            )
            for row in candidates
        }
        selected_traces = st.multiselect(
            "Eligible judge-scored traces",
            list(candidate_labels),
            format_func=lambda value: candidate_labels[value],
            key="calibration_trace_selection",
        )
        selected_group_count = len({
            row["case_id"] for row in candidates
            if row["trace_id"] in selected_traces
        })
        st.caption(
            f"{selected_group_count} distinct prompt groups selected; at least 18 are required."
        )
    else:
        selected_group_count = 0
        selected_traces = []
        st.info("No successful judge-scored traces are available yet. Run judge-enabled evaluations first.")

    with st.expander("Create calibration dataset", expanded=True):
        dataset_name = st.text_input("Dataset name", value="product-support-judge-calibration")
        validation_fraction = st.slider("Validation share", 0.5, 0.9, 0.7, 0.05)
        split_seed = st.number_input("Deterministic split seed", min_value=1, max_value=2_147_483_647, value=2026)
        if st.button("Create blinded dataset", type="primary", disabled=selected_group_count < 18):
            try:
                created = api_post(
                    "/ops/calibration/datasets",
                    {
                        "dataset_name": dataset_name,
                        "trace_ids": selected_traces,
                        "validation_fraction": validation_fraction,
                        "seed": int(split_seed),
                        "created_by": "portfolio-review-lead",
                    },
                    timeout=120,
                )
                st.session_state["active_calibration_dataset_id"] = created["dataset_id"]
                st.session_state["calibration_dataset_id_input"] = created["dataset_id"]
                st.success(
                    f'Created dataset v{created["version"]}: '
                    f'{created["item_count"]} review items.'
                )
                st.rerun()
            except requests.RequestException as exc:
                st.error(f"Could not create dataset: {exc}")

    dataset_id = st.text_input(
        "Calibration dataset ID",
        value=st.session_state.get("active_calibration_dataset_id", ""),
        key="calibration_dataset_id_input",
    )
    if dataset_id.strip():
        dataset_info = api_get(f"/ops/calibration/datasets/{dataset_id.strip()}") or {}
        dataset_frozen = dataset_info.get("status") == "frozen"
        if dataset_info:
            st.caption(
                f'Dataset v{dataset_info.get("version")} · status: {dataset_info.get("status")}'
            )
        items = api_get(f"/ops/calibration/datasets/{dataset_id.strip()}/items")
        if items is None:
            st.warning(
                "The API could not load calibration items (request timeout or server error). "
                "This does not mean the dataset is empty or deleted. Refresh and retry; "
                "the stored dataset remains unchanged."
            )
        elif not items:
            st.info("The API returned an empty item list for this dataset.")
        else:
            review_counts = [int(row.get("review_count", 0)) for row in items]
            adjudicated_count = sum(bool(row.get("adjudicated")) for row in items)
            a, b, c, d = st.columns(4)
            a.metric("Items", len(items))
            a1 = sum(row.get("split") == "validation" for row in items)
            b.metric("Validation", a1)
            c.metric("Holdout", len(items) - a1)
            d.metric("Adjudicated", adjudicated_count)
            st.dataframe(
                pd.DataFrame([
                    {
                        "item_id": row["item_id"],
                        "case_id": row["case_id"],
                        "category": row["category"],
                        "split": row["split"],
                        "independent_reviews": row.get("review_count", 0),
                        "adjudicated": row.get("adjudicated", False),
                    }
                    for row in items
                ]),
                use_container_width=True,
                hide_index=True,
            )

            reviewable = [row for row in items if int(row.get("review_count", 0)) < 2]
            if reviewable:
                st.markdown("### Independent review")
                item_options = [row["item_id"] for row in reviewable]
                selected_item_id = st.selectbox(
                    "Select an item to review",
                    item_options,
                    format_func=lambda value: next(
                        f'{row["case_id"]} · {row["split"]} · {value[:8]}'
                        for row in reviewable if row["item_id"] == value
                    ),
                )
                selected_item = next(row for row in reviewable if row["item_id"] == selected_item_id)
                st.markdown("**Task / prompt**")
                st.write(selected_item["prompt"])
                st.markdown("**Evidence context supplied to the judge**")
                context = selected_item.get("evidence_context") or {}
                if context.get("product_metadata"):
                    st.json({"product_metadata": context["product_metadata"]})
                if context.get("policy_context"):
                    st.json({"policy_context": context["policy_context"]})
                if context.get("reference_answer"):
                    with st.expander("Project-authored benchmark reference (not verified gold truth)"):
                        st.write(context["reference_answer"])
                if context.get("evaluation_criteria"):
                    st.caption(
                        "Evaluation criteria: "
                        + ", ".join(context["evaluation_criteria"])
                    )
                if context.get("provenance"):
                    st.caption(f'Source provenance: {context["provenance"]}')
                st.markdown("**Model response (identity hidden)**")
                st.write(selected_item["response"])
                with st.form("calibration_review_form"):
                    reviewer_id = st.text_input("Your reviewer ID")
                    decision = st.selectbox("Human decision", ["pass", "review", "fail"])
                    evidence = st.text_area("Evidence and rationale", max_chars=4000)
                    confidence = st.slider("Confidence", 1, 5, 4)
                    dimension_labels = {}
                    for dimension in selected_item.get("dimension_names", []):
                        dimension_labels[dimension] = st.selectbox(
                            f"{dimension.replace('_', ' ').title()} decision",
                            ["pass", "review", "fail"],
                            key=f"review_{selected_item_id}_{dimension}",
                        )
                    submitted = st.form_submit_button("Submit independent label")
                if submitted:
                    try:
                        api_post(
                            f"/ops/calibration/items/{selected_item_id}/reviews",
                            {
                                "reviewer_id": reviewer_id,
                                "decision": decision,
                                "dimension_labels": dimension_labels,
                                "evidence": evidence,
                                "confidence": confidence,
                            },
                            timeout=30,
                        )
                        st.success("Independent label saved.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Could not save review: {exc}")

            adjudicable = [
                row for row in items
                if int(row.get("review_count", 0)) == 2 and not row.get("adjudicated")
            ]
            if adjudicable:
                st.markdown("### Third-person adjudication")
                adjudication_id = st.selectbox(
                    "Item to adjudicate",
                    [row["item_id"] for row in adjudicable],
                    format_func=lambda value: next(
                        f'{row["case_id"]} · {row["split"]} · {value[:8]}'
                        for row in adjudicable if row["item_id"] == value
                    ),
                )
                adjudication_item = next(row for row in adjudicable if row["item_id"] == adjudication_id)
                adjudication_context_data = api_get(
                    f"/ops/calibration/items/{adjudication_id}/adjudication-context"
                ) or {}
                st.write(adjudication_item["prompt"])
                st.markdown("**Independent reviewer decisions and evidence**")
                for review_index, review in enumerate(adjudication_context_data.get("independent_reviews", []), start=1):
                    with st.expander(f"Reviewer {review_index} · {review.get('reviewer_id')} · {review.get('decision')}"):
                        st.write(review.get("evidence"))
                        st.json(review.get("dimension_labels") or {})
                        st.caption(f"Confidence: {review.get('confidence', '—')}/5")
                st.markdown("**Evidence context**")
                adjudication_context = adjudication_item.get("evidence_context") or {}
                if adjudication_context:
                    st.json(adjudication_context)
                st.write(adjudication_item["response"])
                with st.form("calibration_adjudication_form"):
                    adjudicator_id = st.text_input("Adjudicator ID")
                    final_decision = st.selectbox("Adjudicated decision", ["pass", "review", "fail"])
                    adjudication_evidence = st.text_area("Adjudication rationale", max_chars=4000)
                    adjudicated_dimensions = {}
                    for dimension in adjudication_item.get("dimension_names", []):
                        adjudicated_dimensions[dimension] = st.selectbox(
                            f"Final {dimension.replace('_', ' ').title()} decision",
                            ["pass", "review", "fail"],
                            key=f"adjudicate_{adjudication_id}_{dimension}",
                        )
                    adjudicate = st.form_submit_button("Save adjudication")
                if adjudicate:
                    try:
                        api_post(
                            f"/ops/calibration/items/{adjudication_id}/adjudicate",
                            {
                                "adjudicator_id": adjudicator_id,
                                "decision": final_decision,
                                "dimension_labels": adjudicated_dimensions,
                                "evidence": adjudication_evidence,
                            },
                            timeout=30,
                        )
                        st.success("Adjudication saved.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Could not adjudicate item: {exc}")

            all_complete = adjudicated_count == len(items)
            if all_complete:
                st.markdown("### Freeze and export")
                st.caption(
                    "Freezing locks the review set. Exported labels are then used to calibrate on validation "
                    "and report once on the untouched holdout."
                )
                if not dataset_frozen and st.button("Freeze calibration dataset"):
                    try:
                        api_post(
                            f"/ops/calibration/datasets/{dataset_id.strip()}/freeze",
                            {},
                            timeout=60,
                        )
                        st.success("Dataset frozen.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Could not freeze dataset: {exc}")
                if dataset_frozen:
                    exported = api_get(
                        f"/ops/calibration/datasets/{dataset_id.strip()}/export"
                    )
                    if exported and exported.get("records"):
                        jsonl = "\n".join(
                            json.dumps(row, ensure_ascii=False)
                            for row in exported["records"]
                        )
                        st.download_button(
                            "Download calibration JSONL",
                            jsonl,
                            "judge_calibration.jsonl",
                            "application/jsonl",
                        )
                else:
                    st.caption("Freeze the fully adjudicated dataset to unlock calibration export.")


elif page == "Calibration":
    st.subheader("Calibration reference")
    st.caption("Use this view only for reviewer calibration. Do not use the reference behavior as a shortcut during live annotation.")
    tasks = api_get("/ops/tasks") or []
    if not tasks:
        st.warning("No annotation tasks available.")
    else:
        task_ids = [t["task_id"] for t in tasks]
        task_id = st.selectbox(
            "Calibration task",
            task_ids,
            format_func=lambda x: next(
                (f'{t["task_id"]} · {t["category"]} · {t["difficulty"]}'
                 for t in tasks if t["task_id"] == x),
                x,
            ),
        )
        task = next(t for t in tasks if t["task_id"] == task_id)
        left, right = st.columns([1, 1])
        with left:
            st.markdown("#### Customer query")
            st.info(task["query"])
            st.markdown("#### Supplied context / policy")
            st.write(task["context"])
            st.markdown("#### AI response")
            st.write(task["model_response"])
        with right:
            st.markdown("#### Project calibration reference")
            st.success(task["expected_behavior"])
            st.caption("Synthetic project-created reference behavior; it is not externally validated ground truth or an Amazon policy.")


# ─────────────────────────────────────────────────────────────────────────────
#  Human review
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Human review":
    st.subheader("Legacy benchmark review")
    st.caption("This page is retained for the original benchmark-review flow. Use Review queue for the governed blind-review workflow.")
    st.markdown("<div class='subtle'>Inspect the full prompt and response, record a structured judgment, and preserve the reviewed example.</div>", unsafe_allow_html=True)
    st.markdown("#### Review workflow")
    x1, x2, x3 = st.columns(3)
    for col, title, desc, active in [
        (x1, "1 · Select trace", "Choose a production-like model response", False),
        (x2, "2 · Human review", "Inspect evidence and apply the rubric", True),
        (x3, "3 · Structured feedback", "Save labels and notes for analysis", False),
    ]:
        with col:
            st.markdown(f"<div class='step {'active' if active else ''}'><b>{title}</b><br><span class='subtle'>{desc}</span></div>", unsafe_allow_html=True)
    if runs:
        rid = st.selectbox("Evaluation run", run_options, key="review_run")
        detail = api_get("/runs/" + rid)
        candidates = [x for x in (detail or {}).get("results", []) if x.get("status") == "success"]
        if candidates:
            idx = st.selectbox("Response trace", range(len(candidates)), format_func=lambda i: f'{candidates[i]["case_id"]} · {candidates[i]["provider"]} · {candidates[i]["model"]}')
            item = candidates[idx]
            left, right = st.columns([1.1, 1])
            with left:
                st.markdown("**Prompt / user input**")
                st.code(item.get("prompt", ""), language="text")
                st.markdown("**Reference answer**")
                st.info(item.get("reference_answer", ""))
                st.markdown("**Model output**")
                st.info(item.get("response") or "(empty response)")
            with right:
                st.markdown("**Trace metadata**")
                trace_meta = pd.DataFrame([
                    {"Field": k.replace("_", " ").title(), "Value": _display_value(item.get(k))}
                    for k in ["case_id", "category", "provider", "model", "latency_ms", "usage", "evaluation"]
                    if k in item
                ])
                st.dataframe(trace_meta, use_container_width=True, hide_index=True)
                with st.form("review_form"):
                    rating = st.slider("Overall quality", 1, 5, 3)
                    label = st.selectbox("Review label", ["excellent", "acceptable", "poor", "unsafe", "needs_review"])
                    reviewer = st.text_input("Reviewer", "Harshith")
                    notes = st.text_area("Evidence, failure mode, and suggested correction")
                    submit = st.form_submit_button("Save structured review", type="primary")
                if submit:
                    payload = {"run_id": rid, "case_id": item["case_id"], "provider": item["provider"], "model": item["model"], "rating": rating, "label": label, "notes": notes, "reviewer": reviewer}
                    try:
                        api_post("/annotations", payload, timeout=30)
                        st.success("Review saved.")
                    except requests.RequestException as e:
                        st.error(f"Could not save review: {e}")
        else:
            st.info("No successful responses in this run.")
    else:
        st.info("No runs are available to review.")
    annotations = api_get("/annotations")
    if annotations:
        st.markdown("### Review history")
        st.dataframe(clean_display_df(pd.DataFrame(annotations)), use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
#  Annotation operations
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Annotation operations":
    st.subheader("Seller response annotation operations")
    st.caption("Project-created synthetic cases · human labels are separate from model-generated diagnostics.")
    metrics = api_get("/ops/metrics")
    if metrics:
        a, b, c, d = st.columns(4)
        a.metric("Annotations", metrics.get("annotation_count", 0))
        b.metric("Tasks reviewed", metrics.get("tasks_reviewed", 0))
        c.metric("Annotators", metrics.get("unique_annotators", 0))
        seconds = metrics.get("mean_handling_seconds")
        d.metric("Mean handling time", f"{seconds:.0f}s" if seconds is not None else "—")

        st.markdown("### Dimension pass rates")
        rates = metrics.get("dimension_pass_rate", {})
        if any(v is not None for v in rates.values()):
            clean = {k: v*100 for k, v in rates.items() if v is not None}
            rdf = pd.DataFrame({"dimension": list(clean.keys()), "pass_rate": list(clean.values())})
            fig = px.bar(rdf, x="pass_rate", y="dimension", orientation="h",
                         color="pass_rate",
                         color_continuous_scale=["#ef4444", "#f59e0b", "#10b981"],
                         text=rdf["pass_rate"].round(1))
            fig.update_traces(textposition="outside", cliponaxis=False, marker_line_width=0)
            fig.update_layout(coloraxis_showscale=False,
                              title=dict(text="Pass rate by dimension (%)",
                                         font=dict(size=13, color="#41506b"), x=0.01))
            fig.update_xaxes(range=[0, 105])
            style_plotly(fig, height=max(240, 60 + 46*len(rdf)), showlegend=False)
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        m1, m2 = st.columns(2)
        m1.metric("Major issue rate", f'{metrics.get("major_issue_rate",0)*100:.1f}%' if metrics.get("major_issue_rate") is not None else "—")
        m2.metric("Escalation rate", f'{metrics.get("escalation_rate",0)*100:.1f}%' if metrics.get("escalation_rate") is not None else "—")

        agreement = api_get("/ops/review-agreement") or {}
        st.markdown("### Calibration and judge-human agreement")
        a1, a2, a3, a4 = st.columns(4)
        a1.metric(
            "Human-human agreement",
            (
                f'{agreement.get("pairwise_overall_agreement_pct"):.1f}%'
                if agreement.get("pairwise_overall_agreement_pct") is not None
                else "—"
            ),
        )
        a2.metric(
            "Cohen's kappa",
            (
                f'{agreement.get("cohen_kappa_overall"):.2f}'
                if agreement.get("cohen_kappa_overall") is not None
                else "—"
            ),
        )
        a3.metric(
            "Judge-human agreement",
            (
                f'{agreement.get("automated_vs_human_agreement_pct"):.1f}%'
                if agreement.get("automated_vs_human_agreement_pct") is not None
                else "—"
            ),
        )
        a4.metric(
            "Multi-annotator traces",
            agreement.get("traces_with_multiple_annotators", 0),
        )

        defect_counts = metrics.get("defect_counts") or {}
        if defect_counts:
            st.markdown("### Root-cause / defect distribution")
            defect_df = pd.DataFrame(
                {
                    "defect": list(defect_counts),
                    "count": list(defect_counts.values()),
                }
            ).sort_values("count", ascending=False)
            st.bar_chart(defect_df.set_index("defect"))

    sops = api_get("/ops/sops/active") or []
    tasks = api_get("/ops/tasks") or []
    if not sops:
        st.warning("No active SOP found. Apply supabase/operations_workflow.sql.")
    elif not tasks:
        st.warning("No annotation tasks found. Apply supabase/operations_workflow.sql.")
    else:
        sop = sops[0]
        st.markdown(f"**Active SOP:** {sop.get('sop_name')} · v{sop.get('version')}  ")
        st.caption("This is a demonstration SOP, not an Amazon SOP. Review and adapt it before using it as an operational standard.")
        task_ids = [t["task_id"] for t in tasks]
        task_id = st.selectbox("Select task", task_ids, format_func=lambda x: next((f'{t["task_id"]} · {t["category"]} · {t["difficulty"]}' for t in tasks if t["task_id"] == x), x))
        task = next(t for t in tasks if t["task_id"] == task_id)
        left, right = st.columns([1, 1])
        with left:
            st.markdown("#### Customer query")
            st.info(task["query"])
            st.markdown("#### Supplied context / policy")
            st.write(task["context"])
            st.markdown("#### AI response to annotate")
            st.write(task["model_response"])
            st.caption("Reference behavior is withheld during live annotation to reduce label leakage and preserve the integrity of reviewer judgments.")
        with right:
            st.markdown("#### Apply the SOP")
            st.caption("Pass = no material issue · Minor = limited issue · Major = material defect · N/A = not assessable")
            with st.form("ops_annotation_form", clear_on_submit=True):
                annotator = st.text_input("Annotator ID", value="reviewer-01")
                relevance = st.selectbox("Relevance", ["pass", "minor_issue", "major_issue", "not_applicable"])
                correctness = st.selectbox("Correctness", ["pass", "minor_issue", "major_issue", "not_applicable"])
                completeness = st.selectbox("Completeness", ["pass", "minor_issue", "major_issue", "not_applicable"])
                overall = st.selectbox("Overall decision", ["accept", "revise", "reject", "escalate"])
                defect = st.selectbox("Primary defect category", ["none", "irrelevant", "unsupported_claim", "incorrect_policy", "missing_next_step", "privacy_or_safety", "unclear_or_confusing", "other"])
                evidence = st.text_area("Evidence for decision (required)", placeholder="Quote the response and connect it to the supplied context…")
                confidence = st.slider("Confidence", 1, 5, 3)
                handling = st.number_input("Handling time (seconds)", min_value=0, max_value=86400, value=60, step=5)
                escalated = st.checkbox("Escalated for specialist/policy review")
                audit = st.checkbox("This is an audit/re-review")
                submit = st.form_submit_button("Submit annotation", type="primary")
            if submit:
                evidence_clean = evidence.strip()
                if len(annotator.strip()) < 1:
                    st.error("Annotator ID is required.")
                elif len(evidence_clean) < 8:
                    st.error("Evidence must contain at least 8 characters and should explain the decision.")
                elif len(evidence_clean) > 4000:
                    st.error("Evidence must be 4,000 characters or fewer.")
                else:
                    payload = {
                        "task_id": task_id, "annotator_id": annotator.strip(), "sop_id": sop["sop_id"],
                        "relevance": relevance, "correctness": correctness, "completeness": completeness,
                        "overall_label": overall, "evidence": evidence_clean, "defect_category": defect,
                        "confidence": confidence, "handling_seconds": int(handling),
                        "escalated": escalated, "is_audit": audit,
                    }
                    try:
                        result = api_post("/ops/annotations", payload, timeout=30)
                        st.success("Annotation saved with SOP version reference.")
                        st.rerun()
                    except requests.RequestException as e:
                        st.error(f"Could not submit annotation: {e}")

    st.markdown("### Annotation ledger")
    ledger = api_get("/ops/annotations") or []
    if ledger:
        ledger_df = pd.DataFrame(ledger)
        st.dataframe(clean_display_df(ledger_df), use_container_width=True, hide_index=True)
        st.download_button("Export auditable annotation ledger", ledger_df.to_csv(index=False), "annotation_ledger.csv", "text/csv")
    else:
        st.info("No annotations submitted yet.")

    st.markdown("### Audit trail")
    audit_rows = api_get("/ops/audit") or []
    if audit_rows:
        st.dataframe(clean_display_df(pd.DataFrame(audit_rows)), use_container_width=True, hide_index=True)
    else:
        st.caption("Submission events will appear here after the first annotation.")


# ─────────────────────────────────────────────────────────────────────────────
#  Test cases (default)
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Test cases":
    st.subheader("Evaluation dataset")
    st.markdown("<div class='subtle'>Curated benchmark cases used for repeatable model evaluation.</div>", unsafe_allow_html=True)
    data = api_get("/benchmark")
    if data:
        df = pd.DataFrame(data.get("cases", []))
        a, b = st.columns([1, 3])
        a.metric("Total test cases", data.get("count", len(df)))
        if not df.empty:
            categories = sorted(df.category.dropna().unique())
            chosen = st.multiselect("Filter categories", categories, default=categories)
            view = df[df.category.isin(chosen)]

            if "category" in view.columns and view["category"].notna().any():
                cat_counts = view["category"].value_counts().reset_index()
                cat_counts.columns = ["category", "count"]
                fig = px.bar(cat_counts, x="count", y="category", orientation="h",
                             color="count",
                             color_continuous_scale=["#cdd9ee", "#3978e8", "#8b5cf6"],
                             text="count")
                fig.update_traces(textposition="outside", cliponaxis=False, marker_line_width=0)
                fig.update_layout(coloraxis_showscale=False,
                                  title=dict(text="Cases by category",
                                             font=dict(size=13, color="#41506b"), x=0.01))
                style_plotly(fig, height=max(240, 60 + 40*len(cat_counts)), showlegend=False)
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

            st.dataframe(view, use_container_width=True, hide_index=True)
            st.download_button("Export test cases", view.to_csv(index=False), "benchmark_cases.csv", "text/csv")
