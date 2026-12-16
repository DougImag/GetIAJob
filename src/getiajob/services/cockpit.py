"""Cockpit des candidatures : secteurs d'activité, entreprises, rythme, délais de réponse, entonnoir.

Le secteur d'une candidature vient, dans l'ordre : de la correction de l'utilisateur
(`job_applications.sector`), du critère « Secteurs » / « Secteur » de l'offre (LinkedIn, France Travail),
du nom de l'entreprise, puis de la catégorie Adzuna. Classement par mots-clés, sans appel au LLM.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select

from getiajob.db import JobApplication, JobOffer, session_scope
from getiajob.services.applications import INTERVIEW_KINDS, STATUSES, Application

UNKNOWN = "Non renseigné"
# Familles de secteurs affichées (ordre de la légende) et couleurs
SECTORS = {
    "Conseil & ESN": "#4f46e5",
    "Éditeurs & tech": "#0891b2",
    "Finance & assurance": "#16a34a",
    "Industrie & énergie": "#ea580c",
    "BTP & immobilier": "#a16207",
    "Recherche & public": "#7c3aed",
    "Santé": "#db2777",
    "Commerce & distribution": "#ca8a04",
    "Transport & logistique": "#0d9488",
    "Médias & communication": "#e11d48",
    "RH & recrutement": "#64748b",
    UNKNOWN: "#9ca3af",
}

# (motif, secteur) — cherchés dans le libellé sans accents ; le motif trouvé le plus tôt l'emporte,
# à position égale le plus long (« construction navale » avant « construction »).
_SECTOR_RULES: list[tuple[str, str]] = [
    ("services et conseil en informatique", "Conseil & ESN"),
    ("services et conseil aux entreprises", "Conseil & ESN"),
    ("services professionnels", "Conseil & ESN"),
    ("conseil", "Conseil & ESN"),
    ("consult", "Conseil & ESN"),
    ("externalisation", "Conseil & ESN"),
    ("comptab", "Conseil & ESN"),
    ("juridique", "Conseil & ESN"),
    ("ingenierie", "Conseil & ESN"),
    ("logiciel", "Éditeurs & tech"),
    ("informatique", "Éditeurs & tech"),
    ("technologies de l'information", "Éditeurs & tech"),
    ("technologie", "Éditeurs & tech"),
    ("internet", "Éditeurs & tech"),
    ("intelligence artificielle", "Éditeurs & tech"),
    ("telecom", "Éditeurs & tech"),
    ("numerique", "Éditeurs & tech"),
    ("cybersecurite", "Éditeurs & tech"),
    ("jeux video", "Éditeurs & tech"),
    ("software", "Éditeurs & tech"),
    ("data", "Éditeurs & tech"),
    ("digital", "Éditeurs & tech"),
    ("financ", "Finance & assurance"),
    ("banque", "Finance & assurance"),
    ("bancaire", "Finance & assurance"),
    ("bank", "Finance & assurance"),
    ("assurance", "Finance & assurance"),
    ("investissement", "Finance & assurance"),
    ("capital", "Finance & assurance"),
    ("industri", "Industrie & énergie"),
    ("fabrication", "Industrie & énergie"),
    ("manufactur", "Industrie & énergie"),
    ("petrol", "Industrie & énergie"),
    ("gaz", "Industrie & énergie"),
    ("energ", "Industrie & énergie"),
    ("electricite", "Industrie & énergie"),
    ("chimi", "Industrie & énergie"),
    ("automobile", "Industrie & énergie"),
    ("aerospatial", "Industrie & énergie"),
    ("aeronautique", "Industrie & énergie"),
    ("defense", "Industrie & énergie"),
    ("construction navale", "Industrie & énergie"),
    ("electronique", "Industrie & énergie"),
    ("semi-conducteur", "Industrie & énergie"),
    ("agroalimentaire", "Industrie & énergie"),
    ("mines", "Industrie & énergie"),
    ("construction", "BTP & immobilier"),
    ("genie civil", "BTP & immobilier"),
    ("batiment", "BTP & immobilier"),
    ("immobilier", "BTP & immobilier"),
    ("architecture", "BTP & immobilier"),
    ("recherche", "Recherche & public"),
    ("administration publique", "Recherche & public"),
    ("gouvernement", "Recherche & public"),
    ("enseignement", "Recherche & public"),
    ("education", "Recherche & public"),
    ("universit", "Recherche & public"),
    ("collectivite", "Recherche & public"),
    ("fabrication de produits pharmaceutiques", "Santé"),
    ("sante", "Santé"),
    ("hopita", "Santé"),
    ("medic", "Santé"),
    ("pharma", "Santé"),
    ("biotech", "Santé"),
    ("soins", "Santé"),
    ("commerce", "Commerce & distribution"),
    ("distribution", "Commerce & distribution"),
    ("vente au detail", "Commerce & distribution"),
    ("biens de consommation", "Commerce & distribution"),
    ("retail", "Commerce & distribution"),
    ("luxe", "Commerce & distribution"),
    ("transport", "Transport & logistique"),
    ("logistique", "Transport & logistique"),
    ("ferroviaire", "Transport & logistique"),
    ("maritime", "Transport & logistique"),
    ("compagnies aeriennes", "Transport & logistique"),
    ("media", "Médias & communication"),
    ("publicite", "Médias & communication"),
    ("marketing", "Médias & communication"),
    ("edition", "Médias & communication"),
    ("divertissement", "Médias & communication"),
    ("communication", "Médias & communication"),
    ("ressources humaines", "RH & recrutement"),
    ("recrutement", "RH & recrutement"),
    ("recruit", "RH & recrutement"),
    ("interim", "RH & recrutement"),
    ("travail temporaire", "RH & recrutement"),
    ("talent", "RH & recrutement"),
]
# Catégorie Adzuna : métier de l'annonce plus que secteur de l'entreprise, donc dernier recours
_ADZUNA_CATEGORIES = {
    "emplois informatique": "Éditeurs & tech",
    "emplois consultants": "Conseil & ESN",
    "emplois comptabilite et finance": "Finance & assurance",
    "emplois banque": "Finance & assurance",
    "emplois ingenierie": "Industrie & énergie",
    "emplois sante": "Santé",
    "emplois logistique et entrepots": "Transport & logistique",
    "emplois ressources humaines": "RH & recrutement",
}
_LEGAL = {"sa", "sas", "sasu", "sarl", "se", "france", "group", "groupe", "inc", "ltd", "gmbh"}


def _fold(text: str) -> str:
    """Minuscules sans accents ni apostrophes typographiques."""
    text = unicodedata.normalize("NFKD", text.replace("’", "'")).encode("ascii", "ignore").decode()
    return text.lower()


def classify(text: str | None) -> str | None:
    """Famille de secteur d'un libellé (secteur d'offre ou nom d'entreprise), None si rien ne correspond."""
    if not text:
        return None
    folded = _fold(text)
    best: tuple[int, int, str] | None = None
    for pattern, sector in _SECTOR_RULES:
        m = re.search(r"\b" + re.escape(pattern), folded)  # début de mot : « media » ≠ « intermédiaire »
        if m and (best is None or (m.start(), -len(pattern)) < (best[0], best[1])):
            best = (m.start(), -len(pattern), sector)
    return best[2] if best else None


def sector_of(
    criteria: dict | None, company: str | None, override: str | None = None
) -> tuple[str, str | None]:
    """(famille, libellé d'origine) d'une candidature."""
    if override and override in SECTORS:
        return override, None
    criteria = criteria or {}
    raw = criteria.get("Secteurs") or criteria.get("Secteur")
    found = classify(raw)
    if found:
        return found, raw
    found = classify(company)
    if found:
        return found, raw
    category = _fold(criteria.get("Catégorie") or "").strip()
    if category in _ADZUNA_CATEGORIES:
        return _ADZUNA_CATEGORIES[category], raw
    return UNKNOWN, raw


def company_key(name: str | None) -> str:
    """Clé de regroupement d'une entreprise : « PwC France » et « PWC » comptent ensemble."""
    words = re.sub(r"[^a-z0-9]+", " ", _fold(name or "")).split()
    while len(words) > 1 and words[-1] in _LEGAL:
        words.pop()
    return " ".join(words)


# --------------------------------------------------------------------------- #
# Données
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class CockpitItem:
    app: Application
    sector: str
    sector_raw: str | None
    responded_on: date | None  # premier retour de l'entreprise (échange, entretien, refus…)
    closed_on: date | None  # date de clôture (acceptée, refusée, abandonnée)
    reached_offer: bool


def _response_date(a: Application) -> date | None:
    dates = []
    for n in a.notes:
        if n.kind in INTERVIEW_KINDS or n.kind == "feedback":
            dates.append(n.happened_on)
        elif n.kind == "status" and n.comment and f"→ {STATUSES['withdrawn']}" not in n.comment:
            dates.append(n.happened_on)  # changement de statut décidé par l'entreprise
    if not dates and a.status in ("interview", "offer", "accepted", "rejected"):
        return a.last_activity  # statut changé sans trace datée : meilleure estimation
    return min(dates) if dates else None


def _closed_date(a: Application) -> date | None:
    if a.active:
        return None
    marks = [
        n.happened_on
        for n in a.notes
        if n.kind == "status" and n.comment and f"→ {a.status_label}" in n.comment
    ]
    return max(marks) if marks else a.last_activity


def build_items(apps: list[Application], criteria: dict[int, dict]) -> list[CockpitItem]:
    items = []
    for a in apps:
        sector, raw = sector_of(criteria.get(a.id), a.company, a.sector)
        offer = a.status in ("offer", "accepted") or any(
            n.kind == "status" and n.comment and f"→ {STATUSES['offer']}" in n.comment for n in a.notes
        )
        items.append(CockpitItem(a, sector, raw, _response_date(a), _closed_date(a), offer))
    return items


def offer_criteria(user_id: int) -> dict[int, dict]:
    """Critères de l'offre de chaque candidature (secteur notamment), par identifiant de candidature."""
    with session_scope() as session:
        rows = session.execute(
            select(JobApplication.id, JobOffer.criteria)
            .join(JobOffer, JobOffer.id == JobApplication.job_id)
            .where(JobApplication.user_id == user_id)
        ).all()
        return {app_id: dict(criteria or {}) for app_id, criteria in rows}


# --------------------------------------------------------------------------- #
# Agrégats
# --------------------------------------------------------------------------- #

# Statut le plus avancé d'une entreprise (couleur du nuage)
_STATUS_RANK = {"accepted": 6, "offer": 5, "interview": 4, "applied": 3, "rejected": 2, "withdrawn": 1}


@dataclass
class CompanyStat:
    name: str
    count: int
    best_status: str
    sector: str
    titles: list[str] = field(default_factory=list)


def companies(items: list[CockpitItem]) -> list[CompanyStat]:
    groups: dict[str, list[CockpitItem]] = defaultdict(list)
    for it in items:
        groups[company_key(it.app.company) or "?"].append(it)
    stats = []
    for group in groups.values():
        names = Counter((it.app.company or "Entreprise inconnue").strip() for it in group)
        name = min(names, key=lambda n: (-names[n], len(n)))
        sectors = Counter(it.sector for it in group)
        stats.append(
            CompanyStat(
                name=name,
                count=len(group),
                best_status=max((it.app.status for it in group), key=lambda s: _STATUS_RANK.get(s, 0)),
                sector=sectors.most_common(1)[0][0],
                titles=[f"{it.app.applied_on:%d/%m} · {it.app.title}" for it in group],
            )
        )
    return sorted(stats, key=lambda c: (-c.count, _fold(c.name)))


@dataclass(frozen=True)
class GroupStat:
    label: str
    count: int
    responses: int
    interviews: int
    avg_score: float | None

    @property
    def response_rate(self) -> float:
        return self.responses / self.count if self.count else 0.0


def group_stats(items: list[CockpitItem], key) -> list[GroupStat]:
    groups: dict[str, list[CockpitItem]] = defaultdict(list)
    for it in items:
        groups[key(it)].append(it)
    out = []
    for label, group in groups.items():
        scores = [it.app.score for it in group if it.app.score is not None]
        out.append(
            GroupStat(
                label=label,
                count=len(group),
                responses=sum(1 for it in group if it.responded_on),
                interviews=sum(1 for it in group if it.app.interviews),
                avg_score=sum(scores) / len(scores) if scores else None,
            )
        )
    return sorted(out, key=lambda g: (-g.count, g.label))


def funnel(items: list[CockpitItem]) -> list[tuple[str, int]]:
    return [
        ("Candidatures", len(items)),
        ("Réponses", sum(1 for it in items if it.responded_on)),
        ("Entretiens", sum(1 for it in items if it.app.interviews or it.app.status == "interview")),
        ("Offres", sum(1 for it in items if it.reached_offer)),
        ("Acceptées", sum(1 for it in items if it.app.status == "accepted")),
    ]


def response_delays(items: list[CockpitItem]) -> list[int]:
    return [max(0, (it.responded_on - it.app.applied_on).days) for it in items if it.responded_on]


@dataclass(frozen=True)
class Rhythm:
    last_7: int
    last_30: int
    per_week: float  # moyenne hebdomadaire depuis la première candidature
    best_day: date | None
    best_day_count: int
    active_days: int
    silent: int  # candidatures actives sans aucune réponse


def rhythm(items: list[CockpitItem], today: date | None = None) -> Rhythm:
    today = today or date.today()
    days = Counter(it.app.applied_on for it in items)
    first = min(days) if days else today
    weeks = max(1.0, ((today - first).days + 1) / 7)
    best = max(days, key=lambda d: (days[d], d)) if days else None
    return Rhythm(
        last_7=sum(n for d, n in days.items() if d > today - timedelta(days=7)),
        last_30=sum(n for d, n in days.items() if d > today - timedelta(days=30)),
        per_week=len(items) / weeks,
        best_day=best,
        best_day_count=days[best] if best else 0,
        active_days=len(days),
        silent=sum(1 for it in items if it.app.active and not it.responded_on),
    )
