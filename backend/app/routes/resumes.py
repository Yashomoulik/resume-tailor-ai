from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services.file_service import save_upload_file
from app.services.latex_service import parse_latex_resume

router = APIRouter(tags=["resumes"])


@router.post("/resumes/upload")
async def upload_resume(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    try:
        saved_path = await save_upload_file(file)

        raw_preview = ""
        resume_data = {}

        if file.filename.lower().endswith(".tex"):
            raw_text = Path(saved_path).read_text(encoding="utf-8", errors="ignore")
            raw_preview = raw_text[:2000]
            resume_data = parse_latex_resume(saved_path)
        else:
            raise HTTPException(
                status_code=400,
                detail="Unsupported resume format. Only .tex is supported in this route.",
            )

        return {
            "filename": file.filename,
            "content_type": file.content_type,
            "saved_path": saved_path,
            "message": "Resume uploaded successfully",
            "raw_preview": raw_preview,
            "resume_data": resume_data,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Resume processing failed: {str(e)}",
        )