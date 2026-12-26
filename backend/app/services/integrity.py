"""Behavioral / content integrity signals — pure, dependency-free logic.

Complements the webcam proctoring service: these detectors flag *how* a
candidate answers (latency, scripted speech, answer reuse, weak follow-ups,
tab-switch timing) rather than what the camera sees. Every detector returns
either ``None`` (no signal) or a flag dict ``{"flag", "detail", "severity"}``.

Flags are soft warnings: they are persisted, surfaced live to the candidate
and recruiter, and aggregated into reports, but they never count toward the
hard-warning auto-termination policy in ``proctoring.py``.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

FLAG_DELAYED_FLUENT = "delayed_fluent_response"
FLAG_SCRIPTED = "scripted_answer"
FLAG_OVERLY_POLISHED = "overly_polished_answer"
FLAG_ANSWER_REUSE = "answer_reuse"
FLAG_WEAK_FOLLOW_UP = "weak_follow_up"
FLAG_SUSPICIOUS_TAB = "suspicious_tab_switch"
FLAG_EARLY_RESPONSE = "early_response"
FLAG_BACKGROUND_VOICE = "background_voice"
FLAG_WHISPER = "whisper_detected"
FLAG_GAZE_AVERSION = "gaze_aversion"
FLAG_LIP_SYNC = "lip_sync_mismatch"
FLAG_FROZEN_VIDEO = "frozen_video"

INTEGRITY_FLAG_TYPES = frozenset({
    FLAG_DELAYED_FLUENT,
    FLAG_SCRIPTED,
    FLAG_OVERLY_POLISHED,
    FLAG_ANSWER_REUSE,
    FLAG_WEAK_FOLLOW_UP,
    FLAG_SUSPICIOUS_TAB,
    FLAG_EARLY_RESPONSE,
    FLAG_BACKGROUND_VOICE,
    FLAG_WHISPER,
    FLAG_GAZE_AVERSION,
    FLAG_LIP_SYNC,
    FLAG_FROZEN_VIDEO,
})

PLAGIARISM_FLAG_TYPES = frozenset({
    FLAG_ANSWER_REUSE,
    FLAG_SCRIPTED,
})

PLAGIARISM_TYPE_LABELS = {
    FLAG_ANSWER_REUSE: "Answer reuse (verbatim repetition across questions)",
    FLAG_SCRIPTED: "Scripted / generated speech (templated or read-aloud text)",
}


def is_plagiarism_flag(event_type: str) -> bool:
    return isinstance(event_type, str) and event_type.strip().lower() in PLAGIARISM_FLAG_TYPES

LATENCY_SUSPECT_S = 45.0
LATENCY_HIGH_S = 90.0
LATENCY_MIN_WORDS = 40
LATENCY_MAX_FILLER_RATE = 1.0
LATENCY_MIN_DIVERSITY = 0.55

SCRIPTED_MIN_WORDS = 60
POLISHED_MIN_WORDS = 80
POLISHED_MIN_DIVERSITY = 0.65
POLISHED_MIN_WORD_LEN = 5.0

REUSE_MIN_WORDS = 25
REUSE_SIMILARITY = 0.75

FOLLOWUP_STRONG_PARENT = 7.0
FOLLOWUP_SCORE_DROP = 3.0
FOLLOWUP_COMPLETENESS_COLLAPSE = 4.0
FOLLOWUP_MIN_WORDS = 15
FOLLOWUP_REUSE_SIMILARITY = 0.6

TAB_SUSPECT_WINDOW_S = 20.0

TEMPLATE_PHRASES = (
    "that's a great question",
    "that is a great question",
    "as an ai language model",
    "as an ai",
    "in today's fast-paced",
    "in todays fast-paced",
    "it is important to note that",
    "it's important to note that",
    "i'd be happy to elaborate",
    "i would be happy to elaborate",
    "let me delve into",
    "delve deeper into",
    "leverage synergies",
    "first and foremost",
    "in conclusion, to summarize",
    "to summarize, the key points",
    "here are the key points",
    "certainly! here",
    "absolutely! here",
)

EVASIVE_PHRASES = (
    "i don't know",
    "i do not know",
    "not sure",
    "no idea",
    "as i said",
    "as i mentioned",
    "like i said",
    "like i mentioned",
    "i already explained",
    "i already told you",
    "same as before",
    "same answer",
)

_MARKDOWN_PATTERN = re.compile(r"(\*\*|##|\n\s*[-*]\s|\n\s*\d+[.)]\s)")
_WORD_PATTERN = re.compile(r"\b\w+\b")


def _flag(flag_type: str, detail: str, severity: str = "medium") -> Dict[str, str]:
    return {"flag": flag_type, "detail": detail, "severity": severity}


def _words(text: str) -> List[str]:
    return _WORD_PATTERN.findall((text or "").lower())


def _word_set(text: str) -> set:
    return set(_words(text))


def jaccard_similarity(a: str, b: str) -> float:
    """Token-set Jaccard similarity in [0, 1]; 0 when either side is empty."""
    sa, sb = _word_set(a), _word_set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _num(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:
        return default
    return v


def response_latency_flag(latency_s: Any,
                          speech_metrics: Optional[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """Long question-to-answer gap followed by an unusually fluent response.

    A slow but hesitant answer is normal thinking time; a slow answer that is
    long, filler-free and lexically rich suggests transcription-and-generation
    tooling was used during the gap.
    """
    latency = _num(latency_s, -1.0)
    if latency < LATENCY_SUSPECT_S:
        return None
    sm = speech_metrics or {}
    word_count = _num(sm.get("word_count"))
    filler_rate = _num(sm.get("filler_rate"), 100.0)
    diversity = _num(sm.get("lexical_diversity"))
    if word_count < LATENCY_MIN_WORDS:
        return None
    if filler_rate > LATENCY_MAX_FILLER_RATE:
        return None
    if diversity < LATENCY_MIN_DIVERSITY:
        return None
    severity = "high" if latency >= LATENCY_HIGH_S else "medium"
    return _flag(
        FLAG_DELAYED_FLUENT,
        f"Answer began {latency:.0f}s after the question and was unusually fluent "
        f"({word_count:.0f} words, {filler_rate:.1f}% fillers, "
        f"{diversity:.2f} lexical diversity). Possible external assistance.",
        severity,
    )


def scripted_answer_flag(answer: str,
                         speech_metrics: Optional[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """Verbatim / templated / read-aloud speech markers in a transcript."""
    text = (answer or "").strip()
    if not text:
        return None
    sm = speech_metrics or {}
    word_count = _num(sm.get("word_count"), len(_words(text)))
    if word_count < 20:
        return None

    if _MARKDOWN_PATTERN.search(text):
        return _flag(
            FLAG_SCRIPTED,
            "Answer contains written-text formatting (markdown bullets/headings) "
            "that does not occur in natural speech — likely read from generated text.",
            "high",
        )

    lower = text.lower()
    hits = [p for p in TEMPLATE_PHRASES if p in lower]
    filler_count = _num(sm.get("filler_count"))
    if hits and word_count >= SCRIPTED_MIN_WORDS and filler_count == 0:
        return _flag(
            FLAG_SCRIPTED,
            f"Templated phrasing ({', '.join(hits[:3])}) in a long, filler-free "
            f"answer ({word_count:.0f} words) — sounds scripted or generated.",
            "medium",
        )

    diversity = _num(sm.get("lexical_diversity"))
    avg_len = _num(sm.get("avg_word_length"))
    filler_rate = _num(sm.get("filler_rate"), 100.0)
    if (word_count >= POLISHED_MIN_WORDS and filler_rate == 0
            and diversity >= POLISHED_MIN_DIVERSITY and avg_len >= POLISHED_MIN_WORD_LEN):
        return _flag(
            FLAG_SCRIPTED,
            f"Unusually polished delivery: {word_count:.0f} words with zero fillers, "
            f"{diversity:.2f} lexical diversity and {avg_len:.1f} avg word length — "
            "consistent with reading a prepared/generated script.",
            "medium",
        )
    return None


def overly_polished_answer_flag(answer: str,
                                speech_metrics: Optional[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """Soft review signal for an unusually perfect, prepared-sounding answer.

    This is deliberately not a plagiarism/hard-warning flag: strong candidates
    can be articulate. It only asks the recruiter to review the turn alongside
    latency, transcript, and follow-up performance.
    """
    text = (answer or '').strip()
    sm = speech_metrics or {}
    words = _num(sm.get('word_count'), len(_words(text)))
    filler_rate = _num(sm.get('filler_rate'), 100.0)
    diversity = _num(sm.get('lexical_diversity'))
    avg_len = _num(sm.get('avg_word_length'))
    if words < 100 or filler_rate > 0 or diversity < 0.72 or avg_len < 5.5:
        return None
    return _flag(
        FLAG_OVERLY_POLISHED,
        f"Very polished answer ({words:.0f} words, no fillers, {diversity:.2f} lexical diversity) — review with the follow-up response to confirm it reflects the candidate's own understanding.",
        "low",
    )


def answer_reuse_flag(answer: str,
                      history_answers: Optional[List[str]]) -> Optional[Dict[str, str]]:
    """Near-verbatim reuse of an earlier answer for a different question."""
    words = _words(answer)
    if len(words) < REUSE_MIN_WORDS:
        return None
    for i, prev in enumerate(history_answers or []):
        if not prev or prev == answer:
            if prev == answer and len(words) >= REUSE_MIN_WORDS:
                return _flag(
                    FLAG_ANSWER_REUSE,
                    f"Answer is verbatim identical to answer #{i + 1} given for a "
                    "different question.",
                    "high",
                )
            continue
        sim = jaccard_similarity(answer, prev)
        if sim >= REUSE_SIMILARITY:
            return _flag(
                FLAG_ANSWER_REUSE,
                f"Answer reuses {sim * 100:.0f}% of the vocabulary of answer "
                f"#{i + 1} — near-verbatim repetition across different questions.",
                "high" if sim >= 0.9 else "medium",
            )
    return None


def weak_follow_up_flag(parent_eval: Optional[Dict[str, Any]],
                        followup_eval: Optional[Dict[str, Any]],
                        parent_answer: str,
                        followup_answer: str) -> Optional[Dict[str, str]]:
    """Strong initial answer followed by a weak or evasive probe response."""
    if not parent_eval or not followup_eval:
        return None
    parent_acc = _num(parent_eval.get("technical_accuracy"), -1.0)
    if parent_acc < FOLLOWUP_STRONG_PARENT:
        return None

    fu_acc = _num(followup_eval.get("technical_accuracy"), -1.0)
    parent_comp = _num(parent_eval.get("completeness"), -1.0)
    fu_comp = _num(followup_eval.get("completeness"), -1.0)

    if 0 <= fu_acc <= parent_acc - FOLLOWUP_SCORE_DROP:
        return _flag(
            FLAG_WEAK_FOLLOW_UP,
            f"Initial answer scored {parent_acc:.0f}/10 but the follow-up probe "
            f"scored {fu_acc:.0f}/10 — depth may not match the rehearsed answer.",
            "high" if fu_acc <= 3 else "medium",
        )
    if parent_comp >= FOLLOWUP_STRONG_PARENT and 0 <= fu_comp <= FOLLOWUP_COMPLETENESS_COLLAPSE:
        return _flag(
            FLAG_WEAK_FOLLOW_UP,
            f"Completeness collapsed from {parent_comp:.0f}/10 to {fu_comp:.0f}/10 "
            "when probed deeper on the same topic.",
            "medium",
        )

    text = (followup_answer or "").strip()
    lower = text.lower()
    fu_words = _words(text)
    if "[no response" in lower:
        return _flag(
            FLAG_WEAK_FOLLOW_UP,
            "Candidate went silent when probed deeper after a strong initial answer.",
            "high",
        )
    evasive = [p for p in EVASIVE_PHRASES if p in lower]
    if evasive and len(fu_words) < FOLLOWUP_MIN_WORDS * 2:
        return _flag(
            FLAG_WEAK_FOLLOW_UP,
            f"Evasive follow-up ({evasive[0]}) after a strong initial answer — "
            "candidate could not explain trade-offs or go deeper.",
            "medium",
        )
    if len(fu_words) < FOLLOWUP_MIN_WORDS and parent_answer and len(_words(parent_answer)) >= 40:
        return _flag(
            FLAG_WEAK_FOLLOW_UP,
            f"Follow-up answer was only {len(fu_words)} words after a detailed "
            f"initial answer ({len(_words(parent_answer))} words).",
            "medium",
        )
    if parent_answer and jaccard_similarity(followup_answer, parent_answer) >= FOLLOWUP_REUSE_SIMILARITY:
        return _flag(
            FLAG_WEAK_FOLLOW_UP,
            "Follow-up repeats the initial answer instead of addressing the probe "
            "(trade-offs / debugging / résumé connection).",
            "medium",
        )
    return None


def suspicious_tab_flag(seconds_since_question: Any) -> Optional[Dict[str, str]]:
    """Tab switch suspiciously soon after a question was asked."""
    secs = _num(seconds_since_question, -1.0)
    if secs < 0 or secs > TAB_SUSPECT_WINDOW_S:
        return None
    return _flag(
        FLAG_SUSPICIOUS_TAB,
        f"Candidate left the interview tab {secs:.0f}s after the question was "
        "asked — timing consistent with looking up or generating an answer.",
        "high" if secs <= 10 else "medium",
    )


def is_integrity_flag(event_type: str) -> bool:
    return isinstance(event_type, str) and event_type.strip().lower() in INTEGRITY_FLAG_TYPES


def evaluate_turn_integrity(transcript: str,
                            latency_s: Any,
                            speech_metrics: Optional[Dict[str, Any]],
                            history_answers: Optional[List[str]],
                            is_follow_up_turn: bool = False,
                            parent_eval: Optional[Dict[str, Any]] = None,
                            parent_answer: str = "",
                            followup_eval: Optional[Dict[str, Any]] = None) -> List[Dict[str, str]]:
    """Run every content-side detector for one answered turn.

    Skips silent / no-response turns: absence of an answer is already handled
    by the interview flow and must not masquerade as a scripting signal.
    """
    text = (transcript or "").strip()
    if not text or "[no response" in text.lower():
        return []
    flags: List[Dict[str, str]] = []
    for detector in (
        response_latency_flag(latency_s, speech_metrics),
        scripted_answer_flag(text, speech_metrics),
        answer_reuse_flag(text, history_answers),
        overly_polished_answer_flag(text, speech_metrics),
    ):
        if detector:
            flags.append(detector)
    if is_follow_up_turn:
        weak = weak_follow_up_flag(parent_eval, followup_eval, parent_answer, text)
        if weak:
            flags.append(weak)
    return flags


def summarize_flags(flags: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate flag dicts into counts by type and severity."""
    by_type: Dict[str, int] = {}
    by_severity: Dict[str, int] = {}
    for f in flags or []:
        ft = str(f.get("flag") or f.get("event_type") or "").lower()
        if not ft:
            continue
        by_type[ft] = by_type.get(ft, 0) + 1
        sev = str(f.get("severity") or "medium").lower()
        by_severity[sev] = by_severity.get(sev, 0) + 1
    return {
        "total": sum(by_type.values()),
        "by_type": by_type,
        "by_severity": by_severity,
    }
