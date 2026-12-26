"""Product workflow APIs: rubrics, recruiter review, practice mode, search and assessments."""
import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database import models
from app.utils.deps import get_current_user, assert_owner

router = APIRouter()

DEFAULT_ASSESSMENT_TEMPLATES = [
    {
        "title": "Build a resilient rate limiter",
        "task_type": "coding",
        "instructions": "Implement a per-user rate limiter for an API. Explain your data structure, how you handle concurrent requests, and what changes when the service runs on multiple instances. Include complexity and one failure-mode test.",
        "starter_code": "function allowRequest(userId, nowMs) {\n  // return true when the request is allowed\n}\n",
        "rubric": [{"name": "Correctness", "weight": 40}, {"name": "Concurrency and scale", "weight": 30}, {"name": "Testing", "weight": 20}, {"name": "Clarity", "weight": 10}],
    },
    {
        "title": "Prioritize a mobile onboarding roadmap",
        "task_type": "case_study",
        "instructions": "Activation fell from 42% to 31% after a new mobile signup flow shipped. Propose a two-week investigation and a six-week roadmap. State the questions you would ask, metrics you would instrument, trade-offs you would make, and how you would decide whether to roll back.",
        "starter_code": "",
        "rubric": [{"name": "Problem framing", "weight": 30}, {"name": "Evidence and metrics", "weight": 30}, {"name": "Prioritization", "weight": 25}, {"name": "Communication", "weight": 15}],
    },
    {
        "title": "Write a clear incident update",
        "task_type": "writing",
        "instructions": "Draft a customer-facing update for a 45-minute outage caused by an expired certificate. Include what happened, customer impact, current status, immediate mitigation, and the follow-up action. Keep it under 180 words and avoid unsupported promises.",
        "starter_code": "",
        "rubric": [{"name": "Accuracy", "weight": 35}, {"name": "Clarity and tone", "weight": 30}, {"name": "Actionability", "weight": 25}, {"name": "Brevity", "weight": 10}],
    },
]

class RubricIn(BaseModel):
    name: str = "Default role rubric"
    job_id: Optional[int] = None
    competencies: list = Field(default_factory=lambda: [
        {"name": "Technical skill", "weight": 35}, {"name": "Problem solving", "weight": 25},
        {"name": "Communication", "weight": 20}, {"name": "Role fit", "weight": 20},
    ])

class QuestionIn(BaseModel):
    role: str
    competency: str
    difficulty: str = "medium"
    question: str

class ReviewIn(BaseModel):
    decision: Optional[str] = None
    notes: Optional[str] = None
    status: str = "reviewed"

class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    task_type: str = "coding"
    instructions: str = Field(min_length=1, max_length=20000)
    starter_code: Optional[str] = None
    rubric: list = Field(default_factory=list)

class SubmissionIn(BaseModel):
    code: str = Field(min_length=1)
    language: str = "javascript"
    notes: Optional[str] = None

def owner_interview(db: Session, interview_id: int, user: models.User):
    interview = db.query(models.Interview).filter(models.Interview.id == interview_id).first()
    if not interview: raise HTTPException(404, "Interview not found")
    assert_owner(interview.user_id, user)
    return interview

@router.get("/rubrics")
def list_rubrics(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return db.query(models.RoleRubric).filter(models.RoleRubric.user_id == user.id).order_by(models.RoleRubric.id.desc()).all()

@router.post("/rubrics")
def create_rubric(payload: RubricIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    total = sum(float(c.get("weight", 0)) for c in payload.competencies if isinstance(c, dict))
    if abs(total - 100) > 0.1: raise HTTPException(422, "Competency weights must total 100")
    row = models.RoleRubric(user_id=user.id, name=payload.name, job_id=payload.job_id, competencies=payload.competencies)
    db.add(row); db.commit(); db.refresh(row); return row

@router.get("/question-bank")
def list_questions(role: Optional[str] = None, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    q = db.query(models.QuestionBankItem).filter(models.QuestionBankItem.user_id == user.id, models.QuestionBankItem.active == 1)
    if role: q = q.filter(models.QuestionBankItem.role.ilike(f"%{role}%"))
    return q.order_by(models.QuestionBankItem.created_at.desc()).all()

@router.post("/question-bank")
def create_question(payload: QuestionIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    data = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
    row = models.QuestionBankItem(user_id=user.id, **data)
    db.add(row); db.commit(); db.refresh(row); return row

@router.get("/review")
def review_candidates(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.Interview, models.Candidate, models.JobDescription, models.Evaluation).join(
        models.Candidate, models.Candidate.id == models.Interview.candidate_id).outerjoin(
        models.JobDescription, models.JobDescription.id == models.Interview.job_id).outerjoin(
        models.Evaluation, models.Evaluation.interview_id == models.Interview.id
    ).filter(models.Interview.user_id == user.id).order_by(models.Interview.started_at.desc()).all()
    return [{"interview_id": i.id, "candidate": c.name, "email": c.email, "role": j.title if j else None,
             "status": i.status, "review_status": i.review_status, "decision": i.recruiter_decision,
             "notes": i.recruiter_notes, "overall_score": e.overall_score if e else None} for i,c,j,e in rows]

@router.patch("/review/{interview_id}")
def update_review(interview_id: int, payload: ReviewIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    i = owner_interview(db, interview_id, user); i.review_status = payload.status
    i.recruiter_decision = payload.decision; i.recruiter_notes = payload.notes
    db.commit(); return {"ok": True, "interview_id": i.id, "status": i.review_status, "decision": i.recruiter_decision}

@router.get("/interviews/{interview_id}/search")
def search_transcript(interview_id: int, q: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    owner_interview(db, interview_id, user)
    rows = db.query(models.InterviewResponse).filter(models.InterviewResponse.interview_id == interview_id).all()
    needle = q.lower().strip()
    return [{"response_id": r.id, "question": r.question_text, "transcript": r.candidate_response,
             "match": needle in ((r.candidate_response or "") + " " + (r.question_text or "")).lower()}
            for r in rows if needle in ((r.candidate_response or "") + " " + (r.question_text or "")).lower()]

@router.post("/practice/{interview_id}/retry/{response_id}")
def retry_practice_answer(interview_id: int, response_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Return actionable coaching for a practice answer without changing assessment scores."""
    interview = owner_interview(db, interview_id, user)
    if interview.mode != "practice": raise HTTPException(400, "Retry is available only in practice mode")
    response = db.query(models.InterviewResponse).filter(models.InterviewResponse.id == response_id, models.InterviewResponse.interview_id == interview_id).first()
    if not response: raise HTTPException(404, "Answer not found")
    score = response.evaluation_score or 0
    tips = ["Lead with the situation and your specific action.", "Include a measurable result."] if score < 70 else ["Good structure—add one technical trade-off to make this stronger."]
    return {"question": response.question_text, "answer": response.candidate_response, "score": score, "tips": tips, "retry_allowed": True}

@router.post("/interviews/{interview_id}/recording")
async def upload_recording(interview_id: int, recording: UploadFile = File(...), db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    i = owner_interview(db, interview_id, user)
    if not i.consent_recording: raise HTTPException(403, "Recording consent was not provided")
    upload_dir = os.getenv("UPLOAD_DIR") or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    path = os.path.join(upload_dir, f"interview_{interview_id}_{recording.filename or 'recording.webm'}")
    with open(path, "wb") as f: f.write(await recording.read())
    i.recording_path = path; db.commit(); return {"ok": True, "recording_available": True}

@router.post("/assessments")
def create_assessment(payload: TaskIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    data = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
    row = models.AssessmentTask(user_id=user.id, **data); db.add(row); db.commit(); db.refresh(row); return row

@router.get("/assessments")
def list_assessments(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    query = db.query(models.AssessmentTask).filter(models.AssessmentTask.user_id == user.id)
    existing_titles = {title for (title,) in query.with_entities(models.AssessmentTask.title).all()}
    missing = [template for template in DEFAULT_ASSESSMENT_TEMPLATES if template["title"] not in existing_titles]
    if missing:
        # Give every account the complete starter set without duplicating
        # anything after the first request. User-created tasks are untouched.
        db.add_all([models.AssessmentTask(user_id=user.id, **template) for template in missing])
        db.commit()
    return query.order_by(models.AssessmentTask.id.desc()).all()

@router.post("/assessments/{task_id}/submissions")
def submit_assessment(task_id: int, payload: SubmissionIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    task = db.query(models.AssessmentTask).filter(models.AssessmentTask.id == task_id, models.AssessmentTask.user_id == user.id).first()
    if not task:
        raise HTTPException(404, "Assessment task not found")
    data = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
    submission = models.AssessmentSubmission(task_id=task.id, user_id=user.id, **data)
    db.add(submission); db.commit(); db.refresh(submission)
    return {"id": submission.id, "task_id": task.id, "status": submission.status, "submitted_at": submission.created_at}

@router.get("/assessments/{task_id}/submissions")
def list_submissions(task_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    task = db.query(models.AssessmentTask).filter(models.AssessmentTask.id == task_id, models.AssessmentTask.user_id == user.id).first()
    if not task:
        raise HTTPException(404, "Assessment task not found")
    return db.query(models.AssessmentSubmission).filter(models.AssessmentSubmission.task_id == task_id, models.AssessmentSubmission.user_id == user.id).order_by(models.AssessmentSubmission.id.desc()).all()

@router.get("/fairness")
def fairness_dashboard(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.Interview, models.Evaluation).outerjoin(models.Evaluation, models.Evaluation.interview_id == models.Interview.id).filter(models.Interview.user_id == user.id).all()
    scores = [e.overall_score for _, e in rows if e and e.overall_score is not None]
    by_language = {}
    for i, e in rows:
        bucket = by_language.setdefault(i.language or "en", {"count": 0, "scores": []})
        bucket["count"] += 1
        if e and e.overall_score is not None: bucket["scores"].append(e.overall_score)
    for bucket in by_language.values():
        values = bucket.pop("scores", [])
        bucket["average_score"] = round(sum(values)/len(values), 2) if values else None
    return {"total_interviews": len(rows), "scored_interviews": len(scores), "average_score": round(sum(scores)/len(scores), 2) if scores else None,
            "by_language": by_language}

@router.get("/integrations")
def integration_status(user: models.User = Depends(get_current_user)):
    """Safe capability discovery for calendar/ATS connectors; secrets stay server-side."""
    return {"calendar": {"google": bool(os.getenv("GOOGLE_CALENDAR_CLIENT_ID")), "outlook": bool(os.getenv("MICROSOFT_CLIENT_ID"))},
            "ats": {"greenhouse": bool(os.getenv("GREENHOUSE_API_KEY")), "lever": bool(os.getenv("LEVER_API_KEY")), "workday": bool(os.getenv("WORKDAY_API_URL"))},
            "webhook_endpoint": "/api/v1/features/integrations/webhook"}
