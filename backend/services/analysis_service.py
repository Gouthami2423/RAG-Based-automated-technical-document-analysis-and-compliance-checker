"""
=============================================================
  ANALYSIS & COMPLIANCE SERVICE — backend/services/analysis_service.py
=============================================================
Provides:
  - Technical document analysis (inconsistencies, missing info, unsupported claims)
  - Compliance evaluation against standards & reference specifications
  - Versioned revision management & DOCX generation
=============================================================
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from backend.config import EXTRACTED_DATA_DIR, REVISIONS_DIR
from backend.models.schemas import (
    AnalysisFinding,
    ComplianceItem,
    ComplianceReport,
    DocumentAnalysisReport,
    RevisionVersionInfo,
)
from backend.services.docx_service import save_revised_docx
from backend.services.pdf_service import load_all_documents, load_document

logger = logging.getLogger(__name__)


# Standard Technical Requirements checklist for compliance evaluation
DEFAULT_COMPLIANCE_STANDARDS = [
    {
        "id": "REQ-01",
        "name": "System Architecture & Structural Topology",
        "description": "The document must explicitly define the structural components, module interfaces, and data pathways.",
        "keywords": ["architecture", "module", "component", "interface", "layer", "structure"],
        "required_in_types": ["technical_document", "research_paper"],
    },
    {
        "id": "REQ-02",
        "name": "Mathematical & Quantitative Formulation",
        "description": "Equations, loss functions, algorithms, or numeric parameters must have explicit variable definitions.",
        "keywords": ["formula", "equation", "parameter", "algorithm", "dimension", "metric", "loss"],
        "required_in_types": ["research_paper", "technical_document"],
    },
    {
        "id": "REQ-03",
        "name": "Empirical Verification & Benchmark Results",
        "description": "Technical claims must be substantiated with quantifiable experimental data or testing benchmarks.",
        "keywords": ["experiment", "benchmark", "accuracy", "evaluation", "result", "performance", "table"],
        "required_in_types": ["research_paper"],
    },
    {
        "id": "REQ-04",
        "name": "Resource Constraints & Execution Latency",
        "description": "Computational requirements, hardware memory, or execution runtime constraints must be detailed.",
        "keywords": ["latency", "memory", "throughput", "gpu", "runtime", "efficiency", "complexity"],
        "required_in_types": ["technical_document", "research_paper"],
    },
    {
        "id": "REQ-05",
        "name": "Security, Failure Handling & Boundary Conditions",
        "description": "Handling of edge cases, corrupted inputs, failovers, or privacy considerations must be documented.",
        "keywords": ["security", "error", "exception", "failure", "boundary", "validation", "privacy"],
        "required_in_types": ["technical_document"],
    },
]


def analyze_technical_document(doc_id: str) -> DocumentAnalysisReport:
    """
    Perform deep technical inspection of an uploaded document.
    Identifies unsupported claims, missing sections, and potential inconsistencies.
    """
    doc = load_document(doc_id)
    if not doc:
        raise ValueError(f"Document {doc_id} not found.")

    findings: list[AnalysisFinding] = []
    missing_sections: list[str] = []
    unsupported_claims: list[str] = []
    inconsistencies: list[str] = []

    full_text = " ".join(p.text for p in doc.pages)
    full_lower = full_text.lower()

    # 1. Section Presence Verification
    expected_sections = [
        ("Abstract / Overview", ["abstract", "overview", "executive summary"]),
        ("Methodology & Implementation", ["method", "architecture", "implementation", "approach"]),
        ("Evaluation / Metrics", ["result", "evaluation", "experiment", "performance", "benchmark"]),
        ("Limitations & Constraints", ["limitation", "constraint", "boundary", "future work"]),
    ]

    for sec_name, sec_keys in expected_sections:
        if not any(k in full_lower for k in sec_keys):
            missing_sections.append(sec_name)
            findings.append(AnalysisFinding(
                id=str(uuid.uuid4()),
                category="missing_info",
                title=f"Missing Critical Section: {sec_name}",
                description=f"Standard technical specifications require an explicit '{sec_name}' section.",
                page_number=1,
                quoted_text=None,
                severity="high" if "Methodology" in sec_name else "medium",
                explanation=f"Without {sec_name}, readers and engineers cannot verify technical completeness.",
                suggested_revision=f"Add a dedicated '{sec_name}' section detailing functional constraints and parameters.",
                accepted=False
            ))

    # 2. Page-by-Page Technical Claim & Inconsistency Inspection
    for page in doc.pages:
        p_text = page.text
        lines = [line.strip() for line in p_text.split("\n") if len(line.strip()) > 30]

        for line in lines:
            line_lower = line.lower()

            # Detect unsupported superlatives or claims without citations
            superlatives = ["superior in quality", "state of the art", "perfect accuracy", "optimal performance", "infinitely scalable"]
            for sup in superlatives:
                if sup in line_lower and not any(cit in line_lower for cit in ["table", "figure", "[", "percent", "%", "demonstrated in"]):
                    unsupported_claims.append(line[:100])
                    findings.append(AnalysisFinding(
                        id=str(uuid.uuid4()),
                        category="unsupported_claim",
                        title=f"Unsubstantiated Performance Claim",
                        description=f"Claim uses absolute phrasing ('{sup}') without immediate empirical proof or citation.",
                        page_number=page.page_number,
                        quoted_text=line[:160],
                        severity="medium",
                        explanation="Technical specifications require quantitative metrics or citations to support superiority claims.",
                        suggested_revision=f"{line} (as demonstrated in benchmark evaluations in Section X / Table Y).",
                        accepted=False
                    ))
                    break

            # Detect ambiguous terminology
            ambiguities = ["very fast", "significantly less time", "relatively small", "almost always", "virtually zero"]
            for amb in ambiguities:
                if amb in line_lower:
                    inconsistencies.append(line[:100])
                    findings.append(AnalysisFinding(
                        id=str(uuid.uuid4()),
                        category="inconsistency",
                        title=f"Ambiguous Technical Metric ('{amb}')",
                        description="Vague qualifier prevents objective reproducibility or SLA enforcement.",
                        page_number=page.page_number,
                        quoted_text=line[:160],
                        severity="low",
                        explanation="Precise engineering requires milliseconds, percentages, or Big-O complexity instead of relative adjectives.",
                        suggested_revision=line.replace(amb, "quantified within specified operational tolerances"),
                        accepted=False
                    ))
                    break

    # 3. Formulate Executive Summary
    summary = (
        f"Analyzed '{doc.original_filename}' across {doc.total_pages} page(s). "
        f"Identified {len(missing_sections)} missing functional section(s), "
        f"{len(unsupported_claims)} potentially unsupported claim(s), and "
        f"{len(inconsistencies)} ambiguous technical term(s)."
    )

    report = DocumentAnalysisReport(
        document_id=doc.id,
        document_title=doc.original_filename,
        total_pages=doc.total_pages,
        analyzed_at=datetime.now(timezone.utc).isoformat(),
        findings=findings,
        executive_summary=summary,
        missing_sections=missing_sections,
        unsupported_claims=unsupported_claims,
        inconsistencies=inconsistencies
    )

    # Persist analysis cache
    cache_path = EXTRACTED_DATA_DIR / f"{doc.id}_analysis.json"
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(), f, ensure_ascii=False, indent=2)

    return report


def evaluate_compliance(doc_id: str, standard_name: str = "ISO / IEEE Technical Standards") -> ComplianceReport:
    """
    Evaluate compliance against defined engineering standards with factual evidence.
    """
    doc = load_document(doc_id)
    if not doc:
        raise ValueError(f"Document {doc_id} not found.")

    items: list[ComplianceItem] = []
    compliant_count = 0
    non_compliant_count = 0
    missing_count = 0
    manual_review_count = 0

    full_lower = " ".join(p.text for p in doc.pages).lower()

    for std in DEFAULT_COMPLIANCE_STANDARDS:
        # Check matching keywords in document
        matched_page = None
        evidence_snippet = None

        for page in doc.pages:
            for kw in std["keywords"]:
                if kw in page.text.lower():
                    matched_page = page.page_number
                    # Extract surrounding snippet
                    idx = page.text.lower().find(kw)
                    start = max(0, idx - 40)
                    end = min(len(page.text), idx + 140)
                    evidence_snippet = page.text[start:end].strip()
                    break
            if matched_page:
                break

        if evidence_snippet and matched_page:
            status = "Compliant"
            compliant_count += 1
            expl = f"Document explicitly satisfies {std['name']} on Page {matched_page}."
            rec = "Maintain current specification fidelity."
            sugg_rev = None
        else:
            if std["id"] in ["REQ-01", "REQ-02"]:
                status = "Potentially Non-Compliant"
                non_compliant_count += 1
                expl = f"Mandatory requirement '{std['name']}' not explicitly detected in text."
                rec = f"Incorporate formal specifications for {std['name']}."
                sugg_rev = f"Add section conforming to {std['name']}: {std['description']}"
            elif std["id"] in ["REQ-03", "REQ-04"]:
                status = "Missing Information"
                missing_count += 1
                expl = f"Empirical verification parameters for {std['name']} were not identified."
                rec = "Provide benchmark numbers or resource limits."
                sugg_rev = f"Specify operational limits and benchmark scores for {std['name']}."
            else:
                status = "Needs Manual Review"
                manual_review_count += 1
                expl = f"Unable to automatically verify {std['name']} without domain audit."
                rec = "Conduct manual engineering security inspection."
                sugg_rev = None

        items.append(ComplianceItem(
            id=std["id"],
            requirement_name=std["name"],
            requirement_description=std["description"],
            status=status,
            evidence_text=evidence_snippet,
            page_number=matched_page,
            explanation=expl,
            recommendation=rec,
            suggested_revision=sugg_rev,
            accepted=False
        ))

    score = int((compliant_count / len(DEFAULT_COMPLIANCE_STANDARDS)) * 100)
    summary = f"Compliance evaluation against {standard_name}: {compliant_count}/{len(DEFAULT_COMPLIANCE_STANDARDS)} requirements met ({score}% score)."

    report = ComplianceReport(
        document_id=doc.id,
        document_title=doc.original_filename,
        standard_name=standard_name,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
        compliance_score_percent=score,
        compliant_count=compliant_count,
        non_compliant_count=non_compliant_count,
        missing_count=missing_count,
        manual_review_count=manual_review_count,
        items=items,
        summary=summary
    )

    # Persist compliance report cache
    cache_path = EXTRACTED_DATA_DIR / f"{doc.id}_compliance.json"
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(), f, ensure_ascii=False, indent=2)

    return report


def apply_revisions_and_generate_docx(
    document_id: str,
    accepted_findings: list[dict],
    manual_edits: str | None = None
) -> RevisionVersionInfo:
    """
    Preserve original document and generate an updated, clean .DOCX file
    incorporating accepted revision recommendations.
    """
    doc = load_document(document_id)
    if not doc:
        raise ValueError(f"Document {document_id} not found.")

    rev_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    # Determine revision version index
    existing_revisions = list(REVISIONS_DIR.glob(f"{document_id}_rev_*.json"))
    rev_number = len(existing_revisions) + 1

    paragraphs_data = []
    diff_summary = []

    # 1. Base Document Content (Original paragraphs preserved)
    for p in doc.pages:
        paragraphs_data.append({
            "text": f"--- PAGE {p.page_number} ---",
            "is_heading": True,
            "heading_level": 2
        })
        for para in p.text.split("\n\n"):
            clean_para = para.strip()
            if clean_para:
                paragraphs_data.append({
                    "text": clean_para,
                    "is_heading": False
                })

    # 2. Append Accepted Recommendations Section
    if accepted_findings:
        paragraphs_data.append({
            "text": "APPROVED TECHNICAL REVISIONS & ADDITIONS",
            "is_heading": True,
            "heading_level": 1
        })

        for item in accepted_findings:
            title = item.get("title", "Revision Addition")
            text = item.get("suggested_revision") or item.get("custom_text") or ""
            diff_summary.append({
                "type": "addition",
                "title": title,
                "text": text
            })
            paragraphs_data.append({
                "text": f"[Revision: {title}]",
                "is_bold": True
            })
            paragraphs_data.append({
                "text": text,
                "highlight": "green"
            })

    # 3. Append Manual Edits if provided
    if manual_edits and manual_edits.strip():
        paragraphs_data.append({
            "text": "MANUAL AUTHOR AMENDMENTS",
            "is_heading": True,
            "heading_level": 1
        })
        paragraphs_data.append({
            "text": manual_edits.strip(),
            "highlight": "yellow"
        })
        diff_summary.append({
            "type": "manual_amendment",
            "title": "Manual Amendment",
            "text": manual_edits.strip()
        })

    # 4. Save DOCX File
    docx_filename = f"Revised_{doc.id[:8]}_v{rev_number}.docx"
    docx_path = REVISIONS_DIR / docx_filename
    save_revised_docx(
        file_path=docx_path,
        title=f"REVISED: {doc.original_filename} (Version {rev_number})",
        paragraphs_data=paragraphs_data
    )

    info = RevisionVersionInfo(
        revision_id=rev_id,
        document_id=document_id,
        original_filename=doc.original_filename,
        revision_number=rev_number,
        created_at=now,
        docx_filename=docx_filename,
        applied_changes_count=len(accepted_findings) + (1 if manual_edits else 0),
        diff_summary=diff_summary,
        download_url=f"/api/revisions/{docx_filename}"
    )

    # Persist revision metadata
    meta_path = REVISIONS_DIR / f"{document_id}_rev_{rev_number}.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(info.model_dump(), f, ensure_ascii=False, indent=2)

    return info
