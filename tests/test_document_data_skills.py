"""
Tests for the document/spreadsheet and quantitative-analysis skill packs:

  * docx   — Word creation/editing, tracked changes, comments, OOXML
  * xlsx   — spreadsheet analysis, formula-safe editing, recalculation
  * data-analyst, biostatistician-expert, advanced-biostatistics
  * endnote-cwyw, file-organizer

Covers dual mirrors (.agents/skills + meddraft_ai/prompts), registry
registration, directory-level lookup, auto-routing, specialist wiring,
skills-lock coverage, and content contracts. No network I/O; routing tests
use an empty skill index so the keyword table is exercised deterministically.
"""

from __future__ import annotations

import ast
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
AGENT_SKILLS = REPO_ROOT / ".agents" / "skills"
PROMPT_SKILLS = REPO_ROOT / "meddraft_ai" / "prompts"

SKILL_NAMES = [
    "docx",
    "xlsx",
    "data-analyst",
    "biostatistician-expert",
    "advanced-biostatistics",
    "endnote-cwyw",
    "file-organizer",
]


def _empty_registry() -> SkillRegistry:
    config = MagicMock()
    config.PROMPTS_DIR = PROMPT_SKILLS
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


def test_no_pycache_in_mirrors():
    """Guard against accidentally copying __pycache__ into the mirrors."""
    for name in SKILL_NAMES:
        assert not list((AGENT_SKILLS / name).rglob("*.pyc"))


class TestRegistration:
    def test_subdirs_registered(self):
        for name in SKILL_NAMES:
            assert name in REGISTERED_PROMPT_SUBDIRS, name

    def test_route_keywords_present(self):
        for name in SKILL_NAMES:
            assert name in AUTO_ROUTE_KEYWORDS, name
            assert len(AUTO_ROUTE_KEYWORDS[name]) >= 5, name


class TestMirrors:
    def test_dual_mirrors_exist(self):
        for name in SKILL_NAMES:
            assert (AGENT_SKILLS / name / "SKILL.md").is_file(), name
            assert (PROMPT_SKILLS / name / "SKILL.md").is_file(), name

    def test_mirrors_have_same_file_set(self):
        for name in SKILL_NAMES:
            assert _comparable_files(AGENT_SKILLS / name) == _comparable_files(
                PROMPT_SKILLS / name
            ), name

    def test_mirrored_files_are_identical(self):
        for name in SKILL_NAMES:
            for rel in _comparable_files(AGENT_SKILLS / name):
                assert (AGENT_SKILLS / name / rel).read_bytes() == (
                    PROMPT_SKILLS / name / rel
                ).read_bytes(), f"{name}/{rel}"

    def test_frontmatter_present(self):
        for name in SKILL_NAMES:
            text = (AGENT_SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
            assert text.startswith("---"), name
            assert "name:" in text.split("---")[1], name
            assert "description:" in text.split("---")[1], name

    def test_no_known_mojibake(self):
        """Vendored UTF-8 must not carry double-encoded accents/symbols."""
        for name in SKILL_NAMES:
            text = (AGENT_SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
            for marker in ("Ã©", "â€", "Ï‡", "Î·", "Â²"):
                assert marker not in text, f"{name}: {marker}"


class TestRouting:
    def test_docx_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Apply tracked changes and add comments to this Word document"
        ) == "docx"

    def test_xlsx_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Create an Excel workbook with formulas and recalculate formulas"
        ) == "xlsx"

    def test_data_analysis_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Run descriptive statistics and build Table 1 from the cleaned dataset"
        ) == "data-analyst"

    def test_test_selection_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Which statistical test should I use? Check Shapiro-Wilk and Levene assumptions"
        ) == "biostatistician-expert"

    def test_advanced_methods_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Use multiple imputation with Rubin's rules and draw a forest plot"
        ) == "advanced-biostatistics"

    def test_endnote_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "My Endnote library has unformatted citations; fix the CWYW fields"
        ) == "endnote-cwyw"

    def test_file_organization_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Find duplicate files and clean up my Downloads folder"
        ) == "file-organizer"


class TestRegistryLookup:
    def test_registry_indexes_new_packs(self):
        registry = SkillRegistry()
        registry.prompts_dir = PROMPT_SKILLS
        registry.load()
        rel_paths = {s["rel_path"].replace("\\", "/") for s in registry.skills}
        for name in SKILL_NAMES:
            assert f"{name}/SKILL.md" in rel_paths, name

    def test_get_skill_resolves_each_pack(self):
        registry = _empty_registry()
        for name in SKILL_NAMES:
            content = registry.get_skill(name)
            assert content.strip(), name


class TestSpecialistWiring:
    def test_data_analysis_specialist(self):
        from meddraft_ai.agents import specialists
        source = inspect.getsource(specialists.DataAnalysisSpecialist.__init__)
        for frag in (
            "data-analyst/SKILL.md",
            "biostatistician-expert/SKILL.md",
            "advanced-biostatistics/SKILL.md",
            "xlsx/SKILL.md",
        ):
            assert frag in source, frag

    def test_document_tools_specialist(self):
        from meddraft_ai.agents import specialists
        source = inspect.getsource(specialists.DocumentToolsSpecialist.__init__)
        for frag in ("docx/SKILL.md", "xlsx/SKILL.md", "file-organizer/SKILL.md"):
            assert frag in source, frag

    def test_references_specialist_carries_endnote(self):
        from meddraft_ai.agents import specialists
        source = inspect.getsource(specialists.ReferencesSpecialist.__init__)
        assert "endnote-cwyw/SKILL.md" in source

    def test_public_exports(self):
        import meddraft_ai.agents as agents
        assert hasattr(agents, "DataAnalysisSpecialist")
        assert hasattr(agents, "DocumentToolsSpecialist")

    def test_data_analysis_context_loads_core_packs(self):
        from meddraft_ai.agents.specialists import DataAnalysisSpecialist
        ctx = DataAnalysisSpecialist().load_context("Analyze this clinical dataset")
        for marker in ("Data Analyst Specialist", "Statistical Test Selection",
                       "Multiple Imputation"):
            assert marker in ctx, marker


class TestSkillsLock:
    def test_lock_covers_new_skills(self):
        locked = json.loads(
            (REPO_ROOT / "skills-lock.json").read_text(encoding="utf-8")
        )["skills"]
        for name in SKILL_NAMES:
            entry = locked.get(name)
            assert entry is not None, name
            assert entry["source"] == f"./.agents/skills/{name}", name
            assert entry["sourceType"] == "local", name
            assert re.fullmatch(r"[0-9a-f]{64}", entry["computedHash"]), name

    def test_single_file_hash_matches_content(self):
        """Single-file skills are pinned by sha256 of SKILL.md (npx behaviour)."""
        locked = json.loads(
            (REPO_ROOT / "skills-lock.json").read_text(encoding="utf-8")
        )["skills"]
        for name in ("file-organizer", "advanced-biostatistics", "endnote-cwyw",
                     "biostatistician-expert", "data-analyst"):
            digest = hashlib.sha256(
                (AGENT_SKILLS / name / "SKILL.md").read_bytes()
            ).hexdigest()
            assert locked[name]["computedHash"] == digest, name


class TestContentContracts:
    def test_docx_pack_covers_editing_features(self):
        text = (AGENT_SKILLS / "docx" / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("tracked changes", "comments", "ooxml", "docx-js.md"):
            assert marker.lower() in text.lower(), marker

    def test_xlsx_pack_and_recalc_script(self):
        text = (AGENT_SKILLS / "xlsx" / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("openpyxl", "pandas", "recalc.py", "=SUM("):
            assert marker in text, marker
        script = AGENT_SKILLS / "xlsx" / "recalc.py"
        assert script.is_file()
        ast.parse(script.read_text(encoding="utf-8"))

    def test_endnote_pack_covers_plain_text_recovery(self):
        text = (AGENT_SKILLS / "endnote-cwyw" / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("CWYW", "Unformatted Citations", "PubMed"):
            assert marker in text, marker

    def test_biostatistics_packs_cover_methods(self):
        test_matrix = (
            AGENT_SKILLS / "biostatistician-expert" / "SKILL.md"
        ).read_text(encoding="utf-8")
        for marker in ("Mann-Whitney", "Kruskal-Wallis", "Shapiro-Wilk", "NNT"):
            assert marker in test_matrix, marker
        advanced = (
            AGENT_SKILLS / "advanced-biostatistics" / "SKILL.md"
        ).read_text(encoding="utf-8")
        for marker in ("mice", "matchit", "metabin", "Egger"):
            assert marker in advanced, marker

    def test_data_analyst_pack_is_honest_about_missing_cli(self):
        text = (AGENT_SKILLS / "data-analyst" / "SKILL.md").read_text(encoding="utf-8")
        assert "Portability note" in text
        assert "Apache" in text or "agent_core" in text
