"""
=============================================================
  ANALYSIS & REVISION ROUTER — backend/routers/analysis.py
=============================================================
Endpoints:
  - GET  /api/analysis/{doc_id}            (Get or run deep analysis)
  - GET  /api/compliance/{doc_id}          (Get or run compliance audit)
  - POST /api/revisions/apply              (Apply approved revisions & create DOCX)
  - GET  /api/revisions/{filename}         (Download generated DOCX file)
  - GET  /api/revisions/history/{doc_id}   (List past revision versions)
=============================================================
"""

import json
import logging
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from backend.config import REVISIONS_DIR
from backend.models.schemas import (
    ApplyRevisionsRequest,
    ComplianceReport,
    DocumentAnalysisReport,
    RevisionVersionInfo,
)
from backend.services.analysis_service import (
    analyze_technical_document,
    apply_revisions_and_generate_docx,
    evaluate_compliance,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/analysis/{document_id}",
    response_model=DocumentAnalysisReport,
    summary="Perform or retrieve deep technical document analysis",
)
async def get_document_analysis(document_id: str):
    try:
        report = analyze_technical_document(document_id)
        return report
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"Analysis error on {document_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to analyze document.")


@router.get(
    "/compliance/{document_id}",
    response_model=ComplianceReport,
    summary="Evaluate document compliance against technical standards",
)
async def get_document_compliance(document_id: str):
    try:
        report = evaluate_compliance(document_id)
        return report
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"Compliance audit error on {document_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to run compliance evaluation.")


@router.post(
    "/revisions/apply",
    response_model=RevisionVersionInfo,
    status_code=status.HTTP_201_CREATED,
    summary="Approve recommendations, apply manual edits, and generate DOCX",
)
async def apply_revisions(req: ApplyRevisionsRequest):
    try:
        accepted_findings = []
        for a in req.actions:
            if a.accepted:
                accepted_findings.append({
                    "title": f"Action on {a.finding_id}",
                    "suggested_revision": a.custom_text or f"Resolved requirement for {a.finding_id}"
                })

        info = apply_revisions_and_generate_docx(
            document_id=req.document_id,
            accepted_findings=accepted_findings,
            manual_edits=req.manual_edits
        )
        return info
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"Revision error: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to generate revised DOCX.")


@router.get(
    "/revisions/{filename}",
    summary="Download a revised DOCX document",
)
async def download_revision_docx(filename: str):
    file_path = REVISIONS_DIR / filename
    if not file_path.exists() or not file_path.name.endswith(".docx"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Revision file not found.")

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


@router.get(
    "/revisions/history/{document_id}",
    response_model=list[RevisionVersionInfo],
    summary="List all revised versions of a document",
)
async def list_document_revisions(document_id: str):
    results = []
    for f in REVISIONS_DIR.glob(f"{document_id}_rev_*.json"):
        try:
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                results.append(RevisionVersionInfo(**data))
        except Exception as exc:
            logger.error(f"Error reading revision meta {f.name}: {exc}")

    results.sort(key=lambda r: r.revision_number, reverse=True)
    return results
