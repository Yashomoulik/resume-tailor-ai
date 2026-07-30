from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.jd_service import analyze_jd
from app.services.match_service import match_resume_to_jd

router = APIRouter(tags=["jobs"])


class JobAnalyzeInput(BaseModel):
    jd_text: str


class JobMatchInput(BaseModel):
    resume_data: dict
    jd_analysis: dict


@router.post("/jobs/analyze")
async def analyze_job(payload: JobAnalyzeInput):
    if not payload.jd_text.strip():
        raise HTTPException(status_code=400, detail="Job description text is required.")

    result = analyze_jd(payload.jd_text)

    print("=== JOB ANALYZE REQUEST ===")
    print(payload.dict())

    print("=== JOB ANALYZE RESPONSE ===")
    print(result)

    return {
        "message": "JD analyzed successfully",
        "jd_analysis": result,
    }


@router.post("/jobs/match")
async def match_job(payload: JobMatchInput):
    if not payload.resume_data:
        raise HTTPException(status_code=400, detail="Resume data is required.")

    if not payload.jd_analysis:
        raise HTTPException(status_code=400, detail="JD analysis is required.")

    response_dict = match_resume_to_jd(payload.resume_data, payload.jd_analysis)

    print("=== JOB MATCH REQUEST RESUME DATA ===")
    print(payload.resume_data)

    print("=== JOB MATCH REQUEST JD ANALYSIS ===")
    print(payload.jd_analysis)

    print("=== JOB MATCH RESPONSE ===")
    print(response_dict)

    return {
        "message": "Resume matched against JD successfully",
        **response_dict,
    }