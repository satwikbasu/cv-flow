"""Composition root: build the real services from config and run the bot.

``build_services`` wires storage, knowledge, discovery, the resume tailor and
the notifier into the two blocking run callables the handlers and scheduler
share. Nothing here talks to the network at build time, the LLM clients and
the notifier only reach out when a run actually happens.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from telegram.error import InvalidToken

from cvflow.analysis import JDAnalyzer
from cvflow.app.bot import build_application
from cvflow.app.commands import SETUP_HINT, Services
from cvflow.app.logs import configure_logging
from cvflow.app.notify import TelegramNotifier
from cvflow.app.scheduler import build_scheduler
from cvflow.config import Config, ProviderConfig, load_config
from cvflow.discovery import DiscoveryService
from cvflow.discovery.benchmark import build_fingerprint
from cvflow.discovery.skills import load_skill_profile
from cvflow.knowledge import KnowledgeBase
from cvflow.llm import ChatClient
from cvflow.onboarding.backends import GenerationBackend, auto_chain, manual_chain
from cvflow.onboarding.parse import parse_resumes
from cvflow.onboarding.prompt import build_prompt
from cvflow.resume import ResumeTailor, parse_master
from cvflow.runs import DiscoverOutcome, OnboardOutcome, run_discover, run_onboard, run_tailor
from cvflow.storage import ApplicationStore

__all__ = [
    "NotOnboardedError", "build_services", "build_setup_services", "load_services", "main"
]


class NotOnboardedError(RuntimeError):
    """Raised when the bot is started before a profile and resume exist."""

    MESSAGE = (
        "cv-flow is not onboarded yet. Run `cvflow onboard <your-resume>` first, "
        "or send /onboard to the bot."
    )

    def __init__(self, message: str = MESSAGE) -> None:
        super().__init__(message)


def _chat_client(cfg: ProviderConfig) -> ChatClient:
    return ChatClient(
        base_url=cfg.base_url,
        api_key=cfg.api_key,
        model=cfg.model,
        max_requests_per_minute=cfg.max_requests_per_minute,
        seed_field="random_seed" if cfg.provider == "mistral" else "seed",
        extra_body=cfg.extra_body,
    )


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
        self, files: list[Path], facts: dict[str, str], force: bool, backend: GenerationBackend
    ) -> OnboardOutcome:
        return run_onboard(
            list(files),
            backend=backend,
            repo_root=".",
            user_facts=facts,
            config_path=self.config_path,
            force=force,
            attempts=self.config.onboarding.max_compile_attempts,
        )

    def run_auto(self, files: list[Path], facts: dict[str, str], force: bool) -> OnboardOutcome:
        backend = auto_chain(
            self.config.onboarding, self.tailoring, self.distillation, self.frontier
        )
        return self._run(files, facts, force, backend)

    def run_manual(
        self, files: list[Path], facts: dict[str, str], force: bool, reply_text: str
    ) -> OnboardOutcome:
        return self._run(files, facts, force, manual_chain(lambda _p: None, lambda: reply_text))


def build_services(config: Config, config_path: str = "config.yaml") -> Services:
    store = ApplicationStore(config.storage.db_path)
    try:
        knowledge = KnowledgeBase.load(
            config.profile.knowledge_base_dir, config.storage.form_fields_path
        )
    except FileNotFoundError as exc:
        raise NotOnboardedError() from exc
    distiller = _chat_client(config.llm.distillation)
    tailoring_client = _chat_client(config.llm.tailoring)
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
            prefs_text=knowledge.full_context(), prefer_roles=config.preferences.prefer_roles
        ),
        prefer_roles=config.preferences.prefer_roles,
        exclude_when=config.preferences.exclude_when,
        fit_weight=config.preferences.fit_weight,
        comp_weight=config.preferences.comp_weight,
        top_ctc_lpa=config.preferences.top_ctc_lpa,
        min_fit_score=config.preferences.min_fit_score,
        max_distill_per_cohort=config.discovery.max_distill_per_cohort,
        top_n_per_cohort=config.discovery.top_n_per_cohort,
        yoe_ceiling=config.preferences.yoe_have + config.preferences.yoe_buffer,
        reconsider_discovered=config.discovery.reconsider_discovered,
        candidate_skills=candidate_skills,
        skill_synonyms=skill_synonyms,
    )
    notify = TelegramNotifier(config.telegram.bot_token, config.telegram.authorized_user_id)

    # master_tex_path points at the master.tex FILE; parse_master wants its dir root.
    master_root = Path(config.resume.master_tex_path).parent
    fact_corpus = knowledge.full_context()
    if skills_yaml.exists():
        fact_corpus += "\n" + skills_yaml.read_text()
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
    )
    analyzer = JDAnalyzer(distiller)
    summary_provider = (
        distiller if config.discovery.drop_summary_provider == "distillation"
        else tailoring_client
    )

    def _discover(progress: Callable[[str], None] | None = None) -> DiscoverOutcome:
        return run_discover(
            store=store,
            discovery=discovery,
            notify=notify,
            progress=progress,
            retention_days=config.discovery.retention_days,
            report_drops=config.discovery.summarize_drops,
            summary_provider=summary_provider,
            log_dir=config.discovery.log_dir,
            summary_max_chars=config.discovery.drop_summary_max_chars,
            summary_samples=config.discovery.drop_summary_samples_per_bucket,
        )

    def _tailor(job_id: str) -> dict[str, str]:
        return run_tailor(
            job_id,
            store=store,
            tailor=tailor,
            output_dir=config.resume.output_dir,
            use_jd_analysis=config.resume.use_jd_analysis,
            analyzer=analyzer,
            notify=notify,
        )

    return Services(
        store=store,
        onboard=_onboard_runner(config, config_path, tailoring_client, distiller),
        notify=notify,
        discover=_discover,
        tailor=_tailor,
        authorized_user_id=config.telegram.authorized_user_id,
    )


def _onboard_runner(
    config: Config, config_path: str, tailoring: ChatClient, distiller: ChatClient
) -> OnboardRunner:
    fr = config.onboarding.frontier
    frontier = _chat_client(_frontier_provider(fr)) if fr is not None else None
    return OnboardRunner(config, config_path, tailoring, distiller, frontier)


def _not_onboarded(*_args: Any) -> Any:
    raise NotOnboardedError()


def build_setup_services(config: Config, config_path: str = "config.yaml") -> Services:
    """Services for a fresh install: only /onboard and /help do anything yet."""
    return Services(
        store=ApplicationStore(config.storage.db_path),
        onboard=_onboard_runner(
            config,
            config_path,
            _chat_client(config.llm.tailoring),
            _chat_client(config.llm.distillation),
        ),
        notify=TelegramNotifier(config.telegram.bot_token, config.telegram.authorized_user_id),
        discover=_not_onboarded,
        tailor=_not_onboarded,
        authorized_user_id=config.telegram.authorized_user_id,
        ready=False,
    )


def _build(config_path: str) -> Services:
    config = load_config(config_path)
    try:
        return build_services(config, config_path=config_path)
    except NotOnboardedError:
        return build_setup_services(config, config_path=config_path)


# Swapped in place on reload so the handlers and the scheduler, which hold the
# same Services object, see the new pipeline. The locks stay put.
_RELOADED = ("store", "notify", "discover", "tailor", "onboard", "ready")


def load_services(config_path: str = "config.yaml") -> Services:
    """Build the bot's services, in setup mode when nothing is onboarded yet."""
    services = _build(config_path)

    def _reload() -> None:
        fresh = _build(config_path)
        for name in _RELOADED:
            setattr(services, name, getattr(fresh, name))

    services.reload = _reload
    return services


def _frontier_provider(fr: Any) -> ProviderConfig:
    # Frontier config carries no rate limit; 30 RPM is a conservative client-side cap.
    return ProviderConfig(fr.provider, fr.api_key, fr.base_url, fr.model, 30)


def main() -> None:  # pragma: no cover (the composition is tested; polling is not)
    config_path = os.environ.get("CVFLOW_CONFIG", "config.yaml")
    config = load_config(config_path)
    configure_logging(
        secrets=[
            config.telegram.bot_token,
            config.llm.distillation.api_key,
            config.llm.tailoring.api_key,
        ]
    )
    services = load_services(config_path)

    async def _start_scheduler(app: Any) -> None:
        build_scheduler(
            services,
            app.bot,
            chat_id=config.telegram.authorized_user_id,
            schedule=config.schedule,
        ).start()
        if not services.ready:
            try:
                await app.bot.send_message(config.telegram.authorized_user_id, SETUP_HINT)
            except Exception as exc:  # noqa: BLE001 (the user may not have opened the chat yet)
                logging.getLogger("cvflow.bot").warning("could not send the setup hint: %s", exc)

    application = build_application(
        config.telegram.bot_token, services, post_init=_start_scheduler
    )
    try:
        application.run_polling()
    except InvalidToken:
        # The library's own message quotes the token; keep it out of the journal.
        raise SystemExit(
            "Telegram rejected the bot token. Check telegram.bot_token in config.yaml."
        ) from None
