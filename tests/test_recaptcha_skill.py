"""Tests for the google-recaptcha-bypass skill wiring."""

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
SKILL_NAME = "google-recaptcha-bypass"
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


class TestRecaptchaRegistration:
    def test_subdir_registered(self):
        assert SKILL_NAME in REGISTERED_PROMPT_SUBDIRS

    def test_route_keywords_present(self):
        assert SKILL_NAME in AUTO_ROUTE_KEYWORDS
        assert len(AUTO_ROUTE_KEYWORDS[SKILL_NAME]) >= 5


class TestRecaptchaRouting:
    def test_recaptcha_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Solve the Google reCAPTCHA audio challenge with DrissionPage"
        ) == SKILL_NAME

    def test_scholar_blocked_task_routes(self):
        assert _empty_registry().match_skill_for_task(
            "Google Scholar blocked by CAPTCHA during scholar-search"
        ) == SKILL_NAME

    def test_unrelated_query_does_not_route(self):
        assert _empty_registry().match_skill_for_task(
            "Anatomy of the human ear"
        ) is None


class TestRecaptchaMirrors:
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
        assert f"name: {SKILL_NAME}" in text
        assert "description:" in text


class TestRecaptchaRegistryLookup:
    def test_registry_indexes_pack(self):
        registry = SkillRegistry()
        registry.prompts_dir = PROMPT_SKILL_DIR.parent
        registry.load()
        rel_paths = {s["rel_path"].replace("\\", "/") for s in registry.skills}
        assert f"{SKILL_NAME}/SKILL.md" in rel_paths

    def test_get_skill_resolves_pack_directory(self):
        content = _empty_registry().get_skill(SKILL_NAME)
        assert "reCAPTCHA" in content
        assert "DrissionPage" in content
        assert "recaptcha-solve" in content


class TestRecaptchaSpecialistWiring:
    def test_specialist_wiring(self):
        from meddraft_ai.agents import specialists
        source = inspect.getsource(specialists.RecaptchaSolverSpecialist.__init__)
        assert "google-recaptcha-bypass/SKILL.md" in source

    def test_public_export(self):
        import meddraft_ai.agents as agents
        assert hasattr(agents, "RecaptchaSolverSpecialist")

    def test_specialist_loads_context(self):
        from meddraft_ai.agents.specialists import RecaptchaSolverSpecialist
        ctx = RecaptchaSolverSpecialist().load_context(
            "Google Scholar blocked by CAPTCHA; solve the audio challenge"
        )
        assert "reCAPTCHA" in ctx
        assert "DrissionPage" in ctx


class TestRecaptchaCoreModule:
    def test_module_imports_and_exposes_api(self):
        from meddraft_ai.search import recaptcha_solver
        assert hasattr(recaptcha_solver, "RecaptchaSolver")
        assert hasattr(recaptcha_solver, "solve_url")
        assert hasattr(recaptcha_solver.RecaptchaSolver, "solve")
        assert hasattr(recaptcha_solver.RecaptchaSolver, "solveCaptcha")
        assert hasattr(recaptcha_solver.RecaptchaSolver, "get_token")

    def test_solve_url_rejects_empty_url(self):
        from meddraft_ai.search.recaptcha_solver import solve_url
        result = solve_url("")
        assert result["success"] is False
        assert "URL" in result["error"]

    def test_cli_registers_recaptcha_command(self):
        from meddraft_ai.cli import build_parser
        parser = build_parser()
        args = parser.parse_args(["refs", "recaptcha-solve", "https://example.org"])
        assert args.refs_command == "recaptcha-solve"
        assert args.url == "https://example.org"
        assert args.timeout == 7


class TestRecaptchaSkillsLock:
    def test_lock_covers_skill(self):
        locked = json.loads(
            (REPO_ROOT / "skills-lock.json").read_text(encoding="utf-8")
        )["skills"]
        entry = locked.get(SKILL_NAME)
        assert entry is not None
        assert entry["source"] == f"./.agents/skills/{SKILL_NAME}"
        assert entry["sourceType"] == "local"
        assert re.fullmatch(r"[0-9a-f]{64}", entry["computedHash"])

    def test_skill_hash_matches_content(self):
        locked = json.loads(
            (REPO_ROOT / "skills-lock.json").read_text(encoding="utf-8")
        )["skills"]
        digest = hashlib.sha256(
            (AGENT_SKILL_DIR / "SKILL.md").read_bytes()
        ).hexdigest()
        assert locked[SKILL_NAME]["computedHash"] == digest


class TestRecaptchaContent:
    def test_skill_covers_audio_workflow_and_safeguards(self):
        text = (AGENT_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for marker in (
            "DrissionPage",
            "audio challenge",
            "SpeechRecognition",
            "ffmpeg",
            "recaptcha-solve",
            "robots.txt",
            "manual/headful",
        ):
            assert marker in text, marker
