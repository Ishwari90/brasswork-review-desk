"""Mocked unit and CLI tests for the OpenAI-compatible LLM drafter."""

import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brasswork.cli import main
from brasswork.llm_drafter import (
    LLMConfig,
    _extract_json_object,
    build_prompt_payload,
    draft_with_llm,
    load_llm_config,
)
from brasswork.models import LoadedApplication, RuleCheckResult
from brasswork.rules import load_areas_config

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


class _FakeHTTPResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _sample_app() -> LoadedApplication:
    return LoadedApplication(
        line_number=1,
        application_id="APP-90001",
        submitted_at=datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
        raw={
            "application_id": "APP-90001",
            "submitted_at": "2026-11-20T10:00:00+05:30",
            "channel": "web",
            "applicant": {
                "name": "Secret Person",
                "email": "secret@example.com",
                "phone": "+917000999888",
                "date_of_birth": "1995-05-05",
            },
            "guardian": None,
            "requested_areas": ["ELEC"],
            "availability": {"timezone": "Asia/Kolkata", "windows": [], "notes": "Evenings work"},
            "experience": "I solder small kits and play with Arduino boards.",
            "project_idea": "An LED lamp that reacts to music.",
            "inductions": [],
            "emergency_contact": {
                "name": "Emergency Person",
                "phone": "+917000111222",
                "relationship": "parent",
            },
        },
    )


class LLMDrafterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.areas_config = load_areas_config(DATA_DIR / "areas.json")

    def test_load_llm_config_requires_env_vars(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ValueError):
                    load_llm_config(env_path=Path(tmp) / "missing.env")

        with patch.dict(
            os.environ,
            {
                "LLM_BASE_URL": "https://api.example.com/v1/",
                "LLM_MODEL": "gpt-test",
                "LLM_API_KEY": "sk-test-123",
            },
            clear=True,
        ):
            cfg = load_llm_config()
            self.assertEqual(cfg.base_url, "https://api.example.com/v1")
            self.assertEqual(cfg.model, "gpt-test")
            self.assertEqual(cfg.api_key, "sk-test-123")

    def test_prompt_payload_excludes_pii(self) -> None:
        app = _sample_app()
        checks = [
            RuleCheckResult("APP-90001", "ELEC", "area_open", "pass", "Electronics bench is open")
        ]
        payload = build_prompt_payload(app, checks, self.areas_config)
        serialized = json.dumps(payload)
        for pii in ("Secret Person", "secret@example.com", "7000999888", "1995-05-05", "Emergency Person"):
            self.assertNotIn(pii, serialized)

    def test_sanitizes_tags_and_drops_fabricated_evidence(self) -> None:
        app = _sample_app()
        checks = [
            RuleCheckResult("APP-90001", "ELEC", "area_open", "pass", "Electronics bench is open"),
            RuleCheckResult("APP-90001", "ELEC", "availability", "unclear", "No availability windows provided"),
        ]
        cfg = LLMConfig(base_url="https://api.example.com/v1", model="gpt-test", api_key="sk-test")

        model_json = {
            "tags": ["electronics", "invented_tag", "repair"],
            "summary": "Applicant wants to build a music-reactive LED lamp.",
            "suggested_areas": [
                {"area_id": "ELEC", "reason": "Soldering and Arduino"},
                {"area_id": "BOGUS", "reason": "Should be dropped"},
            ],
            "evidence": [
                {"field": "experience", "quote": "I solder small kits"},
                {"field": "project_idea", "quote": "This quote was fabricated by the model"},
            ],
            "questions_for_staff": ["Confirm evening availability."],
            "needs_review": False,  # Should be forced True because availability check is unclear
            "review_reasons": [],
        }
        fake_resp = _FakeHTTPResponse(
            {"choices": [{"message": {"content": json.dumps(model_json)}}]}
        )

        with patch("urllib.request.urlopen", return_value=fake_resp):
            draft = draft_with_llm(app, checks, self.areas_config, cfg)

        self.assertEqual(draft["tags"], ["electronics", "repair"])
        self.assertEqual(draft["suggested_areas"], [{"area_id": "ELEC", "reason": "Soldering and Arduino"}])
        self.assertEqual(draft["evidence"], [{"field": "experience", "quote": "I solder small kits"}])
        self.assertTrue(draft["needs_review"])
        self.assertEqual(draft["drafted_by"], "llm")
        self.assertEqual(draft["model"], "gpt-test")

    def test_retries_transient_error_and_fails_clearly_when_exhausted(self) -> None:
        app = _sample_app()
        cfg = LLMConfig(
            base_url="https://api.example.com/v1",
            model="gpt-test",
            api_key="sk-test",
            max_retries=1,
        )
        ok_resp = _FakeHTTPResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "tags": ["electronics"],
                                    "summary": "Electronics project.",
                                    "suggested_areas": [],
                                    "evidence": [],
                                    "questions_for_staff": [],
                                    "needs_review": False,
                                    "review_reasons": [],
                                }
                            )
                        }
                    }
                ]
            }
        )
        err_503 = urllib.error.HTTPError(
            url="https://api.example.com/v1/chat/completions",
            code=503,
            msg="Service Unavailable",
            hdrs=None,
            fp=io.BytesIO(b"busy"),
        )

        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=[err_503, ok_resp]):
            draft = draft_with_llm(app, [], self.areas_config, cfg)
        self.assertEqual(draft["drafted_by"], "llm")

        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            with self.assertRaises(RuntimeError) as ctx:
                draft_with_llm(app, [], self.areas_config, cfg)
        self.assertIn("APP-90001", str(ctx.exception))

    def test_cli_online_mode_with_mocked_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            out_dir = Path(tmp) / "out"
            in_dir.mkdir()
            (in_dir / "areas.json").write_text((DATA_DIR / "areas.json").read_text(encoding="utf-8"), encoding="utf-8")
            (in_dir / "applications.jsonl").write_text(json.dumps(_sample_app().raw) + "\n", encoding="utf-8")

            fake_resp = _FakeHTTPResponse(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "tags": ["electronics"],
                                        "summary": "LED lamp project.",
                                        "suggested_areas": [{"area_id": "ELEC", "reason": "Soldering"}],
                                        "evidence": [{"field": "experience", "quote": "I solder small kits"}],
                                        "questions_for_staff": [],
                                        "needs_review": False,
                                        "review_reasons": [],
                                    }
                                )
                            }
                        }
                    ]
                }
            )
            env = {
                "LLM_BASE_URL": "https://api.example.com/v1",
                "LLM_MODEL": "gpt-test",
                "LLM_API_KEY": "sk-test",
            }
            with patch.dict(os.environ, env, clear=True), patch("urllib.request.urlopen", return_value=fake_resp):
                rc = main(["--input", str(in_dir), "--output", str(out_dir)])
            self.assertEqual(rc, 0)
            drafts = [json.loads(l) for l in (out_dir / "drafts.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["drafted_by"], "llm")
        self.assertEqual(drafts[0]["model"], "gpt-test")

    def test_extract_json_object_handles_fenced_nested_and_invalid_json(self) -> None:
        nested = {
            "tags": ["electronics"],
            "summary": "Nested object test.",
            "suggested_areas": [
                {"area_id": "ELEC", "reason": "Soldering"},
                {"area_id": "PRINT3D", "reason": "Enclosure"},
            ],
            "evidence": [
                {"field": "experience", "quote": "I solder small kits"},
                {"field": "project_idea", "quote": "An LED lamp"},
            ],
            "questions_for_staff": [],
            "needs_review": False,
            "review_reasons": [],
        }

        # 1. Plain JSON object
        self.assertEqual(_extract_json_object(json.dumps(nested)), nested)

        # 2. Fenced ```json with nested objects/arrays
        fenced = f"```json\n{json.dumps(nested, indent=2)}\n```"
        self.assertEqual(_extract_json_object(fenced), nested)

        # 3. Invalid JSON raises clear ValueError
        with self.assertRaises(ValueError) as ctx:
            _extract_json_object("```json\n{\"broken\": \n```")
        self.assertIn("Invalid JSON in model response", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
