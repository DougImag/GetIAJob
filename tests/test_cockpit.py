"""Cockpit des candidatures : secteurs, entreprises, entonnoir, rythme (sans base)."""

from __future__ import annotations

from datetime import date, timedelta

from getiajob.services.applications import Application, Note
from getiajob.services.cockpit import (
    UNKNOWN,
    build_items,
    classify,
    companies,
    company_key,
    funnel,
    response_delays,
    rhythm,
    sector_of,
)

TODAY = date(2026, 12, 11)


def _app(id, company="ACME", status="applied", days_ago=10, notes=(), sector=None, source=None):
    return Application(
        id=id,
        job_id=id,
        title=f"Poste {id}",
        company=company,
        location=None,
        url=None,
        source=source,
        status=status,
        applied_on=TODAY - timedelta(days=days_ago),
        next_step=None,
        next_step_on=None,
        notes=list(notes),
        sector=sector,
    )


def test_classify_linkedin_sectors():
    assert classify("Services et conseil en informatique") == "Conseil & ESN"
    assert classify("Services financiers") == "Finance & assurance"
    assert classify("Développement de logiciels") == "Éditeurs & tech"
    assert classify("Fabrication pour l’aérospatiale et la défense") == "Industrie & énergie"
    # « construction navale » (industrie) l'emporte sur « construction » (BTP)
    assert classify("Construction navale") == "Industrie & énergie"
    assert classify("Construction et Génie civil") == "BTP & immobilier"
    assert classify("Services de recherche") == "Recherche & public"
    # le premier secteur cité l'emporte
    assert classify("Industrie manufacturière et Intelligence artificielle") == "Industrie & énergie"
    # début de mot seulement : « intermédiaire » n'est pas « média »
    assert classify("Intermédiaires divers") is None


def test_sector_of_fallbacks_and_override():
    assert sector_of({"Secteurs": "Services financiers"}, "Natixis") == (
        "Finance & assurance",
        "Services financiers",
    )
    assert sector_of({}, "Générale Europe Consultants")[0] == "Conseil & ESN"
    assert sector_of({"Catégorie": "Emplois Informatique"}, "MIDOPS")[0] == "Éditeurs & tech"
    assert sector_of({}, "Collective.work") == (UNKNOWN, None)
    assert sector_of({"Secteurs": "Services financiers"}, "X", override="Santé") == ("Santé", None)
    assert sector_of({"Secteurs": "Services financiers"}, "X", override="Inconnu")[0] == "Finance & assurance"


def test_company_key_merges_variants():
    assert company_key("PwC France") == company_key("PWC") == "pwc"
    assert company_key("Société Générale SA") == "societe generale"
    assert company_key("France") == "france"  # un nom réduit à un mot n'est jamais vidé


def test_companies_counts_and_best_status():
    apps = [
        _app(1, "Deloitte", "rejected"),
        _app(2, "DELOITTE", "interview"),
        _app(3, "EY"),
    ]
    stats = companies(build_items(apps, {}))
    assert [(c.name, c.count, c.best_status) for c in stats] == [
        ("Deloitte", 2, "interview"),
        ("EY", 1, "applied"),
    ]


def test_funnel_and_response_delay():
    apps = [
        _app(1, notes=[Note(1, "interview_hr", TODAY - timedelta(days=6), None)], status="interview"),
        _app(2, status="rejected", notes=[Note(2, "status", TODAY - timedelta(days=8), "Postulé → Refusée")]),
        _app(3, status="withdrawn", notes=[Note(3, "status", TODAY, "Postulé → Abandonnée")]),
        _app(4, status="offer", notes=[Note(4, "status", TODAY, "Entretiens en cours → Offre reçue")]),
        _app(5),
    ]
    items = build_items(apps, {})
    assert dict(funnel(items)) == {
        "Candidatures": 5,
        "Réponses": 3,  # l'abandon n'est pas une réponse de l'entreprise
        "Entretiens": 1,
        "Offres": 1,
        "Acceptées": 0,
    }
    assert sorted(response_delays(items)) == [2, 4, 10]
    closed = {it.app.id: it.closed_on for it in items}
    assert closed[2] == TODAY - timedelta(days=8) and closed[1] is None


def test_rhythm():
    apps = [_app(1, days_ago=1), _app(2, days_ago=1), _app(3, days_ago=20), _app(4, days_ago=27)]
    r = rhythm(build_items(apps, {}), TODAY)
    assert (r.last_7, r.last_30, r.active_days) == (2, 4, 3)
    assert r.best_day == TODAY - timedelta(days=1) and r.best_day_count == 2
    assert r.per_week == 1.0  # 4 candidatures sur 4 semaines
    assert r.silent == 4
