"""Cockpit candidatures : nuage des entreprises, secteurs, frise des dépôts, entonnoir, rythme, délais."""

from __future__ import annotations

from datetime import date, timedelta
from html import escape
from statistics import median

import altair as alt
import pandas as pd
import streamlit as st

from getiajob.scraping.base import OFFER_SOURCE_LABELS
from getiajob.services.applications import (
    INTERVIEW_KINDS,
    NOTE_KINDS,
    STATUSES,
    ApplicationError,
    list_applications,
    set_sector,
    upcoming,
)
from getiajob.services.cockpit import (
    SECTORS,
    UNKNOWN,
    CockpitItem,
    build_items,
    companies,
    funnel,
    group_stats,
    offer_criteria,
    response_delays,
    rhythm,
)
from getiajob.web.layout import is_dark
from getiajob.web.state import APPLICATION_FOCUS_KEY, go, is_read_only, require_user
from getiajob.web.views.applications import SOURCE_HEX, STATUS_HEX

PERIODS = {0: "Tout", 90: "90 jours", 30: "30 jours", 7: "7 jours"}
EVENT_LABELS = {
    "applied": "Candidature",
    "interview": "Échange / entretien",
    "followup": "Relance",
    "feedback": "Retour reçu",
    "status": "Changement de statut",
}
EVENT_SHAPES = {
    "Candidature": "circle",
    "Échange / entretien": "diamond",
    "Relance": "triangle-up",
    "Retour reçu": "square",
    "Changement de statut": "cross",
    "Prochaine étape": "triangle-right",
}
MAX_GANTT = 40
FONT = '"Source Sans Pro", "Source Sans 3", sans-serif'

# Icônes Lucide (https://lucide.dev, licence ISC)
ICONS = {
    "send": '<path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 '
    '0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z"/><path d="m21.854 2.147-10.94 10.939"/>',
    "building": '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 '
    '0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4"/><path d="M10 10h4"/>'
    '<path d="M10 14h4"/><path d="M10 18h4"/>',
    "trending": '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/>',
    "timer": '<line x1="10" x2="14" y1="2" y2="2"/><line x1="12" x2="15" y1="14" y2="11"/>'
    '<circle cx="12" cy="14" r="8"/>',
    "pie": '<path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/>',
    "bars": '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    "calendar": '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4"/><path d="M3 10h18"/>'
    '<path d="M8 2v4"/><path d="M17 14h-6"/><path d="M13 18H7"/><path d="M7 14h.01"/><path d="M17 18h.01"/>',
    "funnel": '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>',
    "checks": '<path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/><path d="M13 6h8"/><path d="M13 12h8"/>'
    '<path d="M13 18h8"/>',
    "globe": '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/>'
    '<path d="M2 12h20"/>',
    "bulb": '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 '
    '3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/>',
    "bell": '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M22 8c0-2.3-.8-4.3-2-6"/><path d="M3.262 '
    "15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 "
    '5.956-2.738 7.326"/><path d="M4 2C2.8 3.7 2 5.7 2 8"/>',
    "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/>'
    '<circle cx="12" cy="12" r="2"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/>'
    '<path d="M12 9v4"/><path d="M12 17h.01"/>',
    "repeat": '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/>'
    '<path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
    "hourglass": '<path d="M5 22h14"/><path d="M5 2h14"/><path d="M17 22v-4.172a2 2 0 0 0-.586-1.414L12 '
    '12l-4.414 4.414A2 2 0 0 0 7 17.828V22"/><path d="M7 2v4.172a2 2 0 0 0 .586 1.414L12 12l4.414-4.414A2 2 '
    '0 0 0 17 6.172V2"/>',
    "flame": '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 '
    '4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>',
    "shuffle": '<path d="m18 14 4 4-4 4"/><path d="m18 2 4 4-4 4"/><path d="M2 18h1.973a4 4 0 0 0 '
    '3.3-1.7l5.454-7.6a4 4 0 0 1 3.3-1.7H22"/><path d="M2 6h1.972a4 4 0 0 1 3.6 2.2"/><path d="M22 '
    '18h-6.041a4 4 0 0 1-3.3-1.8l-.359-.45"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "event": '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/>'
    '<path d="M3 10h18"/><path d="m9 16 2 2 4-4"/>',
}


def ico(name: str, size: int = 18) -> str:
    return (
        f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="currentColor" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{ICONS[name]}</svg>"
    )


CSS = """
<style>
  /* Bandeau */
  .st-key-gj_ck_hero {
    border-radius: 22px; padding: 1.5rem 1.8rem 1.3rem; color: #fff; position: relative; overflow: hidden;
    background:
      radial-gradient(circle at 92% 10%, rgba(255, 255, 255, .20), transparent 38%),
      radial-gradient(circle at 8% 120%, rgba(236, 72, 153, .35), transparent 45%),
      linear-gradient(120deg, var(--gj-primary), var(--gj-primary-2));
    box-shadow: 0 24px 50px -28px rgba(79, 70, 229, .9);
  }
  .gj-ckh-eyebrow { display: inline-flex; align-items: center; gap: .4rem; font-size: .78rem;
    font-weight: 700; letter-spacing: .08em; text-transform: uppercase; opacity: .85; }
  .gj-ckh-title { font-size: 1.85rem; font-weight: 800; letter-spacing: -.015em; line-height: 1.15;
    margin-top: .3rem; }
  .gj-ckh-title span { opacity: .75; font-weight: 700; }
  .gj-ckh-sub { margin-top: .35rem; opacity: .9; font-size: .96rem; }
  .gj-ckh-chips { display: flex; flex-wrap: wrap; gap: .4rem; margin-top: .9rem; }
  .gj-ckh-chips span { display: inline-flex; align-items: center; gap: .35rem; font-size: .8rem;
    padding: .25rem .7rem; border-radius: 999px; background: rgba(255, 255, 255, .16);
    border: 1px solid rgba(255, 255, 255, .25); }
  .gj-ckh-chips span.hot { background: #fff; color: var(--gj-primary); font-weight: 700; border-color: #fff; }
  .st-key-gj_ck_hero button { background: rgba(255, 255, 255, .14); color: #fff;
    border-color: rgba(255, 255, 255, .35); }
  .st-key-gj_ck_hero button:hover { background: rgba(255, 255, 255, .26); color: #fff;
    border-color: rgba(255, 255, 255, .6); }

  /* Filtres */
  .st-key-gj_ck_filters { margin: .9rem 0 .2rem; }

  /* Chiffres clés */
  .gj-ckk { display: grid; grid-template-columns: repeat(3, 1fr); gap: .8rem; margin: .5rem 0 .4rem; }
  @media (max-width: 900px) { .gj-ckk { grid-template-columns: repeat(2, 1fr); } }
  @media (max-width: 520px) { .gj-ckk { grid-template-columns: 1fr; } }
  .gj-ckk-c { display: flex; gap: .85rem; align-items: center; padding: 1rem 1.05rem; border-radius: 18px;
    background: var(--gj-surface); border: 1px solid var(--gj-line);
    transition: transform .15s ease, box-shadow .15s ease; }
  .gj-ckk-c:hover { transform: translateY(-2px); box-shadow: 0 14px 30px -22px rgba(79, 70, 229, .7); }
  .gj-ckk-i { flex-shrink: 0; width: 2.8rem; height: 2.8rem; border-radius: 14px; display: grid;
    place-items: center; color: #fff; background: linear-gradient(135deg, var(--a), var(--b)); }
  .gj-ckk-ring { flex-shrink: 0; width: 2.8rem; height: 2.8rem; border-radius: 50%; display: grid;
    place-items: center; font-size: .68rem; font-weight: 800; color: var(--c);
    background: radial-gradient(var(--gj-surface) 57%, transparent 59%),
      conic-gradient(var(--c) calc(var(--v) * 1%), var(--gj-line) 0); }
  .gj-ckk-v { font-size: 1.5rem; font-weight: 800; color: var(--gj-head); line-height: 1.1;
    letter-spacing: -.01em; }
  .gj-ckk-l { font-size: .82rem; color: var(--gj-text); font-weight: 600; }
  .gj-ckk-s { font-size: .74rem; color: var(--gj-muted); margin-top: .05rem; }

  /* Blocs */
  [class*="st-key-gj_ck_box"] { border-radius: 20px !important; background: var(--gj-surface); }
  .gj-ckb { display: flex; align-items: flex-start; gap: .65rem; margin-bottom: .5rem; }
  .gj-ckb-i { flex-shrink: 0; width: 2.1rem; height: 2.1rem; border-radius: 11px; display: grid;
    place-items: center; color: var(--gj-primary);
    background: color-mix(in srgb, var(--gj-primary) 11%, transparent); }
  .gj-ckb-t { font-weight: 800; color: var(--gj-head); font-size: 1.04rem; line-height: 1.2; }
  .gj-ckb-s { font-size: .8rem; color: var(--gj-muted); margin-top: .1rem; }

  /* Nuage */
  .gj-cloud { display: flex; flex-wrap: wrap; justify-content: center; align-items: center;
    gap: .55rem .6rem; padding: 1rem .3rem 1.1rem; }
  .gj-cloud span { display: inline-flex; align-items: center; gap: .45rem; font-weight: 700; color: var(--c);
    padding: .3em .75em; border-radius: 999px; cursor: default; white-space: nowrap; line-height: 1.1;
    background: color-mix(in srgb, var(--c) 9%, transparent);
    border: 1px solid color-mix(in srgb, var(--c) 22%, transparent);
    transition: transform .15s ease, background .15s ease; }
  .gj-cloud span:hover { transform: translateY(-2px) scale(1.04);
    background: color-mix(in srgb, var(--c) 16%, transparent); }
  .gj-cloud b { font-size: .7rem; min-width: 1.45em; height: 1.45em; padding: 0 .35em; border-radius: 999px;
    display: inline-grid; place-items: center; color: #fff; background: var(--c); }
  .gj-legend { display: flex; flex-wrap: wrap; gap: .35rem 1rem; font-size: .76rem; color: var(--gj-muted);
    justify-content: center; border-top: 1px dashed var(--gj-line); padding-top: .7rem; }
  .gj-legend i { display: inline-block; width: .55rem; height: .55rem; border-radius: 50%;
    background: var(--c); margin-right: .35rem; }

  /* Légende des secteurs */
  .gj-sec { display: flex; flex-direction: column; gap: .5rem; margin: .2rem 0 .7rem; }
  .gj-sec-r { display: grid; grid-template-columns: .7rem 1fr auto; gap: .55rem; align-items: center;
    font-size: .84rem; color: var(--gj-text); }
  .gj-sec-r > i { width: .7rem; height: .7rem; border-radius: 4px; background: var(--c); }
  .gj-sec-r b { color: var(--gj-head); }
  .gj-sec-r small { color: var(--gj-muted); font-size: .74rem; }
  .gj-sec-bar { grid-column: 2 / 4; height: .3rem; border-radius: 999px; background: var(--gj-line);
    overflow: hidden; margin-top: -.3rem; }
  .gj-sec-bar i { display: block; height: 100%; border-radius: 999px; background: var(--c); }

  /* Entonnoir */
  .gj-fn { display: flex; flex-direction: column; align-items: center; gap: .15rem; padding: .2rem 0 .6rem; }
  .gj-fn-s { display: flex; justify-content: space-between; align-items: center; gap: .5rem;
    min-width: 7.5rem; padding: .5rem .85rem; border-radius: 12px; color: #fff; font-size: .84rem;
    font-weight: 600; background: linear-gradient(90deg, var(--a), var(--b)); box-sizing: border-box; }
  .gj-fn-s b { font-size: 1rem; font-weight: 800; }
  .gj-fn-s.empty { background: var(--gj-surface-2); color: var(--gj-muted);
    border: 1px dashed var(--gj-line); }
  .gj-fn-c { font-size: .72rem; color: var(--gj-muted); padding: .05rem .5rem; }

  /* Statuts */
  .gj-st-bar { display: flex; height: .8rem; border-radius: 999px; overflow: hidden; gap: 2px;
    margin: .4rem 0 .9rem; }
  .gj-st-bar i { display: block; height: 100%; background: var(--c); }
  .gj-st-r { display: flex; align-items: center; gap: .55rem; font-size: .86rem; color: var(--gj-text);
    padding: .32rem 0; border-bottom: 1px solid var(--gj-line); }
  .gj-st-r:last-child { border-bottom: none; }
  .gj-st-r i { width: .6rem; height: .6rem; border-radius: 50%; background: var(--c); flex-shrink: 0; }
  .gj-st-r span { flex: 1; }
  .gj-st-r b { color: var(--gj-head); }
  .gj-st-r small { color: var(--gj-muted); width: 2.6rem; text-align: right; }

  /* Sources */
  .gj-src { display: flex; flex-direction: column; gap: .75rem; padding-top: .2rem; }
  .gj-src-h { display: flex; align-items: center; gap: .5rem; font-size: .86rem; color: var(--gj-text); }
  .gj-src-h em { font-style: normal; font-size: .68rem; font-weight: 800; color: #fff; background: var(--c);
    border-radius: 7px; width: 1.55rem; height: 1.55rem; display: grid; place-items: center; }
  .gj-src-h span { flex: 1; } .gj-src-h b { color: var(--gj-head); }
  .gj-src-h small { color: var(--gj-muted); font-size: .74rem; }
  .gj-src-b { height: .4rem; border-radius: 999px; background: var(--gj-line); margin: .3rem 0 0 2.05rem;
    overflow: hidden; }
  .gj-src-b i { display: block; height: 100%; border-radius: 999px; background: var(--c); }

  /* À retenir */
  .gj-tips { display: grid; grid-template-columns: repeat(2, 1fr); gap: .7rem; }
  @media (max-width: 900px) { .gj-tips { grid-template-columns: 1fr; } }
  .gj-tip { display: flex; gap: .7rem; align-items: flex-start; padding: .8rem .9rem; border-radius: 14px;
    background: color-mix(in srgb, var(--c) 7%, transparent);
    border: 1px solid color-mix(in srgb, var(--c) 20%, transparent);
    font-size: .88rem; color: var(--gj-text); line-height: 1.4; }
  .gj-tip > span { flex-shrink: 0; width: 2rem; height: 2rem; border-radius: 10px; display: grid;
    place-items: center; color: #fff; background: var(--c); }
  .gj-tip b { color: var(--gj-head); }
  .gj-follow-h { display: flex; align-items: center; gap: .5rem; font-weight: 700; color: var(--gj-head);
    font-size: .92rem; margin-bottom: .2rem; }
  .gj-follow-h em { font-style: normal; font-size: .72rem; font-weight: 800; color: #fff; background: #ea580c;
    border-radius: 999px; padding: .05rem .5rem; }
  .st-key-gj_ck_follow button { justify-content: flex-start; text-align: left; width: 100%;
    border-radius: 12px; padding: .45rem .7rem; }
  .st-key-gj_ck_follow button:hover { background: rgba(234, 88, 12, .08); }
</style>
"""


def _box(key: str, icon: str, title: str, sub: str | None = None, height: str | None = None):
    """Bloc arrondi avec un en-tête (icône, titre, sous-titre) ; à utiliser avec `with`."""
    box = st.container(border=True, key=f"gj_ck_box_{key}", height=height or "content")
    sub_html = f'<div class="gj-ckb-s">{escape(sub)}</div>' if sub else ""
    box.markdown(
        f'<div class="gj-ckb"><div class="gj-ckb-i">{ico(icon)}</div><div>'
        f'<div class="gj-ckb-t">{escape(title)}</div>{sub_html}</div></div>',
        unsafe_allow_html=True,
    )
    return box


def _pct(x: float) -> str:
    return f"{x:.0%}".replace("%", " %")


def _num(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def _style(chart: alt.TopLevelMixin) -> alt.TopLevelMixin:
    """Habillage commun des graphiques : police, axes discrets, sans cadre (clair et sombre)."""
    dark = is_dark()
    muted, grid = ("#9ca3af", "#2c3242") if dark else ("#6b7280", "#eef0f6")
    text = "#e5e7eb" if dark else "#374151"
    return (
        chart.configure(font=FONT)
        .configure_view(strokeWidth=0)
        .configure_axis(
            labelColor=muted,
            labelFontSize=11,
            gridColor=grid,
            domain=False,
            tickColor=grid,
            tickSize=4,
            labelPadding=6,
        )
        .configure_legend(
            labelColor=text, labelFontSize=12, symbolSize=90, symbolStrokeWidth=0, padding=4, rowPadding=6
        )
    )


# --------------------------------------------------------------------------- #
# Bandeau et chiffres clés
# --------------------------------------------------------------------------- #


def _hero(items: list[CockpitItem], since: date) -> None:
    r = rhythm(items)
    n = len(items)
    n_companies = len(companies(items))
    interviews = sum(1 for it in items if it.app.status == "interview")
    offers = sum(1 for it in items if it.app.status == "offer")
    follow = sum(1 for it in items if it.app.needs_follow_up())
    soon = upcoming([it.app for it in items])
    chips = []
    if soon:
        a = soon[0]
        chips.append(
            f'<span class="hot">{ico("event", 14)} {a.next_step_on:%d/%m} · '
            f"{escape(a.next_step or 'Prochaine étape')} — {escape(a.company or a.title)}</span>"
        )
    if interviews:
        chips.append(f"<span>{ico('target', 14)} {interviews} en entretiens</span>")
    if offers:
        chips.append(f"<span>{ico('flame', 14)} {offers} offre(s) reçue(s)</span>")
    if r.silent:
        chips.append(f"<span>{ico('hourglass', 14)} {r.silent} en attente de réponse</span>")
    if follow:
        chips.append(f"<span>{ico('bell', 14)} {follow} à relancer</span>")

    with st.container(key="gj_ck_hero"):
        c1, c2 = st.columns([5, 1.3], vertical_alignment="top")
        c1.markdown(
            f'<div class="gj-ckh-eyebrow">{ico("trending", 15)} Cockpit candidatures</div>'
            f'<div class="gj-ckh-title">{n} candidature{"s" * (n > 1)} '
            f"<span>· {n_companies} entreprise{'s' * (n_companies > 1)}</span></div>"
            f'<div class="gj-ckh-sub">Depuis le {since:%d/%m/%Y} · {r.last_7} ces 7 derniers jours · '
            f"{_num(r.per_week)} par semaine en moyenne</div>"
            f'<div class="gj-ckh-chips">{"".join(chips)}</div>',
            unsafe_allow_html=True,
        )
        if c2.button("Mes candidatures", icon=":material/assignment_turned_in:", width="stretch"):
            go("applications")


def _kpis(items: list[CockpitItem]) -> None:
    r = rhythm(items)
    delays = response_delays(items)
    n = len(items)
    responded = sum(1 for it in items if it.responded_on)
    interviewed = sum(1 for it in items if it.app.interviews or it.app.status == "interview")
    n_companies = len(companies(items))
    scores = [it.app.score for it in items if it.app.score is not None]

    def tile(icon: str, a: str, b: str) -> str:
        return f'<div class="gj-ckk-i" style="--a:{a};--b:{b}">{ico(icon, 20)}</div>'

    def ring(rate: float, color: str) -> str:
        return f'<div class="gj-ckk-ring" style="--v:{rate * 100:.0f};--c:{color}">{rate:.0%}</div>'

    cards = [
        (tile("send", "#4f46e5", "#7c3aed"), n, "candidatures", f"{r.last_30} sur les 30 derniers jours"),
        (
            tile("building", "#0891b2", "#4f46e5"),
            n_companies,
            "entreprises",
            f"{_num(n / n_companies)} candidature(s) par entreprise" if n_companies else "",
        ),
        (
            tile("trending", "#f59e0b", "#ea580c"),
            _num(r.per_week),
            "candidatures / semaine",
            f"{r.active_days} jour(s) actif(s)"
            + (f" · score moyen {sum(scores) / len(scores):.0f}" if scores else ""),
        ),
        (
            ring(responded / n if n else 0, "#16a34a"),
            _pct(responded / n) if n else "–",
            "taux de réponse",
            f"{responded} réponse(s) reçue(s)",
        ),
        (
            ring(interviewed / n if n else 0, "#7c3aed"),
            _pct(interviewed / n) if n else "–",
            "taux d'entretien",
            f"{interviewed} candidature(s) avec entretien",
        ),
        (
            tile("timer", "#ec4899", "#f97316"),
            f"{median(delays):.0f} j" if delays else "–",
            "délai de réponse médian",
            f"de {min(delays)} à {max(delays)} jours" if delays else "aucune réponse pour l'instant",
        ),
    ]
    html = "".join(
        f'<div class="gj-ckk-c">{visual}<div><div class="gj-ckk-v">{v}</div>'
        f'<div class="gj-ckk-l">{label}</div><div class="gj-ckk-s">{escape(sub)}</div></div></div>'
        for visual, v, label, sub in cards
    )
    st.markdown(f'<div class="gj-ckk">{html}</div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- #
# Blocs
# --------------------------------------------------------------------------- #


def _cloud(items: list[CockpitItem]) -> None:
    stats = companies(items)
    top = max(c.count for c in stats)
    by_size = sorted(stats, key=lambda c: (-c.count, c.name.lower()))
    ordered = by_size[1::2][::-1] + by_size[0::2]  # croissant puis décroissant : grandes au centre
    words = []
    for c in ordered:
        size = 0.82 + (0.78 * (c.count - 1) / (top - 1) if top > 1 else 0.25)
        color = STATUS_HEX.get(c.best_status, "#6b7280")
        tip = f"{c.name} — {c.count} candidature(s) · {c.sector} · {STATUSES.get(c.best_status, '')}\n" + (
            "\n".join(c.titles)
        )
        words.append(
            f'<span style="--c:{color};font-size:{size:.2f}rem" title="{escape(tip, quote=True)}">'
            f"{escape(c.name)}<b>{c.count}</b></span>"
        )
    used = {c.best_status for c in stats}
    legend = "".join(
        f'<span><i style="--c:{STATUS_HEX[s]}"></i>{escape(label)}</span>'
        for s, label in STATUSES.items()
        if s in used
    )
    st.markdown(
        f'<div class="gj-cloud">{"".join(words)}</div><div class="gj-legend">{legend}</div>',
        unsafe_allow_html=True,
    )


def _sector_donut(items: list[CockpitItem]) -> None:
    stats = group_stats(items, lambda it: it.sector)
    order = [s for s in SECTORS if any(g.label == s for g in stats)]
    by_label = {g.label: g for g in stats}
    df = pd.DataFrame(
        [
            {
                "Secteur": g.label,
                "Candidatures": g.count,
                "Part": g.count / len(items),
                "Réponses": _pct(g.response_rate),
                "Score moyen": f"{g.avg_score:.0f}" if g.avg_score is not None else "–",
            }
            for g in stats
        ]
    )
    arcs = (
        alt.Chart(df)
        .mark_arc(innerRadius=62, outerRadius=100, padAngle=0.02, cornerRadius=5)
        .encode(
            theta=alt.Theta("Candidatures:Q", stack=True),
            order=alt.Order("rank:Q"),
            color=alt.Color(
                "Secteur:N",
                sort=order,
                scale=alt.Scale(domain=order, range=[SECTORS[s] for s in order]),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("Secteur:N"),
                alt.Tooltip("Candidatures:Q"),
                alt.Tooltip("Part:Q", format=".0%"),
                alt.Tooltip("Réponses:N", title="Taux de réponse"),
                alt.Tooltip("Score moyen:N"),
            ],
        )
        .transform_calculate(rank=f"indexof({order!r}, datum['Secteur'])")
    )
    head = "#e0e7ff" if is_dark() else "#1e1b4b"
    center = pd.DataFrame({"t": [str(len(items))], "s": ["candidatures"]})
    total = alt.Chart(center).mark_text(fontSize=30, fontWeight=800, dy=-8, color=head).encode(text="t:N")
    caption = alt.Chart(center).mark_text(fontSize=12, dy=16, color="#6b7280").encode(text="s:N")
    chart_col, legend_col = st.columns([1, 1.5], gap="large", vertical_alignment="center")
    chart_col.altair_chart(_style((arcs + total + caption).properties(height=225)), width="stretch")

    top = max(g.count for g in stats)
    rows = "".join(
        f'<div class="gj-sec-r" style="--c:{SECTORS[s]}"><i></i><span>{escape(s)}</span>'
        f"<span><b>{by_label[s].count}</b> <small>· {_pct(by_label[s].count / len(items))} · "
        f"{_pct(by_label[s].response_rate)} rép.</small></span>"
        f'<div class="gj-sec-bar"><i style="width:{100 * by_label[s].count / top:.0f}%"></i></div></div>'
        for s in order
    )
    legend_col.markdown(f'<div class="gj-sec">{rows}</div>', unsafe_allow_html=True)


def _deposits(items: list[CockpitItem], start: date, end: date) -> None:
    """Candidatures déposées par jour (ou par semaine sur une longue période), par secteur."""
    weekly = (end - start).days > 70
    rows = []
    for it in items:
        d = it.app.applied_on
        if weekly:
            d = d - timedelta(days=d.weekday())
        rows.append({"jour": pd.Timestamp(d), "Secteur": it.sector})
    df = pd.DataFrame(rows)
    order = [s for s in SECTORS if s in set(df["Secteur"])]
    unit = "Semaine du" if weekly else "Jour"
    bars = (
        alt.Chart(df)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, width=alt.RelativeBandSize(0.68))
        .encode(
            x=alt.X(
                "yearmonthdate(jour):T",
                title=None,
                scale=alt.Scale(
                    domain=[
                        pd.Timestamp(start).isoformat(),
                        (pd.Timestamp(end) + pd.Timedelta(days=1)).isoformat(),
                    ]
                ),
                axis=alt.Axis(format="%d/%m", grid=False, tickCount=10),
            ),
            y=alt.Y("count():Q", title=None, axis=alt.Axis(tickMinStep=1, tickCount=4)),
            color=alt.Color(
                "Secteur:N",
                sort=order,
                scale=alt.Scale(domain=order, range=[SECTORS[s] for s in order]),
                legend=alt.Legend(orient="top", title=None, labelLimit=200, direction="horizontal"),
            ),
            order=alt.Order("rank:Q"),
            tooltip=[
                alt.Tooltip("yearmonthdate(jour):T", title=unit, format="%d/%m/%Y"),
                alt.Tooltip("Secteur:N"),
                alt.Tooltip("count():Q", title="Candidatures"),
            ],
        )
        .transform_calculate(rank=f"indexof({order!r}, datum['Secteur'])")
        .properties(height=220)
    )
    st.altair_chart(_style(bars), width="stretch")


def _gantt(items: list[CockpitItem]) -> None:
    """Une ligne par candidature : de son dépôt à sa clôture (ou aujourd'hui), avec les étapes."""
    today = date.today()
    shown = sorted(items, key=lambda it: (it.app.applied_on, it.app.id), reverse=True)[:MAX_GANTT]
    bars, events = [], []
    for it in shown:
        a = it.app
        label = f"{a.company or '?'} — {a.title}"
        label = label if len(label) <= 58 else label[:57] + "…"
        label = f"{label} #{a.id}"  # libellés uniques sur l'axe
        end = it.closed_on or today
        bars.append(
            {
                "Candidature": label,
                "début": pd.Timestamp(a.applied_on),
                "fin": pd.Timestamp(max(end, a.applied_on) + timedelta(days=1)),
                "Statut": a.status_label,
                "status": a.status,
                "Durée": f"{(end - a.applied_on).days} j",
                "Secteur": it.sector,
            }
        )
        events.append(
            {
                "Candidature": label,
                "date": pd.Timestamp(a.applied_on),
                "Étape": "Candidature",
                "Détail": f"Postulé · {a.status_label}",
            }
        )
        for n in a.notes:
            kind = "interview" if n.kind in INTERVIEW_KINDS else n.kind
            if kind not in EVENT_LABELS:
                continue
            detail = NOTE_KINDS.get(n.kind, n.kind)
            if n.comment:
                detail += f" — {n.comment.splitlines()[0][:80]}"
            events.append(
                {
                    "Candidature": label,
                    "date": pd.Timestamp(n.happened_on),
                    "Étape": EVENT_LABELS[kind],
                    "Détail": detail,
                }
            )
        if a.next_step_on and a.active:
            events.append(
                {
                    "Candidature": label,
                    "date": pd.Timestamp(a.next_step_on),
                    "Étape": "Prochaine étape",
                    "Détail": a.next_step or "Prochaine étape",
                }
            )
    bdf, edf = pd.DataFrame(bars), pd.DataFrame(events)
    y = alt.Y(
        "Candidature:N",
        sort=list(bdf["Candidature"]),
        title=None,
        axis=alt.Axis(
            labelLimit=300,
            labelExpr="replace(datum.label, / #\\d+$/, '')",
            labelOverlap=False,
            grid=False,
            ticks=False,
            labelPadding=10,
        ),
    )
    statuses = [s for s in STATUSES if s in set(bdf["status"])]
    labels = [STATUSES[s] for s in statuses]
    bar = (
        alt.Chart(bdf)
        .mark_bar(height=12, cornerRadius=6, opacity=0.38)
        .encode(
            x=alt.X(
                "début:T", title=None, axis=alt.Axis(format="%d/%m", grid=True, tickCount=10, orient="top")
            ),
            x2="fin:T",
            y=y,
            color=alt.Color(
                "Statut:N",
                sort=labels,
                scale=alt.Scale(domain=labels, range=[STATUS_HEX[s] for s in statuses]),
                legend=alt.Legend(orient="bottom", title=None, symbolType="circle"),
            ),
            tooltip=[
                alt.Tooltip("Candidature:N"),
                alt.Tooltip("Secteur:N"),
                alt.Tooltip("Statut:N"),
                alt.Tooltip("début:T", title="Postulé le", format="%d/%m/%Y"),
                alt.Tooltip("Durée:N", title="Suivi depuis / pendant"),
            ],
        )
    )
    shapes = [k for k in EVENT_SHAPES if k in set(edf["Étape"])]  # légende : étapes présentes seulement
    marks = (
        alt.Chart(edf)
        .mark_point(filled=True, size=62, opacity=1, stroke="#fff", strokeWidth=1)
        .encode(
            x="date:T",
            y=y,
            shape=alt.Shape(
                "Étape:N",
                sort=shapes,
                scale=alt.Scale(domain=shapes, range=[EVENT_SHAPES[k] for k in shapes]),
                legend=alt.Legend(orient="bottom", title=None),
            ),
            color=alt.value("#4f46e5"),
            tooltip=[
                alt.Tooltip("Candidature:N"),
                alt.Tooltip("date:T", title="Date", format="%d/%m/%Y"),
                alt.Tooltip("Étape:N"),
                alt.Tooltip("Détail:N"),
            ],
        )
    )
    now = pd.DataFrame({"date": [pd.Timestamp(today)], "t": ["Aujourd'hui"]})
    today_rule = (
        alt.Chart(now).mark_rule(strokeDash=[4, 4], color="#ec4899", strokeWidth=1.5).encode(x="date:T")
    )
    chart = (bar + marks + today_rule).properties(height=max(160, 26 * len(shown) + 40))
    st.altair_chart(_style(chart), width="stretch")
    if len(items) > MAX_GANTT:
        st.caption(f"Les {MAX_GANTT} candidatures les plus récentes sont affichées ({len(items)} au total).")


FUNNEL_COLORS = [("#4f46e5", "#7c3aed"), ("#0891b2", "#4f46e5"), ("#7c3aed", "#c026d3"),
                 ("#ea580c", "#f59e0b"), ("#16a34a", "#0d9488")]  # fmt: skip


def _funnel(items: list[CockpitItem]) -> None:
    steps = funnel(items)
    total = steps[0][1] or 1
    parts = []
    for i, (label, n) in enumerate(steps):
        if i:
            prev = steps[i - 1][1]
            parts.append(f'<div class="gj-fn-c">↓ {_pct(n / prev) if prev else "–"}</div>')
        width = 42 + 58 * n / total  # de 42 % (vide) à 100 % (toutes les candidatures)
        a, b = FUNNEL_COLORS[i]
        parts.append(
            f'<div class="gj-fn-s{" empty" * (not n)}" style="width:{width:.0f}%;--a:{a};--b:{b}">'
            f"<span>{escape(label)}</span><b>{n}</b></div>"
        )
    st.markdown(f'<div class="gj-fn">{"".join(parts)}</div>', unsafe_allow_html=True)


def _status_mix(items: list[CockpitItem]) -> None:
    n = len(items)
    counts = {s: sum(1 for it in items if it.app.status == s) for s in STATUSES}
    present = [s for s in STATUSES if counts[s]]
    bar = "".join(
        f'<i style="--c:{STATUS_HEX[s]};width:{100 * counts[s] / n:.2f}%" '
        f'title="{STATUSES[s]} : {counts[s]}"></i>'
        for s in present
    )
    rows = "".join(
        f'<div class="gj-st-r" style="--c:{STATUS_HEX[s]}"><i></i><span>{escape(STATUSES[s])}</span>'
        f"<b>{counts[s]}</b><small>{_pct(counts[s] / n)}</small></div>"
        for s in present
    )
    st.markdown(f'<div class="gj-st-bar">{bar}</div>{rows}', unsafe_allow_html=True)


def _sources(items: list[CockpitItem]) -> None:
    stats = group_stats(items, lambda it: it.app.source or "manual")
    top = max(g.count for g in stats)
    rows = []
    for g in stats:
        name = "Saisie manuelle" if g.label == "manual" else OFFER_SOURCE_LABELS.get(g.label, g.label)
        color = SOURCE_HEX.get(g.label, "#6b7280")
        score = f" · score {g.avg_score:.0f}" if g.avg_score is not None else ""
        rows.append(
            f'<div style="--c:{color}"><div class="gj-src-h"><em>{escape(name[:2].upper())}</em>'
            f"<span><b>{escape(name)}</b> · {g.count}</span>"
            f"<small>{_pct(g.response_rate)} de réponses{score}</small></div>"
            f'<div class="gj-src-b"><i style="width:{100 * g.count / top:.0f}%"></i></div></div>'
        )
    st.markdown(f'<div class="gj-src">{"".join(rows)}</div>', unsafe_allow_html=True)


def _tips(items: list[CockpitItem]) -> list[tuple[str, str, str]]:
    """Constats tirés des chiffres : (icône, couleur, texte HTML)."""
    tips: list[tuple[str, str, str]] = []
    r = rhythm(items)
    sectors = [g for g in group_stats(items, lambda it: it.sector) if g.label != UNKNOWN]
    answered = [g for g in sectors if g.count >= 2]
    if answered:
        best = max(answered, key=lambda g: (g.response_rate, g.count))
        if best.responses:
            tips.append(
                (
                    "target",
                    "#16a34a",
                    f"Le secteur <b>{escape(best.label)}</b> répond le mieux : {_pct(best.response_rate)} "
                    f"de réponses sur {best.count} candidatures.",
                )
            )
        worst = [g for g in answered if g.responses == 0 and g.count >= 3]
        if worst:
            names = ", ".join(f"<b>{escape(g.label)}</b> ({g.count})" for g in worst)
            tips.append(
                (
                    "alert",
                    "#ea580c",
                    f"Aucune réponse pour l'instant en {names} : à relancer, ou à cibler autrement.",
                )
            )
    if len(items) >= 5 and sectors and sectors[0].count / len(items) >= 0.5:
        tips.append(
            (
                "shuffle",
                "#7c3aed",
                f"Plus de la moitié des candidatures vont vers <b>{escape(sectors[0].label)}</b> "
                f"({_pct(sectors[0].count / len(items))}) : diversifier peut ouvrir d'autres portes.",
            )
        )
    repeat = [c for c in companies(items) if c.count >= 3]
    if repeat:
        names = ", ".join(f"<b>{escape(c.name)}</b> ({c.count})" for c in repeat[:4])
        tips.append(
            (
                "repeat",
                "#0891b2",
                f"Entreprises sollicitées plusieurs fois : {names}. "
                "Une candidature ciblée vaut souvent mieux que plusieurs.",
            )
        )
    if r.silent:
        tips.append(
            ("hourglass", "#64748b", f"<b>{r.silent}</b> candidature(s) en cours sans aucune réponse.")
        )
    if r.best_day and r.best_day_count >= 3:
        tips.append(
            (
                "flame",
                "#ec4899",
                f"Journée la plus active : <b>{r.best_day:%d/%m/%Y}</b> ({r.best_day_count} candidatures).",
            )
        )
    if r.last_7 == 0:
        tips.append(("clock", "#f59e0b", "Aucune candidature ces 7 derniers jours."))
    return tips


def _insights(items: list[CockpitItem]) -> None:
    tips = _tips(items)
    follow = sorted((it for it in items if it.app.needs_follow_up()), key=lambda it: it.app.applied_on)
    if not tips and not follow:
        return
    left, right = st.columns([1.7, 1], gap="medium") if follow else (st.container(), None)
    with left, _box("tips", "bulb", "À retenir", "Ce que disent les chiffres", height="stretch"):
        if tips:
            html = "".join(
                f'<div class="gj-tip" style="--c:{color}"><span>{ico(icon, 16)}</span><div>{text}</div></div>'
                for icon, color, text in tips
            )
            st.markdown(f'<div class="gj-tips">{html}</div>', unsafe_allow_html=True)
        else:
            st.caption("Rien de particulier à signaler.")
    if right is None:
        return
    with (
        right,
        _box("relance", "bell", "À relancer", "Sans nouvelles depuis 10 jours ou plus", height="stretch"),
    ):
        with st.container(key="gj_ck_follow", gap=None):
            for it in follow[:6]:
                a = it.app
                days = (date.today() - a.last_activity).days
                if st.button(
                    f"**{a.company or '?'}** — {a.title}  \n"
                    f":gray[postulé le {a.applied_on:%d/%m} · {days} j sans nouvelles]",
                    key=f"ck-follow-{a.id}",
                    icon=":material/schedule_send:",
                    type="tertiary",
                ):
                    st.session_state[APPLICATION_FOCUS_KEY] = a.id
                    go("applications")
        if len(follow) > 6:
            st.caption(f"… et {len(follow) - 6} autre(s) dans « Mes candidatures ».")


def _sector_editor(user_id: int, items: list[CockpitItem]) -> None:
    """Correction manuelle du secteur (déduit de l'offre, parfois absent ou approximatif)."""
    options = ["auto", *SECTORS]
    unknown = sum(1 for it in items if it.sector == UNKNOWN)
    title = "Corriger les secteurs" + (f" ({unknown} non renseigné(s))" if unknown else "")
    with st.expander(title, icon=":material/category:"):
        st.caption(
            "Le secteur vient de l'offre (LinkedIn, France Travail), sinon du nom de l'entreprise. "
            "Choisis-en un pour le corriger ; « Automatique » revient au secteur déduit."
        )
        for it in sorted(items, key=lambda it: (it.sector != UNKNOWN, it.app.company or "")):
            a = it.app
            c1, c2 = st.columns([3, 2], vertical_alignment="center")
            origin = f" · <i>{escape(it.sector_raw)}</i>" if it.sector_raw else ""
            link = (
                f' · <a href="{escape(a.url, quote=True)}" target="_blank" rel="noopener noreferrer">'
                "Voir l'annonce ↗</a>"
                if a.url
                else ""
            )
            c1.markdown(
                f"<b>{escape(a.company or '?')}</b> — {escape(a.title)}{origin}{link}",
                unsafe_allow_html=True,
            )
            current = a.sector if a.sector in SECTORS else "auto"
            picked = c2.selectbox(
                "Secteur",
                options,
                index=options.index(current),
                format_func=lambda s, it=it: (
                    f"Automatique ({it.sector})"
                    if s == "auto" and not it.app.sector
                    else "Automatique"
                    if s == "auto"
                    else s
                ),
                key=f"ck-sector-{a.id}",
                label_visibility="collapsed",
                disabled=is_read_only(),
            )
            if picked != current:
                try:
                    set_sector(user_id, a.id, None if picked == "auto" else picked)
                except ApplicationError as exc:
                    st.error(str(exc))
                else:
                    st.toast(
                        f"Secteur : {picked if picked != 'auto' else 'automatique'}",
                        icon=":material/check_circle:",
                    )
                    st.rerun()


# --------------------------------------------------------------------------- #
# Page
# --------------------------------------------------------------------------- #


def render() -> None:
    user = require_user()
    st.html(CSS)
    apps = list_applications(user.id)
    if not apps:
        st.markdown("## Cockpit candidatures")
        st.info(
            "Aucune candidature pour l'instant : clique sur **J'ai postulé** sous une offre dans "
            "« Mes recherches », ou ajoute une candidature dans « Mes candidatures ».",
            icon=":material/monitoring:",
        )
        return
    all_items = build_items(apps, offer_criteria(user.id))

    # Filtres lus avant le bandeau (qui résume la sélection), affichés juste en dessous
    filters = st.container()
    with st.container(key="gj_ck_filters"):
        f1, f2 = st.columns([2, 3], vertical_alignment="bottom")
        period = (
            f1.segmented_control(
                "Période", list(PERIODS), format_func=PERIODS.get, default=0, key="ck_period"
            )
            or 0
        )
        present = [s for s in SECTORS if any(it.sector == s for it in all_items)]
        chosen = f2.multiselect("Secteurs", present, placeholder="Tous les secteurs", key="ck_sectors")
    today = date.today()
    since = today - timedelta(days=period - 1) if period else min(a.applied_on for a in apps)
    items = [it for it in all_items if it.app.applied_on >= since and (not chosen or it.sector in chosen)]
    with filters:
        if items:
            _hero(items, since)
    if not items:
        st.info(
            "Aucune candidature sur cette période ou dans ces secteurs.", icon=":material/filter_alt_off:"
        )
        _sector_editor(user.id, all_items)
        return

    _kpis(items)

    with _box(
        "cloud",
        "building",
        "Entreprises",
        "Taille : nombre de candidatures · couleur : étape la plus avancée",
    ):
        _cloud(items)
    with _box(
        "sectors", "pie", "Secteurs d'activité", "Part des candidatures et taux de réponse par secteur"
    ):
        _sector_donut(items)

    weekly = (today - since).days > 70
    with _box(
        "deposits",
        "bars",
        "Dépôts de candidatures",
        f"{'Par semaine' if weekly else 'Par jour'}, colorés par secteur",
    ):
        _deposits(items, since, today)

    with _box(
        "gantt",
        "calendar",
        "Frise des candidatures",
        "De la candidature à sa clôture (ou à aujourd'hui, en pointillés roses) · symboles : étapes du suivi",
    ):
        _gantt(items)

    a, b, c = st.columns(3, gap="medium")
    with a, _box("funnel", "funnel", "Entonnoir", "Conversion d'une étape à l'autre", height="stretch"):
        _funnel(items)
    with b, _box("status", "checks", "Statuts", "Où en sont les candidatures", height="stretch"):
        _status_mix(items)
    with c, _box("sources", "globe", "Sources", "Volume et taux de réponse par site", height="stretch"):
        _sources(items)

    _insights(items)
    _sector_editor(user.id, all_items)
