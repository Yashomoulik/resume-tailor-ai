from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.jd_service import analyze_jd
from app.services.match_service import compute_strategic_gaps
from app.services.rewrite_agent_service import run_rewrite_agent
from app.services.validation_agent_service import run_validation_agent
from app.services.tex_export_service import export_tailored_tex


router = APIRouter(tags=["agents"])


class AgentRunInput(BaseModel):
    resume_data: dict
    jd_text: str


@router.post("/agents/run")
async def run_agents(payload: AgentRunInput):
    if not payload.jd_text.strip():
        raise HTTPException(status_code=400, detail="Job description text is required.")

    # Step 1: Analyze JD (~instant, no LLM)
    print("=== STEP 1: JD ANALYSIS ===")
    jd_analysis = analyze_jd(payload.jd_text)

    # Step 2: Compute strategic gap analysis (~instant, no LLM)
    print("=== STEP 2: GAP ANALYSIS ===")
    strategic_gaps = compute_strategic_gaps(payload.resume_data, jd_analysis)
    print(f"Critical missing: {strategic_gaps.get('critical_missing', [])}")

    # Step 3: Single batch rewrite — ONE LLM call for all bullets + summary
    print("=== STEP 3: BATCH REWRITE (1 LLM call) ===")
    try:
        rewrite_output = run_rewrite_agent(
            payload.resume_data,
            jd_analysis,
            validation_feedback=None,
            strategic_gaps=strategic_gaps,
        )
        print("=== REWRITE COMPLETE ===")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Rewrite failed: {str(e)}")

    # Step 4: Rule-based validation — pure Python, no LLM, runs in milliseconds
    print("=== STEP 4: RULE-BASED VALIDATION ===")
    try:
        validation_output = run_validation_agent(
            payload.resume_data,
            jd_analysis,
            rewrite_output,
        )
        print(f"Approved: {validation_output['final_decision']['approved']}")
        print(f"Issues: {validation_output['rule_issues']}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Validation failed: {str(e)}")

    # Step 5: Export to LaTeX
    print("=== STEP 5: TEX EXPORT ===")
    try:
        output_tex = export_tailored_tex(
            payload.resume_data,
            jd_analysis,
            rewrite_output,
            "tailored_resume",
        )
        print("=== TEX EXPORT COMPLETE ===")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TeX export failed: {str(e)}")

    return {
        "message": "Agents completed successfully",
        "jd_analysis": jd_analysis,
        "strategic_gaps": strategic_gaps,
        "rewrite_output": rewrite_output,
        "validation_output": validation_output,
        "output_tex": output_tex,
    }