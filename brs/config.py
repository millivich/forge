"""Configuration loader: reads .env and config.toml, exposes a Config dataclass."""
from __future__ import annotations

import os
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from dotenv import load_dotenv
import toml

logger = logging.getLogger(__name__)


@dataclass
class ReviewConfig:
    max_questions_per_batch: int = 3
    max_issues_per_agent: int = 12
    max_patches_per_agent: int = 10
    max_review_iterations: int = 2


@dataclass
class GatesConfig:
    min_functional_requirements: int = 3
    min_success_metrics: int = 1
    min_ac_per_fr: int = 1


@dataclass
class AmbiguityConfig:
    vague_terms: List[str] = field(default_factory=lambda: [
        "ASAP", "user-friendly", "fast", "scalable", "easy", "simple",
        "quickly", "seamless", "intuitive", "robust", "flexible", "efficient",
    ])


@dataclass
class ExportConfig:
    output_dir: str = "./data/exports"


@dataclass
class Config:
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-4-6"
    database_path: str = "./data/brs.db"
    exports_path: str = "./data/exports"
    skills_path: str = "./skills"
    log_level: str = "INFO"
    review: ReviewConfig = field(default_factory=ReviewConfig)
    gates: GatesConfig = field(default_factory=GatesConfig)
    ambiguity: AmbiguityConfig = field(default_factory=AmbiguityConfig)
    export: ExportConfig = field(default_factory=ExportConfig)


def load_config(
    env_path: str = ".env",
    toml_path: str = "config.toml",
) -> Config:
    """Load configuration from .env file and config.toml, returning a Config instance."""
    load_dotenv(env_path, override=False)

    cfg = Config()

    # Load TOML overrides
    toml_file = Path(toml_path)
    if toml_file.exists():
        try:
            data = toml.load(str(toml_file))
            if "review" in data:
                r = data["review"]
                cfg.review = ReviewConfig(
                    max_questions_per_batch=r.get("max_questions_per_batch", cfg.review.max_questions_per_batch),
                    max_issues_per_agent=r.get("max_issues_per_agent", cfg.review.max_issues_per_agent),
                    max_patches_per_agent=r.get("max_patches_per_agent", cfg.review.max_patches_per_agent),
                    max_review_iterations=r.get("max_review_iterations", cfg.review.max_review_iterations),
                )
            if "gates" in data:
                g = data["gates"]
                cfg.gates = GatesConfig(
                    min_functional_requirements=g.get("min_functional_requirements", cfg.gates.min_functional_requirements),
                    min_success_metrics=g.get("min_success_metrics", cfg.gates.min_success_metrics),
                    min_ac_per_fr=g.get("min_ac_per_fr", cfg.gates.min_ac_per_fr),
                )
            if "ambiguity" in data:
                a = data["ambiguity"]
                cfg.ambiguity = AmbiguityConfig(
                    vague_terms=a.get("vague_terms", cfg.ambiguity.vague_terms),
                )
            if "export" in data:
                e = data["export"]
                cfg.export = ExportConfig(
                    output_dir=e.get("output_dir", cfg.export.output_dir),
                )
        except Exception as exc:
            logger.warning("Failed to parse config.toml: %s", exc)

    # Environment variables take highest priority
    cfg.anthropic_api_key = os.environ.get("ANTHROPIC_API_KEY", cfg.anthropic_api_key)
    cfg.llm_model = os.environ.get("LLM_MODEL", cfg.llm_model)
    cfg.database_path = os.environ.get("DATABASE_PATH", cfg.database_path)
    cfg.exports_path = os.environ.get("EXPORTS_PATH", cfg.exports_path)
    cfg.skills_path = os.environ.get("SKILLS_PATH", cfg.skills_path)
    cfg.log_level = os.environ.get("LOG_LEVEL", cfg.log_level)

    # Ensure data directories exist
    Path(cfg.database_path).parent.mkdir(parents=True, exist_ok=True)
    Path(cfg.exports_path).mkdir(parents=True, exist_ok=True)

    logging.basicConfig(level=getattr(logging, cfg.log_level.upper(), logging.INFO))

    return cfg
