"""
Tests for the ggplot-skills integration:

  * dual mirrors (.agents/skills/ggplot-skills + meddraft_ai/prompts/ggplot-skills)
  * registry registration, directory-level lookup, and auto-routing
  * specialist wiring (FigureSpecialist)
  * skills-lock entry
  * content contracts (ggplot2, themes, palettes, ggrepel, export DPI)

No network I/O. Routing tests use an empty skill index so they exercise the
keyword table deterministically.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
from pathlib import Path
from unittest.mock import MagicMock

from meddraft_ai.core.skill_registry import (
    AUTO_ROUTE_KEYWORDS,
    REGISTERED_PROMPT_SUBDIRS,
    SkillRegistry,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = "ggplot-skills"
AGENT_SKILL_DIR = REPO_ROOT / ".agents" / "skills" / SKILL_NAME
PROMPT_SKILL_DIR = REPO_ROOT / "meddraft_ai" / "prompts" / SKILL_NAME


def _empty_registry() -> SkillRegistry:
    config = MagicMock()
    config.PROMPTS_DIR = REPO_ROOT / "meddraft_ai" / "prompts"
    registry = SkillRegistry.__new__(SkillRegistry)
    registry.config = config
    registry.prompts_dir = config.PROMPTS_DIR
    registry.skills = []
    return registry


def _comparable_files(root: Path) -> set[str]:
    return {
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }


class TestGgplotRegistration:
    def test_subdir_registered(self):
        assert SKILL_NAME in REGISTERED_PROMPT_SUBDIRS

    def test_route_keywords_present(self):
        assert SKILL_NAME in AUTO_ROUTE_KEYWORDS
        assert len(AUTO_ROUTE_KEYWORDS[SKILL_NAME]) >= 5


class TestGgplotRouting:
    def test_ggplot_figure_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Create a publication-quality ggplot2 scatter plot with ggrepel labels"
        ) == SKILL_NAME

    def test_theme_and_export_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Review my ggplot code, switch to theme_minimal and export with ggsave"
        ) == SKILL_NAME

    def test_unrelated_query_does_not_route(self):
        assert _empty_registry().match_skill_for_task(
            "Anatomy of the human ear"
        ) is None


class TestGgplotMirrors:
    def test_dual_mirrors_exist(self):
        assert (AGENT_SKILL_DIR / "SKILL.md").is_file()
        assert (PROMPT_SKILL_DIR / "SKILL.md").is_file()

    def test_mirrors_have_same_file_set(self):
        assert _comparable_files(AGENT_SKILL_DIR) == _comparable_files(PROMPT_SKILL_DIR)

    def test_mirrored_files_are_identical(self):
        for rel in _comparable_files(AGENT_SKILL_DIR):
            assert (AGENT_SKILL_DIR / rel).read_bytes() == (
                PROMPT_SKILL_DIR / rel
            ).read_bytes(), rel

    def test_frontmatter_present(self):
        text = (AGENT_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        assert text.startswith("---")
        assert "name: ggplot-skills" in text
        assert "description:" in text


class TestGgplotRegistryLookup:
    def test_registry_indexes_pack(self):
        registry = SkillRegistry()
        registry.prompts_dir = PROMPT_SKILL_DIR.parent
        registry.load()
        rel_paths = {s["rel_path"].replace("\\", "/") for s in registry.skills}
        assert f"{SKILL_NAME}/SKILL.md" in rel_paths

    def test_get_skill_resolves_pack_directory(self):
        content = _empty_registry().get_skill(SKILL_NAME)
        assert "ggplot2" in content
        assert "theme_minimal" in content


class TestGgplotSpecialistWiring:
    def test_figure_specialist_wiring(self):
        from meddraft_ai.agents import specialists
        source = inspect.getsource(specialists.FigureSpecialist.__init__)
        for frag in (
            "ggplot-skills/SKILL.md",
            "figure-planner/SKILL.md",
            "figure-style/SKILL.md",
        ):
            assert frag in source, frag

    def test_public_export(self):
        import meddraft_ai.agents as agents
        assert hasattr(agents, "FigureSpecialist")

    def test_figure_specialist_loads_ggplot_context(self):
        from meddraft_ai.agents.specialists import FigureSpecialist
        ctx = FigureSpecialist().load_context(
            "Create a publication-quality ggplot2 figure"
        )
        for marker in ("ggplot2 Publication-Quality Visualization Guide", "theme_minimal"):
            assert marker in ctx, marker


class TestGgplotSkillsLock:
    def test_lock_covers_skill(self):
        locked = json.loads(
            (REPO_ROOT / "skills-lock.json").read_text(encoding="utf-8")
        )["skills"]
        entry = locked.get(SKILL_NAME)
        assert entry is not None
        assert entry["source"] == f"./.agents/skills/{SKILL_NAME}"
        assert entry["sourceType"] == "local"
        assert re.fullmatch(r"[0-9a-f]{64}", entry["computedHash"])

    def test_single_file_hash_matches_content(self):
        locked = json.loads(
            (REPO_ROOT / "skills-lock.json").read_text(encoding="utf-8")
        )["skills"]
        digest = hashlib.sha256(
            (AGENT_SKILL_DIR / "SKILL.md").read_bytes()
        ).hexdigest()
        assert locked[SKILL_NAME]["computedHash"] == digest


class TestGgplotContent:
    def test_skill_covers_visualization_principles(self):
        text = (AGENT_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for marker in (
            "theme_minimal",
            "scale_color_brewer",
            "geom_text_repel",
            "ggsave",
            "800",
        ):
            assert marker in text, marker
