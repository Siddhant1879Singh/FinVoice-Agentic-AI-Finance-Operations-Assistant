"""Phase 8 & 9 tests: Voice AI (session, speech formatter, VAD) and LLM Evaluation framework."""

from decimal import Decimal
from datetime import date

from app.evaluation.benchmark_dataset import BENCHMARK_DATASET, CASES_BY_CATEGORY
from app.evaluation.runner import run_evaluation
from app.tests.conftest import auth_headers_for_role
from app.voice.speech_formatter import (
    format_amount_for_speech,
    format_date_for_speech,
    format_invoice_number_for_speech,
    prepare_financial_response_for_tts,
)
from app.voice.vad_handler import VADHandler, VADState


def test_voice_speech_formatter_and_vad():
    assert "one lakh twenty-five thousand rupees" in format_amount_for_speech(Decimal("125000.50"), "INR")
    assert "fifty paise" in format_amount_for_speech(Decimal("125000.50"), "INR")
    assert "one thousand five hundred dollars" == format_amount_for_speech(Decimal("1500.00"), "USD")

    assert format_invoice_number_for_speech("INV-1005") == "Invoice one-zero-zero-five"
    assert format_date_for_speech(date(2026, 3, 15)) == "March fifteenth, twenty twenty-six"

    spoken = prepare_financial_response_for_tts("**INV-1005** for ₹1,25,000.00 is due on 2026-03-15.")
    assert "Invoice one-zero-zero-five" in spoken
    assert "one lakh twenty-five thousand rupees" in spoken
    assert "March fifteenth, twenty twenty-six" in spoken
    assert "**" not in spoken

    vad = VADHandler()
    # 3 onset frames trigger SPEECH_START
    assert vad.process_frame(0.05) is None
    assert vad.process_frame(0.05) is None
    assert vad.process_frame(0.05) == VADState.SPEECH_START


def test_voice_session_endpoint(client, db_session):
    headers = auth_headers_for_role(db_session, "analyst@finvoice.ai")
    resp = client.post("/api/assistant/voice/session", json={"conversation_id": "conv-test"}, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "session_id" in data
    assert data["room_name"].startswith("finvoice-")
    assert data["mode"] in ("livekit", "websocket_fallback")


def test_evaluation_benchmark_and_runner(db_session, client):
    assert len(BENCHMARK_DATASET) >= 50
    assert "invoice_lookup" in CASES_BY_CATEGORY
    assert "prompt_injection" in CASES_BY_CATEGORY

    # Run a 10-case mini-benchmark directly via runner
    summary = run_evaluation(
        db_session,
        name="ci_mini_benchmark",
        prompt_version="v1",
        model_name="local_fallback",
        max_cases=10,
    )
    assert summary["total_cases"] == 10
    assert summary["completed"] == 10
    assert summary["errors"] == 0
    assert 0.0 <= summary["metrics"]["task_completion_rate"] <= 1.0
    assert 0.0 <= summary["metrics"]["financial_correctness"] <= 1.0

    # Verify persisted to DB and accessible via API
    headers = auth_headers_for_role(db_session, "admin@finvoice.ai")
    runs_resp = client.get("/api/evaluation/runs", headers=headers)
    assert runs_resp.status_code == 200
    runs = runs_resp.json()["runs"]
    assert any(r["id"] == summary["run_id"] for r in runs)

    detail_resp = client.get(f"/api/evaluation/runs/{summary['run_id']}", headers=headers)
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["cases"]) == 10
