"""Tests for behavioral/content integrity signals: detectors, proctoring
integration, and the live WebSocket turn pipeline."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.database import crud, models
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.services import integrity as ig
from app.services import proctoring as svc
from app.routes import proctoring as routes
from app.routes import websocket as ws
from app.utils.security import create_access_token


FLUENT_SM = {
    "word_count": 60,
    "filler_count": 0,
    "filler_rate": 0.0,
    "lexical_diversity": 0.7,
    "avg_word_length": 4.5,
    "wpm": 150,
}

LONG_FLUENT_ANSWER = (
    "I designed the service around a queue based architecture where each worker "
    "consumes idempotent jobs from a durable broker, checkpoints progress after "
    "every batch, and replays failed batches from the last checkpoint so that "
    "partial failures never corrupt downstream state or duplicate side effects "
    "during recovery windows under heavy production load."
)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


def make_interview(db):
    job = crud.create_job_description(db, "QA Engineer", "Test things.", ["pytest"])
    cand = crud.create_candidate(db, "Cam Tester", "cam@example.com",
                                 "/tmp/c.pdf", ["pytest"], "Tester")
    return crud.create_interview(db, job.id, cand.id, total_questions=3)


# --- response latency ---

def test_latency_flag_long_gap_fluent_answer():
    flag = ig.response_latency_flag(60, FLUENT_SM)
    assert flag and flag["flag"] == ig.FLAG_DELAYED_FLUENT
    assert flag["severity"] == "medium"
    assert "60s" in flag["detail"]


def test_latency_flag_high_severity_over_90s():
    flag = ig.response_latency_flag(120, FLUENT_SM)
    assert flag["severity"] == "high"


def test_latency_flag_ignores_normal_gap():
    assert ig.response_latency_flag(10, FLUENT_SM) is None
    assert ig.response_latency_flag(44.9, FLUENT_SM) is None


def test_latency_flag_ignores_hesitant_answer():
    hesitant = dict(FLUENT_SM, filler_rate=6.5)
    assert ig.response_latency_flag(120, hesitant) is None


def test_latency_flag_ignores_short_answer():
    short = dict(FLUENT_SM, word_count=12)
    assert ig.response_latency_flag(120, short) is None


def test_latency_flag_handles_garbage_inputs():
    assert ig.response_latency_flag(None, FLUENT_SM) is None
    assert ig.response_latency_flag("abc", FLUENT_SM) is None
    assert ig.response_latency_flag(float("nan"), FLUENT_SM) is None
    assert ig.response_latency_flag(120, None) is None


# --- scripted / templated speech ---

def test_scripted_flag_markdown_artifacts():
    answer = "Here is my approach:\n- First step\n- Second step\n**bold** conclusion"
    flag = ig.scripted_answer_flag(answer, dict(FLUENT_SM, word_count=25))
    assert flag and flag["flag"] == ig.FLAG_SCRIPTED
    assert flag["severity"] == "high"


def test_scripted_flag_template_phrase():
    answer = ("That's a great question. " + "We leverage distributed caches and event driven patterns. " * 8)
    flag = ig.scripted_answer_flag(answer, dict(FLUENT_SM, word_count=70))
    assert flag and flag["flag"] == ig.FLAG_SCRIPTED


def test_scripted_flag_unusually_polished():
    polished = dict(FLUENT_SM, word_count=100, avg_word_length=5.5, lexical_diversity=0.7)
    flag = ig.scripted_answer_flag("word " * 100, polished)
    assert flag and flag["flag"] == ig.FLAG_SCRIPTED


def test_scripted_flag_spares_natural_speech():
    natural = dict(FLUENT_SM, word_count=50, filler_count=4, filler_rate=8.0)
    assert ig.scripted_answer_flag("Um, so I basically, you know, built the thing with Python and it worked.", natural) is None
    assert ig.scripted_answer_flag("yes", FLUENT_SM) is None
    assert ig.scripted_answer_flag("", FLUENT_SM) is None


def test_overly_polished_answer_is_a_soft_review_signal():
    metrics = {"word_count": 120, "filler_rate": 0, "lexical_diversity": 0.8, "avg_word_length": 6.0}
    flag = ig.overly_polished_answer_flag("word " * 120, metrics)
    assert flag and flag["flag"] == "overly_polished_answer"
    assert flag["severity"] == "low"


# --- answer reuse ---

def test_reuse_flag_verbatim():
    flag = ig.answer_reuse_flag(LONG_FLUENT_ANSWER, [LONG_FLUENT_ANSWER])
    assert flag and flag["flag"] == ig.FLAG_ANSWER_REUSE
    assert flag["severity"] == "high"


def test_reuse_flag_near_verbatim():
    tweaked = LONG_FLUENT_ANSWER.replace("queue based", "queue-based") + " Additionally we monitor lag."
    flag = ig.answer_reuse_flag(tweaked, [LONG_FLUENT_ANSWER])
    assert flag and flag["flag"] == ig.FLAG_ANSWER_REUSE


def test_reuse_flag_spares_distinct_answers():
    other = "My favourite debugging story involves a race condition in a payment webhook handler."
    assert ig.answer_reuse_flag(other, [LONG_FLUENT_ANSWER]) is None
    assert ig.answer_reuse_flag(LONG_FLUENT_ANSWER, []) is None
    assert ig.answer_reuse_flag("too short", [LONG_FLUENT_ANSWER]) is None


# --- weak follow-up performance ---

STRONG_PARENT = {"technical_accuracy": 8, "completeness": 8}
WEAK_CHILD = {"technical_accuracy": 3, "completeness": 3}


def test_weak_followup_score_drop():
    flag = ig.weak_follow_up_flag(STRONG_PARENT, WEAK_CHILD, LONG_FLUENT_ANSWER, "Uh, I guess it depends.")
    assert flag and flag["flag"] == ig.FLAG_WEAK_FOLLOW_UP
    assert flag["severity"] == "high"


def test_weak_followup_completeness_collapse():
    child = {"technical_accuracy": 7, "completeness": 2}
    flag = ig.weak_follow_up_flag(STRONG_PARENT, child, LONG_FLUENT_ANSWER,
                                  "Well the approach has some trade-offs that are hard to enumerate quickly here.")
    assert flag and flag["flag"] == ig.FLAG_WEAK_FOLLOW_UP


def test_weak_followup_silence():
    flag = ig.weak_follow_up_flag(STRONG_PARENT, WEAK_CHILD, LONG_FLUENT_ANSWER,
                                  "[No response — candidate was silent]")
    assert flag and flag["severity"] == "high"


def test_weak_followup_evasive():
    child = {"technical_accuracy": 6, "completeness": 6}
    flag = ig.weak_follow_up_flag(STRONG_PARENT, child, LONG_FLUENT_ANSWER,
                                  "Like I said, it just works that way.")
    assert flag and flag["flag"] == ig.FLAG_WEAK_FOLLOW_UP


def test_weak_followup_repeats_parent():
    child = {"technical_accuracy": 6, "completeness": 6}
    flag = ig.weak_follow_up_flag(STRONG_PARENT, child, LONG_FLUENT_ANSWER, LONG_FLUENT_ANSWER)
    assert flag and flag["flag"] == ig.FLAG_WEAK_FOLLOW_UP


def test_weak_followup_requires_strong_parent():
    weak_parent = {"technical_accuracy": 4, "completeness": 4}
    assert ig.weak_follow_up_flag(weak_parent, WEAK_CHILD, "short", "uh") is None
    assert ig.weak_follow_up_flag(STRONG_PARENT, STRONG_PARENT, LONG_FLUENT_ANSWER,
                                  "The trade-off is memory versus latency, and we deliberately chose lower latency for read-heavy traffic.") is None
    assert ig.weak_follow_up_flag(None, WEAK_CHILD, "", "") is None


# --- suspicious tab timing ---

def test_suspicious_tab_window():
    assert ig.suspicious_tab_flag(3)["severity"] == "high"
    assert ig.suspicious_tab_flag(15)["severity"] == "medium"
    assert ig.suspicious_tab_flag(21) is None
    assert ig.suspicious_tab_flag(-1) is None
    assert ig.suspicious_tab_flag(None) is None


# --- turn aggregation ---

def test_evaluate_turn_combines_flags():
    sm = dict(FLUENT_SM, word_count=100, avg_word_length=5.5)
    flags = ig.evaluate_turn_integrity("word " * 100, 120, sm, [])
    types = {f["flag"] for f in flags}
    assert ig.FLAG_DELAYED_FLUENT in types
    assert ig.FLAG_SCRIPTED in types


def test_evaluate_turn_skips_silence():
    assert ig.evaluate_turn_integrity("[No response — candidate was silent]", 120, FLUENT_SM, []) == []
    assert ig.evaluate_turn_integrity("", 120, FLUENT_SM, []) == []


def test_evaluate_turn_followup_uses_evals():
    flags = ig.evaluate_turn_integrity(
        "Uh, not sure really.", 5, dict(FLUENT_SM, word_count=4),
        [LONG_FLUENT_ANSWER],
        is_follow_up_turn=True,
        parent_eval=STRONG_PARENT,
        parent_answer=LONG_FLUENT_ANSWER,
        followup_eval=WEAK_CHILD,
    )
    assert any(f["flag"] == ig.FLAG_WEAK_FOLLOW_UP for f in flags)


def test_summarize_flags():
    summary = ig.summarize_flags([
        {"flag": "scripted_answer", "severity": "high"},
        {"flag": "scripted_answer", "severity": "medium"},
        {"flag": "weak_follow_up", "severity": "medium"},
    ])
    assert summary["total"] == 3
    assert summary["by_type"]["scripted_answer"] == 2
    assert summary["by_severity"]["high"] == 1


# --- proctoring service integration ---

def test_soft_flag_types_accepted_and_not_warnings():
    for ft in ig.INTEGRITY_FLAG_TYPES:
        clean = svc.normalize_event(ft, "detail", None)
        assert clean["event_type"] == ft
        assert svc.is_integrity_flag(ft)
        assert not svc.is_warning(ft)
        assert not svc.is_distracted(ft)


def test_summarize_counts_flags_and_downgrades_integrity():
    events = [{"event_type": "focused", "focus_score": 95}] * 9 + [
        {"event_type": "scripted_answer"},
    ]
    summary = svc.summarize_events(events)
    assert summary["integrity_flags"] == 1
    assert summary["flag_counts"] == {"scripted_answer": 1}
    assert summary["warnings"] == 0
    assert summary["integrity"] == "needs_review"

    many = [{"event_type": "focused", "focus_score": 95}] * 9 + [
        {"event_type": "scripted_answer"},
        {"event_type": "answer_reuse"},
        {"event_type": "weak_follow_up"},
    ]
    assert svc.summarize_events(many)["integrity"] == "flagged"


def test_empty_summary_has_zero_flags():
    summary = svc.summarize_events([])
    assert summary["integrity_flags"] == 0
    assert summary["flag_counts"] == {}
    assert summary["integrity"] == "excellent"


@pytest.mark.asyncio
async def test_soft_flags_never_auto_terminate(db):
    interview = make_interview(db)
    last = None
    for _ in range(8):
        last = await routes.report_proctor_event(
            interview.id,
            routes.ProctorEventIn(event_type="gaze_aversion", detail="looking away"),
            db,
        )
    assert last["is_warning"] is False
    assert last["warnings"] == 0
    assert last["terminated"] is False
    db.refresh(interview)
    assert interview.status != "terminated"
    summary = await routes.get_proctor_summary(interview.id, db)
    assert summary["integrity_flags"] == 8


# --- live WebSocket pipeline ---

@pytest.fixture
def ws_env(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'ws_integrity.db'}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = Session()

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    user = crud.create_user(session, "WS Candidate", "ws@example.com", "password123")
    job = crud.create_job_description(session, "Backend Engineer", "Build APIs.", ["Python"])
    cand = crud.create_candidate(session, "WS Candidate", "ws@example.com", "/tmp/ws.pdf", ["Python"], "Engineer")
    interview = crud.create_interview(
        session, job.id, cand.id, total_questions=5,
        planned_questions=[
            "Tell me about your background.",
            "Describe a system you designed.",
            "How do you handle failures?",
        ],
        user_id=user.id,
    )
    token = create_access_token({"sub": str(user.id), "email": user.email})

    class StubVoiceManager:
        calls = 0

        def __init__(self, groq_api_key):
            pass

        async def run_agent(self, transcript, context):
            StubVoiceManager.calls += 1
            if StubVoiceManager.calls == 1:
                return {
                    "evaluation": {"technical_accuracy": 8, "completeness": 8,
                                   "relevance_score": 8, "feedback": "Strong answer."},
                    "next_question": "Can you explain the trade-offs of that approach in more depth?",
                    "is_follow_up": True,
                    "is_repeat": False,
                }
            return {
                "evaluation": {"technical_accuracy": 3, "completeness": 3,
                               "relevance_score": 4, "feedback": "Thin answer."},
                "next_question": "Let us move on: describe a project you are proud of.",
                "is_follow_up": False,
                "is_repeat": False,
            }

    monkeypatch.setattr(ws, "VoiceManager", StubVoiceManager)
    monkeypatch.setattr(
        "app.services.behavioral_analysis.analyze_response",
        lambda question, answer, job_context="", audio_duration=None: {
            "speech_metrics": dict(FLUENT_SM),
            "sentiment_heuristic": {"label": "neutral", "score": 5},
            "clarity": 7, "confidence": 7,
        },
    )

    with TestClient(app) as client:
        yield client, session, interview, token

    app.dependency_overrides.pop(get_db, None)
    session.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_ws_live_integrity_flags_end_to_end(ws_env):
    client, session, interview, token = ws_env
    with client.websocket_connect(f"/ws/interview/{interview.id}?token={token}") as sock:
        first = sock.receive_json()
        assert first["next_question"]

        sock.send_json({"type": "proctor", "event_type": "tab_hidden",
                        "detail": "candidate left the interview tab"})
        ack = sock.receive_json()
        assert ack["type"] == "proctor_ack"
        assert ack["is_warn"] is True
        assert ack["warnings"] == 1
        assert ack["is_integrity_flag"] is True
        assert ack["integrity_flag"] == "suspicious_tab_switch"

        sock.send_json({"type": "text", "content": LONG_FLUENT_ANSWER,
                        "response_latency_ms": 120000})
        reply = sock.receive_json()
        flag_types = {f["flag"] for f in reply.get("integrity_flags", [])}
        assert ig.FLAG_DELAYED_FLUENT in flag_types

        sock.send_json({"type": "text", "content": "Uh, I don't know, not sure really.",
                        "response_latency_ms": 2000})
        reply2 = sock.receive_json()
        flag_types2 = {f["flag"] for f in reply2.get("integrity_flags", [])}
        assert ig.FLAG_WEAK_FOLLOW_UP in flag_types2

        for _ in range(7):
            sock.send_json({"type": "proctor", "event_type": "gaze_aversion",
                            "detail": "looking away"})
            soft_ack = sock.receive_json()
            assert soft_ack["is_warn"] is False
            assert soft_ack["warnings"] == 1

    types = [e.event_type for e in session.query(models.ProctorEvent).filter(
        models.ProctorEvent.interview_id == interview.id).all()]
    assert "suspicious_tab_switch" in types
    assert "delayed_fluent_response" in types
    assert "weak_follow_up" in types
    assert types.count("gaze_aversion") == 7

    session.refresh(interview)
    assert interview.status == "ongoing"

    trail = ws.proctor_audit_trail(interview.id)
    assert trail is not None
    flagged = [e for e in trail["events"] if e.get("integrity_flag")]
    assert {e["event_type"] for e in flagged} >= {
        "suspicious_tab_switch", "delayed_fluent_response", "weak_follow_up", "gaze_aversion",
    }


def test_ws_no_flags_for_natural_fast_answer(ws_env):
    client, session, interview, token = ws_env
    with client.websocket_connect(f"/ws/interview/{interview.id}?token={token}") as sock:
        sock.receive_json()
        sock.send_json({"type": "text",
                        "content": "Um, so I basically built a small API with FastAPI and, you know, it went pretty well overall.",
                        "response_latency_ms": 4000})
        reply = sock.receive_json()
        assert reply.get("integrity_flags") == []


# --- plagiarism count & types in summaries and the PDF report ---

def test_is_plagiarism_flag():
    assert ig.is_plagiarism_flag("answer_reuse")
    assert ig.is_plagiarism_flag("scripted_answer")
    assert not ig.is_plagiarism_flag("delayed_fluent_response")
    assert not ig.is_plagiarism_flag("gaze_aversion")
    assert not ig.is_plagiarism_flag("phone_detected")


def test_summarize_plagiarism_counts_and_types():
    summary = svc.summarize_events([
        {"event_type": "answer_reuse"},
        {"event_type": "answer_reuse"},
        {"event_type": "scripted_answer"},
        {"event_type": "gaze_aversion"},
        {"event_type": "focused", "focus_score": 90},
    ])
    assert summary["plagiarism_detections"] == 3
    assert summary["plagiarism_types"] == {"answer_reuse": 2, "scripted_answer": 1}
    assert summary["integrity_flags"] == 4


def test_summarize_plagiarism_zero_when_clean():
    summary = svc.summarize_events([{"event_type": "focused", "focus_score": 95}])
    assert summary["plagiarism_detections"] == 0
    assert summary["plagiarism_types"] == {}


def test_pdf_report_contains_plagiarism_section():
    import io
    from types import SimpleNamespace
    from pdfminer.high_level import extract_text
    from app.utils.pdf_generator import generate_interview_pdf

    evaluation = SimpleNamespace(
        overall_score=7.5, technical_score=8.0, communication_score=7.0,
        relevance_score=7.5, strengths=["Clear answers"], weaknesses=["Thin follow-ups"],
        summary="Solid session.", behavioral_summary=None,
    )
    responses = [SimpleNamespace(
        question_text="Describe a system you designed.",
        candidate_response="I designed a queue based service.",
        feedback="Good.", evaluation_score=8, behavioral_analysis=None,
    )]
    proctor_summary = svc.summarize_events([
        {"event_type": "answer_reuse"},
        {"event_type": "scripted_answer"},
        {"event_type": "scripted_answer"},
        {"event_type": "focused", "focus_score": 95},
    ])
    buf = generate_interview_pdf("Ada Lovelace", "Backend Engineer", evaluation, responses,
                                 proctor_summary=proctor_summary)
    text = extract_text(io.BytesIO(buf.getvalue()))
    assert "Plagiarism" in text
    assert "Plagiarism detections: 3" in text
    assert "Answer reuse" in text
    assert "Scripted / generated speech" in text


def test_pdf_report_plagiarism_zero_state():
    import io
    from types import SimpleNamespace
    from pdfminer.high_level import extract_text
    from app.utils.pdf_generator import generate_interview_pdf

    evaluation = SimpleNamespace(
        overall_score=8.0, technical_score=8.0, communication_score=8.0,
        relevance_score=8.0, strengths=[], weaknesses=[], summary="Clean session.",
        behavioral_summary=None,
    )
    proctor_summary = svc.summarize_events([{"event_type": "focused", "focus_score": 98}])
    buf = generate_interview_pdf("Grace Hopper", "Engineer", evaluation, [],
                                 proctor_summary=proctor_summary)
    text = extract_text(io.BytesIO(buf.getvalue()))
    assert "Plagiarism detections: 0" in text
