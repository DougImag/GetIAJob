"""Configuration technique (variables d'environnement / .env) et préférences utilisateur (YAML)."""

from __future__ import annotations

import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["ollama", "openai"]
JsonMode = Literal["json_schema", "json_object"]
ReasoningEffort = Literal["", "none", "minimal", "low", "medium", "high", "xhigh", "max"]
DEFAULT_PROFILE = "default"


OPENAI_DEFAULT_URL = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"  # OVHcloud AI Endpoints


class LLMProfile(BaseModel):
    """Une configuration de LLM sélectionnable dans Admin › Paramètres.

    Toutes se déclarent dans le .env par LLM_PROFILES__<NOM>__<CHAMP>
    (ex. LLM_PROFILES__OLALA__MODEL=Olala-v1.0-mini-7A1B). La configuration « default » (utilisée tant
    qu'aucune autre n'est choisie) est LLM_PROFILES__DEFAULT__* ; à défaut, les variables LLM_*.
    """

    model_config = ConfigDict(frozen=True)  # hashable : sert de clé au cache des clients LLM

    name: str = DEFAULT_PROFILE
    label: str = ""  # libellé affiché (défaut : fournisseur et modèle)
    provider: Provider = "openai"
    model: str
    # Adresse de l'API : compatible OpenAI (défaut : OVHcloud AI Endpoints) ou serveur Ollama
    # (défaut : OLLAMA_BASE_URL). Renseignée par `llm_profiles` quand elle est vide.
    base_url: str = ""
    api_key: str = ""
    json_mode: JsonMode = "json_schema"
    reasoning_effort: ReasoningEffort = ""
    price_input: float | None = None  # par million de tokens envoyés
    price_output: float | None = None  # par million de tokens générés (raisonnement compris)
    num_ctx: int | None = None  # Ollama : taille du contexte (défaut : LLM_NUM_CTX)
    # Bloc DEFAULT seulement, communs à toutes les configurations (cf. Settings._apply_default_profile) :
    # les CV et les offres doivent être indexés par le même modèle d'embeddings, de même dimension.
    embedding_model: str | None = None
    embedding_dim: int | None = None

    @property
    def title(self) -> str:
        where = "Ollama (local)" if self.provider == "ollama" else self.base_url.split("//")[-1].split("/")[0]
        return self.label or f"{self.model} · {where}"


class Settings(BaseSettings):
    """Paramètres techniques, surchargeables par variables d'environnement (ex: LLM_MODEL)."""

    # « __ » : champs imbriqués (LLM_PROFILES__OLALA__MODEL → llm_profiles["olala"].model)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_nested_delimiter="__")

    database_url: str = "postgresql+psycopg://getiajob:getiajob@db:5432/getiajob"

    ollama_base_url: str = "http://ollama:11434"
    # Fournisseur du LLM : « ollama » (local) ou « openai » (toute API compatible OpenAI, ex. OVHcloud
    # AI Endpoints). Les embeddings restent toujours sur Ollama (EMBEDDING_MODEL).
    llm_provider: Provider = "ollama"
    llm_base_url: str = OPENAI_DEFAULT_URL  # si LLM_PROVIDER=openai
    llm_api_key: str = ""  # vide = accès anonyme (OVH : 1 requête par an et par modèle → clé indispensable)
    # Sortie structurée côté API OpenAI : « json_schema » (schéma imposé) ou « json_object » (JSON libre,
    # schéma donné dans le prompt) si le fournisseur ou le modèle refuse json_schema.
    llm_json_mode: JsonMode = "json_schema"
    llm_max_retries: int = 3  # nouvelles tentatives sur erreur réseau / 429 (API distante seulement)
    # Effort de raisonnement des modèles qui raisonnent (Olala, gpt-oss…), API distante seulement.
    # Vide = paramètre non envoyé (défaut du modèle). « low » ou « minimal » : réponses plus rapides.
    llm_reasoning_effort: ReasoningEffort = ""
    llm_model: str = "qwen2.5:7b"
    llm_temperature: float = 0.0
    llm_num_ctx: int = 8192
    llm_concurrency: int = 2  # appels LLM simultanés (analyse du CV) ; cf. OLLAMA_NUM_PARALLEL
    llm_max_tokens: int = 6144  # longueur max d'une réponse du LLM (borne un appel parti en boucle)
    llm_timeout: int = 900  # secondes max par appel au LLM (évite une analyse bloquée indéfiniment)
    # Prix par million de tokens (envoyés / générés, raisonnement compris), pour le coût estimé affiché
    # dans Admin › Supervision › Consommation IA. Vide = coût non calculé (ex. Olala ou Ollama : 0).
    llm_price_input: float | None = None
    llm_price_output: float | None = None
    llm_price_currency: str = "€"
    # Autres configurations de LLM, au choix dans Admin › Paramètres (cf. LLMProfile)
    llm_profiles: dict[str, LLMProfile] = Field(default_factory=dict)
    embedding_model: str = "nomic-embed-text"
    embedding_dim: int = 768

    @model_validator(mode="after")
    def _apply_default_profile(self) -> Settings:
        """Le bloc LLM_PROFILES__DEFAULT__* donne aussi les réglages communs : adresse d'Ollama (son
        BASE_URL s'il est sur Ollama), NUM_CTX, EMBEDDING_MODEL et EMBEDDING_DIM. Ils priment sur
        OLLAMA_BASE_URL, LLM_NUM_CTX, EMBEDDING_MODEL et EMBEDDING_DIM."""
        block = next((p for name, p in self.llm_profiles.items() if name.lower() == DEFAULT_PROFILE), None)
        if block is None:
            return self
        if block.provider == "ollama" and block.base_url:
            self.ollama_base_url = block.base_url
        self.llm_num_ctx = block.num_ctx or self.llm_num_ctx
        self.embedding_model = block.embedding_model or self.embedding_model
        self.embedding_dim = block.embedding_dim or self.embedding_dim
        return self

    preferences_file: Path = Path("config/preferences.yaml")
    output_dir: Path = Path("data/output")

    linkedin_request_delay: float = 2.5
    # Sources officielles (facultatives) : actives dès que leurs clés sont renseignées.
    francetravail_client_id: str = ""
    francetravail_client_secret: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_request_delay: float = 1.0
    # Boîte de réception des alertes e-mail (APEC…) transférées par les utilisateurs, lue en IMAP.
    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_password: str = ""
    imap_folder: str = "INBOX"
    mail_lookback_days: int = 31
    mail_delete_processed: bool = True  # supprime (corbeille) les alertes importées après traitement
    log_level: str = "INFO"
    display_timezone: str = "Europe/Paris"  # affichage des dates dans l'administration

    # Supervision (getiajob monitor) et notifications e-mail aux administrateurs
    alerts_enabled: bool = True
    alert_emails: str = ""  # destinataires séparés par des virgules ; vide = comptes administrateurs
    alert_remind_hours: int = 24  # rappel d'une alerte toujours ouverte
    smtp_host: str = ""  # vide = déduit de IMAP_HOST (imap.gmail.com → smtp.gmail.com)
    smtp_port: int = 465
    smtp_user: str = ""  # vide = IMAP_USER
    smtp_password: str = ""  # vide = IMAP_PASSWORD
    stuck_search_minutes: int = 30
    mail_stale_minutes: int = 60
    source_failure_threshold: int = 3  # échecs consécutifs d'une source avant alerte
    search_failure_rate: float = 0.5  # sur 24 h, à partir de 4 recherches
    backup_stale_hours: int = 48  # seulement si une sauvegarde a déjà été enregistrée
    adzuna_daily_quota: int = 250  # quota indicatif de la clé gratuite
    metrics_retention_days: int = 90
    offer_retention_days: int = 90

    # Interface web
    allow_signup: bool = True  # False pour fermer la création de comptes sur une instance publique
    # Adhésion sur invitation : création de compte avec un code envoyé par un administrateur
    # (le tout premier compte, sur une base vide, n'en a pas besoin).
    invite_only: bool = True
    invitation_days: int = 14  # validité d'une invitation
    public_url: str = ""  # adresse publique de l'application (lien d'invitation dans les mails)
    session_days: int = 30  # durée de la connexion persistante (« rester connecté »)


@lru_cache
def get_settings() -> Settings:
    return Settings()


def llm_profiles(settings: Settings | None = None) -> dict[str, LLMProfile]:
    """Configurations de LLM disponibles : « default » en tête, puis les autres de LLM_PROFILES.

    « default » : LLM_PROFILES__DEFAULT__* s'il est déclaré (bloc complet, il remplace alors les
    variables LLM_*), sinon les variables LLM_* (LLM_PROVIDER, LLM_MODEL…).
    """
    s = settings or get_settings()
    declared = {name.lower(): profile for name, profile in s.llm_profiles.items()}
    default = declared.pop(DEFAULT_PROFILE, None) or LLMProfile(
        name=DEFAULT_PROFILE,
        label="",
        provider=s.llm_provider,
        model=s.llm_model,
        base_url=s.llm_base_url if s.llm_provider == "openai" else "",
        api_key=s.llm_api_key,
        json_mode=s.llm_json_mode,
        reasoning_effort=s.llm_reasoning_effort,
        price_input=s.llm_price_input,
        price_output=s.llm_price_output,
    )
    profiles = {DEFAULT_PROFILE: default}
    profiles.update(sorted(declared.items()))
    return {key: _complete(key, profile, s) for key, profile in profiles.items()}


def _complete(name: str, profile: LLMProfile, s: Settings) -> LLMProfile:
    """Nom, adresse et contexte par défaut d'une configuration."""
    if profile.provider == "ollama":
        base_url = profile.base_url or s.ollama_base_url
    else:
        base_url = profile.base_url or OPENAI_DEFAULT_URL
    return profile.model_copy(
        update={"name": name, "base_url": base_url.rstrip("/"), "num_ctx": profile.num_ctx or s.llm_num_ctx}
    )


# --------------------------------------------------------------------------- #
# Préférences utilisateur (config/preferences.yaml)
# --------------------------------------------------------------------------- #

RemoteMode = Literal["on-site", "remote", "hybrid"]
ExperienceLevel = Literal["internship", "entry", "associate", "mid-senior", "director", "executive"]


class SearchPreferences(BaseModel):
    keywords: list[str] = Field(
        default_factory=list,
        description="Requêtes imposées. Vide = générées par l'agent à partir du CV.",
    )
    sources: list[str] = Field(
        default_factory=lambda: ["linkedin", "francetravail", "adzuna", "apec"],
        description="Sources interrogées (celles sans clé configurée sont ignorées).",
    )
    locations: list[str] = Field(default_factory=lambda: ["France"])
    remote: list[RemoteMode] = Field(default_factory=list)
    experience_levels: list[ExperienceLevel] = Field(default_factory=list)
    days: int = Field(default=7, ge=1, le=30)
    max_queries: int = Field(default=4, ge=1)
    max_offers_per_query: int = Field(default=50, ge=1)


class Expectations(BaseModel):
    desired_job: str = ""
    start_date: date | None = None
    description: str = ""
    min_salary: int | None = None
    contract_types: list[str] = Field(default_factory=list)
    must_have_keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    exclude_companies: list[str] = Field(default_factory=list)
    feedback: str = ""  # résumé des avis du candidat sur des offres précédentes

    def to_prompt(self) -> str:
        lines = []
        if self.desired_job.strip():
            lines.append(f"Poste recherché : {self.desired_job.strip()}")
        if self.start_date:
            lines.append(f"Date de prise de poste souhaitée : {self.start_date:%d/%m/%Y}")
        if self.description.strip():
            lines.append(self.description.strip())
        if self.min_salary:
            lines.append(f"Salaire minimum souhaité : {self.min_salary} € brut annuel")
        if self.contract_types:
            lines.append(f"Types de contrat acceptés : {', '.join(self.contract_types)}")
        if self.must_have_keywords:
            lines.append(f"Indispensable : {', '.join(self.must_have_keywords)}")
        if self.feedback.strip():
            lines.append(f"Retours du candidat sur des offres déjà proposées :\n{self.feedback.strip()}")
        return "\n".join(lines) or "Aucune attente particulière précisée."


class RankingPreferences(BaseModel):
    prefilter_top_k: int = Field(default=30, ge=1, description="Offres envoyées au LLM après tri sémantique")
    top_n: int = Field(default=20, ge=1)
    min_score: float = Field(default=60, ge=0, le=100, description="Score final minimum d'une offre retenue")
    llm_weight: float = Field(default=0.7, ge=0, le=1)
    # Avis de l'utilisateur (figés à la création de la recherche) : aucun appel LLM supplémentaire
    hidden_job_ids: list[int] = Field(default_factory=list, description="Offres écartées : exclues")
    liked_job_ids: list[int] = Field(default_factory=list, description="Offres aimées : bonus aux similaires")
    disliked_job_ids: list[int] = Field(
        default_factory=list, description="Offres écartées sur le fond : malus aux offres similaires"
    )
    seen_job_ids: list[int] = Field(
        default_factory=list, description="Offres déjà consultées (« Voir l'offre ») : exclues"
    )
    proposed_job_ids: list[int] = Field(
        default_factory=list, description="Offres déjà proposées par une recherche précédente : exclues"
    )
    feedback_points: float = Field(default=10, ge=0, le=30, description="Ajustement max du score (points)")


class Preferences(BaseModel):
    search: SearchPreferences = Field(default_factory=SearchPreferences)
    expectations: Expectations = Field(default_factory=Expectations)
    ranking: RankingPreferences = Field(default_factory=RankingPreferences)


def load_preferences(path: Path | None = None) -> Preferences:
    path = path or get_settings().preferences_file
    if not path.exists():
        return Preferences()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Preferences.model_validate(data)


def preferences_from_state(state: dict) -> Preferences:
    """Préférences passées dans l'état du graphe (interface web), sinon fichier YAML (CLI)."""
    if state.get("preferences"):
        return Preferences.model_validate(state["preferences"])
    return load_preferences()


def keyword_in(keyword: str, text: str) -> bool:
    """Recherche insensible à la casse, sur mot entier (« java » ne matche pas « javascript »)."""
    pattern = rf"(?<!\w){re.escape(keyword.lower())}(?!\w)"
    return re.search(pattern, text.lower()) is not None
