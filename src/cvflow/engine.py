"""The Telegram-free composition root.

``build_engine`` wires storage, knowledge, discovery and the resume tailor from a config. The bot,
the command line and the desktop and web app all run on it. Nothing here talks to the network at
build time: the LLM clients only reach out when a run happens. This module must never import
telegram, directly or indirectly.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cvflow import runs
from cvflow.analysis import JDAnalyzer
from cvflow.config import Config, ProviderConfig
from cvflow.discovery import LLM_KEY_NOTICE, DiscoveryService
from cvflow.discovery.benchmark import build_fingerprint
from cvflow.discovery.skills import load_skill_profile
from cvflow.knowledge import KnowledgeBase
from cvflow.llm import ChatClient
from cvflow.onboarding.backends import (
    GenerationBackend,
    auto_chain,
    known_roles,
    manual_chain,
)
from cvflow.onboarding.parse import parse_resumes
from cvflow.onboarding.prompt import build_prompt
from cvflow.plan import FREE, UNLIMITED, Limits, Usage
from cvflow.resume import ResumeTailor, parse_master
from cvflow.runs import DiscoverOutcome, OnboardOutcome
from cvflow.storage import ApplicationStore

__all__ = [
    "Busy",
    "Engine",
    "NotOnboardedError",
    "OnboardRunner",
    "build_engine",
    "chat_client",
    "counts_as_run",
    "frontier_provider",
]


class NotOnboardedError(RuntimeError):
    """Raised when a run is asked for before a profile and resume exist."""

    MESSAGE = (
        "cv-flow is not onboarded yet. Run `cvflow onboard <your-resume>` first, "
        "or send /onboard to the bot."
    )

    def __init__(self, message: str = MESSAGE) -> None:
        super().__init__(message)


class Busy(RuntimeError):
    """Another run of the same kind is still going."""


def chat_client(cfg: ProviderConfig) -> ChatClient:
    return ChatClient(
        base_url=cfg.base_url,
        api_key=cfg.api_key,
        model=cfg.model,
        max_requests_per_minute=cfg.max_requests_per_minute,
        seed_field="random_seed" if cfg.provider == "mistral" else "seed",
        extra_body=cfg.extra_body,
    )


def frontier_provider(fr: Any) -> ProviderConfig:
    # Frontier config carries no rate limit; 30 RPM is a conservative client-side cap.
    return ProviderConfig(fr.provider, fr.api_key, fr.base_url, fr.model, 30)


@dataclass(frozen=True)
class OnboardRunner:
    """Blocking onboarding bodies closed over config + clients (run in an executor)."""

    config: Config
    config_path: str
    tailoring: Any
    distillation: Any
    frontier: Any = None

    @property
    def manual(self) -> bool:
        return self.config.onboarding.mode == "manual"

    @property
    def profile_dir(self) -> str:
        return self.config.profile.knowledge_base_dir

    @property
    def staging_dir(self) -> str:
        return self.config.onboarding.staging_dir

    def build_prompt(self, files: list[Path], facts: dict[str, str]) -> str:
        return build_prompt(parse_resumes(list(files)).text, facts)

    def _run(
        self, files: list[Path], facts: dict[str, str], force: bool, backend: GenerationBackend,
        notify: Callable[[str], None] | None = None,
    ) -> OnboardOutcome:
        return runs.run_onboard(
            list(files),
            backend=backend,
            repo_root=".",
            user_facts=facts,
            config_path=self.config_path,
            force=force,
            attempts=self.config.onboarding.max_compile_attempts,
            notify=notify or _quiet,
        )

    def run_auto(
        self, files: list[Path], facts: dict[str, str], force: bool,
        notify: Callable[[str], None] | None = None,
    ) -> OnboardOutcome:
        backend = auto_chain(
            self.config.onboarding, self.tailoring, self.distillation, self.frontier
        )
        return self._run(files, facts, force, backend, notify)

    def run_manual(
        self, files: list[Path], facts: dict[str, str], force: bool, reply_text: str
    ) -> OnboardOutcome:
        return self._run(files, facts, force, manual_chain(lambda _p: None, lambda: reply_text))


def counts_as_run(outcome: DiscoverOutcome) -> bool:
    """False when the run could not really search: the key was rejected, every read failed, or no
    post came in at all (every site was down, or nothing is posted for these words)."""
    if LLM_KEY_NOTICE in outcome.notices:
        return False
    if not outcome.ordered_job_ids and not outcome.dropped:
        return False
    all_reads_failed = not outcome.ordered_job_ids and any(
        d.bucket == "distill failed" for d in outcome.dropped
    )
    return not all_reads_failed


@dataclass(frozen=True)
class _Pipeline:
    discovery: DiscoveryService
    tailor: ResumeTailor
    analyzer: JDAnalyzer
    summary_provider: Any


def _make_pipeline(
    config: Config, store: ApplicationStore, limits: Limits, distiller: ChatClient,
    tailoring_client: ChatClient,
) -> _Pipeline:
    try:
        knowledge = KnowledgeBase.load(
            config.profile.knowledge_base_dir, config.storage.form_fields_path
        )
    except FileNotFoundError as exc:
        raise NotOnboardedError() from exc
    roles = config.preferences.prefer_roles
    if not roles:  # setup may leave this empty; what they search for says the same
        roles = known_roles(config.discovery.search_terms)
    classic = limits is UNLIMITED  # the Telegram bot and the command line keep their behaviour
    skills_yaml = Path(config.profile.knowledge_base_dir) / "candidate_skills.yaml"
    candidate_skills, skill_synonyms = load_skill_profile(skills_yaml)
    discovery = DiscoveryService(
        store,
        search_terms=config.discovery.search_terms,
        locations=config.discovery.locations,
        sites=config.discovery.sites,
        results_wanted_per_site=config.discovery.results_wanted_per_site,
        hours_old=config.discovery.hours_old,
        exclude_title_keywords=config.preferences.exclude_title_keywords,
        min_ctc_lpa=config.preferences.min_ctc_lpa,
        country_indeed=config.discovery.country_indeed,
        linkedin_fetch_description=config.discovery.linkedin_fetch_description,
        distiller=distiller,
        fingerprint=build_fingerprint(
            prefs_text=knowledge.full_context()
            + ("" if classic else
               f"\nJobs they are looking for: {', '.join(config.discovery.search_terms)}"),
            prefer_roles=roles,
        ),
        prefer_roles=roles,
        exclude_when=config.preferences.exclude_when,
        fit_weight=config.preferences.fit_weight,
        comp_weight=config.preferences.comp_weight,
        top_ctc_lpa=config.preferences.top_ctc_lpa,
        min_fit_score=config.preferences.min_fit_score,
        max_distill_per_cohort=config.discovery.max_distill_per_cohort,
        top_n_per_cohort=config.discovery.top_n_per_cohort,
        yoe_ceiling=config.preferences.yoe_have + config.preferences.yoe_buffer,
        reconsider_discovered=config.discovery.reconsider_discovered or not limits.remember_seen,
        candidate_skills=candidate_skills,
        skill_synonyms=skill_synonyms,
        max_total=limits.jobs_per_run,
        # People starting out are taken on to learn part of the stack.
        max_missing_skill_ratio=0.75 if config.preferences.yoe_have < 2 else 0.5,
        allow_internships=config.preferences.allow_internships,
        strict_fit=not classic,
    )
    # master_tex_path points at the master.tex FILE; parse_master wants its dir root.
    master_root = Path(config.resume.master_tex_path).parent
    fact_corpus = knowledge.full_context()
    if skills_yaml.exists():
        fact_corpus += "\n" + skills_yaml.read_text(encoding="utf-8")
    try:
        master = parse_master(master_root)
    except FileNotFoundError as exc:
        raise NotOnboardedError() from exc
    tailor = ResumeTailor(
        tailoring_client,
        master,
        max_projects=config.resume.max_projects,
        fact_corpus=fact_corpus,
        rephrase=config.resume.rephrase,
        disabled_sections=config.resume.disabled_sections,
        skills=candidate_skills,
    )
    summary_provider = (
        distiller if config.discovery.drop_summary_provider == "distillation"
        else tailoring_client
    )
    return _Pipeline(discovery, tailor, JDAnalyzer(distiller), summary_provider)


def _quiet(_message: str) -> None:
    pass


@dataclass
class Engine:
    config: Config
    store: ApplicationStore
    limits: Limits
    usage: Usage
    ready: bool
    onboard: OnboardRunner
    notify: Callable[[str], None] = _quiet
    _pipeline: _Pipeline | None = field(default=None, repr=False)
    clients: tuple[Any, ...] = ()  # the AI clients, so a screen can hear when one has to wait
    _discover_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _tailor_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def _need_pipeline(self) -> _Pipeline:
        if self._pipeline is None:
            raise NotOnboardedError()
        return self._pipeline

    @property
    def writer(self) -> ChatClient:
        """The client that writes text (résumés, and what add-ons write)."""
        return chat_client(self.config.llm.tailoring)

    def discover(
        self,
        progress: Callable[[str], None] | None = None,
        on_message: Callable[[str], None] | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> DiscoverOutcome:
        """One search. Counts against the daily allowance only when it really searched."""
        pipe = self._need_pipeline()
        if not self._discover_lock.acquire(blocking=False):
            raise Busy("A search is already running. Wait for it to finish.")
        try:
            self.usage.check("run")
            cfg = self.config.discovery
            outcome = runs.run_discover(
                store=self.store,
                discovery=pipe.discovery,
                notify=on_message or self.notify,
                progress=progress,
                retention_days=cfg.retention_days,
                report_drops=cfg.summarize_drops,
                summary_provider=pipe.summary_provider,
                log_dir=cfg.log_dir,
                summary_max_chars=cfg.drop_summary_max_chars,
                summary_samples=cfg.drop_summary_samples_per_bucket,
                on_event=on_event,
            )
            if counts_as_run(outcome):
                self.usage.record("run")
            return outcome
        finally:
            self._discover_lock.release()

    def tailor(self, job_id: str) -> dict[str, str]:
        pipe = self._need_pipeline()
        if not self._tailor_lock.acquire(blocking=False):
            raise Busy("A résumé is already being tailored. Wait for it to finish.")
        try:
            self.usage.check("tailor")
            result = runs.run_tailor(
                job_id,
                store=self.store,
                tailor=pipe.tailor,
                output_dir=self.config.resume.output_dir,
                use_jd_analysis=self.config.resume.use_jd_analysis,
                analyzer=pipe.analyzer,
                notify=self.notify,
            )
            self.usage.record("tailor")
            return result
        finally:
            self._tailor_lock.release()


def build_engine(
    config: Config,
    config_path: str = "config.yaml",
    *,
    limits: Limits = FREE,
    notify: Callable[[str], None] | None = None,
) -> Engine:
    """Wire everything. ``ready`` is False until a profile and resume exist."""
    store = ApplicationStore(config.storage.db_path)
    distiller = chat_client(config.llm.distillation)
    tailoring_client = chat_client(config.llm.tailoring)
    fr = config.onboarding.frontier
    frontier = chat_client(frontier_provider(fr)) if fr is not None else None
    onboard = OnboardRunner(config, config_path, tailoring_client, distiller, frontier)
    try:
        pipeline: _Pipeline | None = _make_pipeline(
            config, store, limits, distiller, tailoring_client
        )
    except NotOnboardedError:
        pipeline = None
    return Engine(
        config, store, limits, Usage(store, limits), pipeline is not None, onboard,
        notify or _quiet, pipeline, (distiller, tailoring_client),
    )
