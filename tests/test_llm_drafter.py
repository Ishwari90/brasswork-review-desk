"""Mocked unit and CLI tests for the OpenAI-compatible LLM drafter."""

import email.message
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
    build_hosted_failure_draft,
    build_prompt_payload,
    call_chat_completions,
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

    def test_call_chat_completions_sends_explicit_user_agent_and_accept_headers(self) -> None:
        cfg = LLMConfig(base_url="https://api.example.com/v1", model="gpt-test", api_key="sk-secret")
        captured: dict[str, str] = {}

        def fake_urlopen(req, timeout=None):  # type: ignore[no-untyped-def]
            captured.update({k.lower(): v for k, v in req.header_items()})
            return _FakeHTTPResponse({"choices": [{"message": {"content": '{"ok": true}'}}]})

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            res = call_chat_completions(cfg, [{"role": "user", "content": "hi"}])

        self.assertEqual(res, {"ok": True})
        self.assertEqual(captured.get("user-agent"), "brasswork-review-desk/1.0")
        self.assertEqual(captured.get("accept"), "application/json")
        self.assertEqual(captured.get("content-type"), "application/json")

    def test_http_429_respects_retry_after_header_and_message_wait(self) -> None:
        cfg = LLMConfig(
            base_url="https://api.example.com/v1",
            model="gpt-test",
            api_key="sk-secret",
            max_retries=2,
        )
        ok_resp = _FakeHTTPResponse({"choices": [{"message": {"content": '{"ok": true}'}}]})

        hdrs = email.message.Message()
        hdrs["Retry-After"] = "6"
        err_429_hdr = urllib.error.HTTPError(
            url="https://api.example.com/v1/chat/completions",
            code=429,
            msg="Too Many Requests",
            hdrs=hdrs,
            fp=io.BytesIO(b"rate limit"),
        )
        err_429_msg = urllib.error.HTTPError(
            url="https://api.example.com/v1/chat/completions",
            code=429,
            msg="Too Many Requests",
            hdrs=email.message.Message(),
            fp=io.BytesIO(b'{"error": {"message": "Please try again in 7.5s."}}'),
        )

        with patch("time.sleep") as mock_sleep, patch(
            "urllib.request.urlopen", side_effect=[err_429_hdr, err_429_msg, ok_resp]
        ):
            res = call_chat_completions(cfg, [{"role": "user", "content": "hi"}])

        self.assertEqual(res, {"ok": True})
        self.assertEqual([c.args[0] for c in mock_sleep.call_args_list], [7.0, 8.5])

    def test_http_429_uses_bounded_backoff_and_does_not_retry_400_401_403(self) -> None:
        cfg = LLMConfig(
            base_url="https://api.example.com/v1",
            model="gpt-test",
            api_key="sk-secret",
            max_retries=4,
        )

        def make_429():
            return urllib.error.HTTPError(
                url="https://api.example.com/v1/chat/completions",
                code=429,
                msg="Too Many Requests",
                hdrs=email.message.Message(),
                fp=io.BytesIO(b"rate limited"),
            )

        with patch("time.sleep") as mock_sleep, patch(
            "urllib.request.urlopen", side_effect=[make_429() for _ in range(5)]
        ):
            with self.assertRaises(RuntimeError) as ctx:
                call_chat_completions(cfg, [{"role": "user", "content": "hi"}])
        self.assertIn("429", str(ctx.exception))
        self.assertEqual([c.args[0] for c in mock_sleep.call_args_list], [5.0, 10.0, 20.0, 30.0])

        for code in (400, 401, 403):
            err = urllib.error.HTTPError(
                url="https://api.example.com/v1/chat/completions",
                code=code,
                msg="Client Error",
                hdrs=email.message.Message(),
                fp=io.BytesIO(b"bad request"),
            )
            with patch("time.sleep") as mock_sleep, patch(
                "urllib.request.urlopen", side_effect=err
            ) as mock_open:
                with self.assertRaises(RuntimeError):
                    call_chat_completions(cfg, [{"role": "user", "content": "hi"}])
            self.assertEqual(mock_open.call_count, 1)
            mock_sleep.assert_not_called()

    def test_prompt_payload_sends_only_requested_area_metadata(self) -> None:
        app = _sample_app()  # requested_areas: ["ELEC"]
        payload = build_prompt_payload(app, [], self.areas_config)
        self.assertEqual([a["area_id"] for a in payload["available_areas"]], ["ELEC"])

    def test_prompt_payload_bounds_large_untrusted_text(self) -> None:
        app = _sample_app()
        app.raw["project_idea"] = "A" * 10_000
        payload = build_prompt_payload(app, [], self.areas_config)
        self.assertLessEqual(len(payload["project_idea"]), 3_000)
        self.assertIn("truncated for model prompt", payload["project_idea"])

    def test_hosted_failure_fallback_requires_human_review(self) -> None:
        cfg = LLMConfig(base_url="https://api.example.com/v1", model="gpt-test", api_key="sk-test")
        draft = build_hosted_failure_draft(_sample_app(), cfg, RuntimeError("HTTP 400"))
        self.assertEqual(draft["drafted_by"], "llm-fallback")
        self.assertEqual(draft["model"], "gpt-test")
        self.assertTrue(draft["needs_review"])
        self.assertEqual(draft["tags"], [])
        self.assertEqual(draft["suggested_areas"], [])
        self.assertIn("HTTP 400", draft["review_reasons"][0])

    def test_cli_hosted_failure_continues_and_writes_all_drafts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            out_dir = Path(tmp) / "out"
            in_dir.mkdir()
            (in_dir / "areas.json").write_text(
                (DATA_DIR / "areas.json").read_text(encoding="utf-8"), encoding="utf-8"
            )
            second = dict(_sample_app().raw)
            second["application_id"] = "APP-90002"
            second["applicant"] = dict(second["applicant"])
            second["applicant"]["name"] = "Another Person"
            second["applicant"]["email"] = "another@example.com"
            second["applicant"]["phone"] = "+917000999889"
            second["applicant"]["date_of_birth"] = "1996-06-06"
            (in_dir / "applications.jsonl").write_text(
                json.dumps(_sample_app().raw) + "\n" + json.dumps(second) + "\n",
                encoding="utf-8",
            )
            valid_draft = {
                "application_id": "APP-90002",
                "tags": ["electronics"],
                "summary": "LED lamp project.",
                "suggested_areas": [],
                "evidence": [],
                "questions_for_staff": [],
                "needs_review": False,
                "review_reasons": [],
                "drafted_by": "llm",
                "model": "gpt-test",
            }
            with patch.dict(
                os.environ,
                {
                    "LLM_BASE_URL": "https://api.example.com/v1",
                    "LLM_MODEL": "gpt-test",
                    "LLM_API_KEY": "sk-test",
                },
                clear=True,
            ), patch(
                "brasswork.cli.draft_with_llm",
                side_effect=[RuntimeError("invalid hosted response"), valid_draft],
            ):
                rc = main(["--input", str(in_dir), "--output", str(out_dir)])

            self.assertEqual(rc, 0)
            drafts = [
                json.loads(line)
                for line in (out_dir / "drafts.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(len(drafts), 2)
            self.assertEqual(drafts[0]["drafted_by"], "llm-fallback")
            self.assertTrue(drafts[0]["needs_review"])
            self.assertEqual(drafts[1]["drafted_by"], "llm")


if __name__ == "__main__":
    unittest.main()
