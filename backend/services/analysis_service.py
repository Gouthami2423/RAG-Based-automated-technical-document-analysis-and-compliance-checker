"""
=============================================================
  ANALYSIS & ON-DEMAND COMPLIANCE SERVICE
  backend/services/analysis_service.py
=============================================================
Provides:
  - Capability B: Document-specific technical analysis (structure, verified
    findings, context-aware missing information, inconsistencies, unsupported claims)
  - Capability C: On-Demand Compliance Checker against user-provided
    standards, policies, or checklists (NO hardcoded 5 checks)
  - Versioned revision management & DOCX generation
=============================================================
"""

import json
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from backend.config import EXTRACTED_DATA_DIR, REVISIONS_DIR
from backend.models.schemas import (
    AnalysisFinding,
    ComplianceItem,
    ComplianceReport,
    ComplianceRequirementInput,
    DocumentAnalysisReport,
    ExtractRequirementsResponse,
    MissingInfoItem,
    RecommendationItem,
    RevisionVersionInfo,
)
from backend.services.chroma_service import (
    chunk_document_pages,
    get_document_chunk_count,
    query_chroma,
)
from backend.services.docx_service import save_revised_docx
from backend.services.pdf_service import load_all_documents, load_document

logger = logging.getLogger(__name__)

_REQ_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "must", "shall", "should",
    "have", "will", "into", "under", "within", "all", "any", "each", "only", "more",
    "than", "such", "when", "where", "which", "are", "was", "were", "been", "being",
    "ensure", "provide", "include", "system", "document", "application", "users",
    "user", "using", "based", "data", "information", "required", "require", "supports",
    "support", "used", "able", "make", "between", "over", "does", "not", "their",
    "before", "after", "every", "through", "across",
}


def _is_boilerplate_or_toc(text: str, min_words: int = 10) -> bool:
    """
    Identify non-substantive front-matter, Table of Contents dotted lines,
    legal disclaimers, cover pages, and attribution preambles.
    """
    if not text:
        return True
    stripped = text.strip()
    words = stripped.split()
    if len(words) < min_words:
        return True

    low = stripped.lower()
    if len(re.findall(r"\.{4,}\s*(?:[ivxlcdm]+|\d+)", low)) >= 1:
        return True

    boilerplate_markers = [
        "not intended to imply recommendation",
        "not intended to imply endorsement",
        "certain commercial entities, equipment",
        "measurement and standards infrastructure",
        "grants permission to reproduce",
        "proper attribution is provided",
        "this publication is available free of charge",
        "all rights reserved",
        "authority of the department of commerce",
        "statutory responsibilities",
    ]
    if any(m in low for m in boilerplate_markers):
        return True

    if len(re.findall(r"^\s*\[\d+\]\s+[A-Z]", stripped, flags=re.MULTILINE)) >= 2:
        return True

    return False


def _gather_substantive_candidates_with_stats(
    doc,
    semantic_query: str,
    max_candidates: int = 8,
) -> tuple[list[dict], int, int]:
    """
    Retrieve substantive body passages strictly from `doc.id` using ChromaDB semantic search,
    falling back cleanly to extracted body-page inspection when ChromaDB is unindexed or
    returns sparse results.

    Returns (candidates, chroma_chunk_count, chroma_hit_count).
    """
    candidates: list[dict] = []
    seen_snippets: set[str] = set()
    chroma_chunk_count = get_document_chunk_count(doc.id)
    chroma_hit_count = 0

    if chroma_chunk_count > 0:
        chroma_hits = query_chroma(semantic_query, doc_id=doc.id, top_k=max_candidates)
        for hit in chroma_hits:
            if hit.get("doc_id") != doc.id:
                continue
            txt = hit.get("text", "").strip()
            if _is_boilerplate_or_toc(txt):
                continue
            chroma_hit_count += 1
            key = txt[:140].lower()
            if key in seen_snippets:
                continue
            seen_snippets.add(key)
            candidates.append({
                "page_number": int(hit.get("page_number", 1)),
                "section_heading": hit.get("section_heading", "Document Content"),
                "section_type": hit.get("section_type", "body"),
                "text": txt,
                "score": float(hit.get("relevance_score", 0.0)),
                "base_similarity": float(hit.get("base_similarity", 0.0)),
                "source": "chroma",
            })

    if len(candidates) < max_candidates:
        q_terms = [
            t for t in re.findall(r"\b[a-z0-9\.\-]{3,}\b", semantic_query.lower())
            if t not in _REQ_STOPWORDS
        ]
        scored_fallback = []
        for page in doc.pages:
            if not page.has_text:
                continue
            paras = [p.strip() for p in page.text.split("\n\n") if len(p.strip()) >= 25]
            if not paras:
                paras = [page.text.strip()]
            for para in paras:
                if _is_boilerplate_or_toc(para, min_words=5):
                    continue
                low = para.lower()
                hits = sum(1 for t in q_terms if re.search(r"\b" + re.escape(t) + r"\b", low)) if q_terms else 0
                if hits >= 2 or (len(q_terms) <= 2 and hits >= 1):
                    key = para[:140].lower()
                    if key not in seen_snippets:
                        ratio = hits / max(1, len(q_terms))
                        scored_fallback.append((ratio, hits, page.page_number, para[:650]))
        scored_fallback.sort(key=lambda x: (x[0], x[1]), reverse=True)
        for ratio, hits, p_num, p_txt in scored_fallback[:max_candidates]:
            key = p_txt[:140].lower()
            if key not in seen_snippets:
                seen_snippets.add(key)
                candidates.append({
                    "page_number": p_num,
                    "section_heading": "Document Body",
                    "section_type": "body",
                    "text": p_txt,
                    "score": round(min(0.65, 0.22 + 0.35 * ratio), 4),
                    "base_similarity": round(min(0.60, 0.20 + 0.30 * ratio), 4),
                    "source": "page_fallback",
                })

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates[:max_candidates], chroma_chunk_count, chroma_hit_count


def _gather_substantive_candidates(doc, semantic_query: str, max_candidates: int = 8) -> list[dict]:
    """
    Retrieve substantive body passages strictly from `doc.id` using ChromaDB semantic search,
    with a body-page word scan fallback if ChromaDB has not been indexed yet.
    """
    candidates, _, _ = _gather_substantive_candidates_with_stats(doc, semantic_query, max_candidates=max_candidates)
    return candidates


def _infer_heading_level(heading: str, sec_type: str) -> tuple[int, bool]:
    """Return (hierarchy_level 1|2, is_inferred_grouping)."""
    h_low = heading.strip().lower()
    if h_low in ("document content", "document body", "general", "abstract", "introduction") or re.match(r"^page\s+\d+$", h_low):
        is_inferred = h_low in ("document content", "document body", "general") or bool(re.match(r"^page\s+\d+$", h_low))
        return 1, is_inferred
    if re.match(r"^\d+\.\d+", heading.strip()) or re.match(r"^\([a-z0-9]+\)", h_low) or sec_type in ("discussion",):
        return 2, False
    return 1, False


def _extract_document_structure(doc) -> list[dict]:
    """
    Extract ordered document sections with hierarchy levels (`1`=main, `2`=subheading),
    detect vs inferred flag, page spans, and concise previews without duplicate noise.
    """
    chunks = chunk_document_pages(doc.pages, doc_id=doc.id, doc_title=doc.original_filename)
    sections_map: list[dict] = []
    seen_page_headings: set[tuple[str, int]] = set()

    for c in chunks:
        sec_type = c.get("section_type", "body")
        sec_head = c.get("section_heading", "Document Content").strip()
        p_num = int(c.get("page_number", 1))
        if sec_type in ("metadata", "toc"):
            continue

        # Merge consecutive chunks under the same heading & type
        if sections_map and sections_map[-1]["section_heading"].lower() == sec_head.lower() and sections_map[-1]["section_type"] == sec_type:
            sections_map[-1]["end_page"] = max(sections_map[-1]["end_page"], p_num)
            sections_map[-1]["chunk_count"] += 1
            continue

        # Skip redundant identical heading appearing repeatedly on the exact same page
        norm_key = (re.sub(r"\s+", " ", sec_head.lower()), p_num)
        if norm_key in seen_page_headings:
            continue
        seen_page_headings.add(norm_key)

        level, is_inferred = _infer_heading_level(sec_head, sec_type)
        preview = re.sub(r"\s+", " ", c["text"]).strip()[:200]
        sections_map.append({
            "section_heading": sec_head,
            "section_type": sec_type,
            "level": level,
            "is_inferred": is_inferred,
            "start_page": p_num,
            "end_page": p_num,
            "chunk_count": 1,
            "sample_text": preview,
        })
    return sections_map


_DOCUMENT_PROFILE_SPECS: dict[str, dict] = {
    "security_control_catalog": {
        "label": "Security & Privacy Control Catalog",
        "areas": [
            (
                "Control Families & Identifier Taxonomy",
                {"body", "introduction"},
                [r"\b(?:ac|at|au|ca|cm|cp|ia|ir|ma|mp|pe|pl|pm|ps|pt|ra|sa|sc|si|sr)-\d+\b", "control family", "access control", "security and privacy controls"],
                "security privacy control catalog families access control account management",
                "Control family identifiers organize controls consistently across security and privacy baselines.",
                "Ensure control family codes and section headings remain indexed cleanly for cross-reference.",
                "HIGH",
            ),
            (
                "Control Statements, Discussions & Enhancements",
                {"body", "discussion"},
                ["control:", "discussion:", "related controls:", "control enhancements", "supplemental guidance"],
                "control discussion related controls control enhancements statement",
                "Normative control text and discussion clarify implementation expectations and control enhancements.",
                "Verify that both base control statements and control enhancements remain text-extractable.",
                "HIGH",
            ),
            (
                "Tailoring, Scoping & Baseline Applicability",
                {"methodology", "body", "abstract"},
                ["tailoring", "scoping", "baseline", "applicability", "organization-defined", "control selection"],
                "tailoring scoping baseline selection applicability guidance",
                "Catalog users rely on scoping and tailoring rules to apply controls appropriately to target systems.",
                "Consult applicable organizational baselines alongside the control catalog.",
                "MEDIUM",
            ),
            (
                "References, Appendices & Glossary",
                {"references", "appendix", "body"},
                ["references", "appendix", "glossary", "acronyms", r"sp 800-"],
                "references appendix glossary acronyms publications",
                "Supporting appendices and references provide normative definitions and cross-standard mappings.",
                "Verify referenced supporting publications are reviewed during tailoring.",
                "LOW",
            ),
        ],
    },
    "srs": {
        "label": "Software Requirements Specification (SRS)",
        "areas": [
            (
                "Functional Requirements",
                {"body", "architecture", "methodology"},
                ["functional requirement", "fr-", "req-", "the system shall", "must support", "shall provide", "use case", "workflow"],
                "functional requirements capabilities user workflow system shall behave",
                "Functional specifications define core system behaviors needed for development and testing.",
                "Add explicit numbered functional requirements specifying expected system inputs, behavior, and outputs.",
                "HIGH",
            ),
            (
                "Non-Functional Requirements & Quality Attributes",
                {"results", "discussion", "body"},
                ["non-functional", "nfr-", "latency", "throughput", "availability", "uptime", "scalability", "response time", "security", "encryption", "rbac", "tls"],
                "non-functional quality attributes latency throughput performance availability security constraints",
                "Quantified performance, reliability, and security targets prevent production bottlenecks and compliance gaps.",
                "Specify measurable non-functional requirements (latency bounds, availability targets, security controls).",
                "HIGH",
            ),
            (
                "External & System Interfaces",
                {"architecture", "body"},
                ["interface", "api", "endpoint", "protocol", "webhook", "integration", "rest", "grpc", "payload", "schema"],
                "external system interfaces api endpoints integration protocol format",
                "Clear interface contracts define how components and external consumers exchange data safely.",
                "Document API contracts, data schemas, and integration boundaries.",
                "MEDIUM",
            ),
            (
                "Operational Constraints & Assumptions",
                {"discussion", "body"},
                ["constraint", "assumption", "limitation", "dependency", "environment", "operating", "boundary", "timeout"],
                "operational constraints assumptions platform boundaries runtime limits dependencies",
                "Documented constraints clarify operating limits, resource ceilings, and deployment assumptions.",
                "List explicit platform, resource, and regulatory constraints.",
                "MEDIUM",
            ),
            (
                "Acceptance Criteria & Verification Methods",
                {"experiments"},
                ["acceptance criteria", "verification", "validation", "test case", "pass/fail", "shall be tested", "benchmark", "pass criteria"],
                "acceptance criteria verification testing validation test plan pass fail criteria",
                "Testable acceptance criteria enable objective sign-off against every requirement.",
                "Define measurable pass/fail acceptance criteria and verification methods.",
                "HIGH",
            ),
            (
                "Error Handling & Failure Recovery",
                {"discussion", "body"},
                ["error handling", "exception", "fallback", "retry", "failover", "failure mode", "timeout", "degraded", "recovery"],
                "error handling failure modes fault tolerance retry recovery fallback",
                "Defined failure handling prevents silent corruption and improves operational resilience.",
                "Specify expected system behavior for invalid inputs, timeouts, and downstream failures.",
                "MEDIUM",
            ),
        ],
    },
    "technical_design": {
        "label": "Technical Design & Architecture Specification",
        "areas": [
            (
                "System Architecture & Components",
                {"architecture", "methodology"},
                ["architecture", "component", "module", "topology", "service", "layer", "tier"],
                "system architecture structural components modules services topology",
                "Architecture descriptions anchor implementation ownership across subsystems.",
                "Add a clear component breakdown explaining responsibilities across modules.",
                "HIGH",
            ),
            (
                "Interfaces & API Contracts",
                {"architecture", "body"},
                ["interface", "api", "endpoint", "contract", "protocol", "schema", "request", "response"],
                "interfaces api endpoints contract request response format protocol",
                "Explicit interface definitions prevent integration defects between decoupled components.",
                "Document endpoint signatures, authentication mechanisms, and error payloads.",
                "MEDIUM",
            ),
            (
                "Data Flow & Persistence Design",
                {"methodology", "architecture", "body"},
                ["data flow", "pipeline", "storage", "database", "vector", "cache", "persistence", "state"],
                "data flow storage persistence schema database pipeline state",
                "Traceable data flows reveal bottlenecks, storage assumptions, and privacy boundaries.",
                "Include a data-flow walkthrough showing ingestion, storage, and retrieval paths.",
                "MEDIUM",
            ),
            (
                "Deployment & Runtime Environment",
                {"body", "methodology"},
                ["deployment", "container", "docker", "kubernetes", "server", "runtime", "configuration", "environment"],
                "deployment runtime infrastructure hosting configuration environment variables",
                "Deployment specifications support reproducible staging and production rollouts.",
                "Specify runtime prerequisites, hosting topology, and configuration parameters.",
                "LOW",
            ),
            (
                "Dependencies & Operational Constraints",
                {"discussion", "body"},
                ["dependency", "dependencies", "library", "constraint", "latency", "memory", "version", "prerequisite"],
                "dependencies external libraries operational constraints hardware software requirements",
                "Documented dependencies highlight version locks, external failure points, and resource constraints.",
                "List external software/service dependencies and operational limits.",
                "MEDIUM",
            ),
        ],
    },
    "research_paper": {
        "label": "Research Paper",
        "areas": [
            (
                "Abstract & Research Problem",
                {"abstract", "introduction"},
                ["abstract", "we propose", "problem", "motivation", "contribution", "sequence transduction", "task"],
                "abstract introduction research problem motivation main contribution",
                "States the research hypothesis, problem scope, and primary scientific contribution.",
                "Clarify the core research question and stated contributions near the introduction.",
                "MEDIUM",
            ),
            (
                "Methodology & Model Formulation",
                {"methodology", "architecture"},
                ["methodology", "method", "architecture", "model", "algorithm", "training", "equation", "layer"],
                "methodology proposed model architecture formulation algorithm training",
                "Enables technical inspection and scientific reproducibility of the proposed approach.",
                "Provide detailed architectural equations, parameters, and training configuration.",
                "HIGH",
            ),
            (
                "Experiments & Empirical Results",
                {"experiments", "results"},
                ["experiment", "dataset", "benchmark", "table ", "bleu", "accuracy", "f1", "evaluation", "outperforms", "results"],
                "experiments benchmark dataset empirical results evaluation metrics table",
                "Empirical benchmarks validate hypotheses quantitatively against prior baselines.",
                "Include controlled experimental datasets, baselines, and quantitative metrics.",
                "HIGH",
            ),
            (
                "Limitations & Future Work",
                {"discussion", "conclusion"},
                ["limitation", "future", "restricted", "drawback", "complexity", "constraint", "future work"],
                "limitations drawbacks scope boundaries future work complexity",
                "Explicit scope limitations contextualize where experimental conclusions hold or degrade.",
                "Summarize experimental scope limits and open research directions.",
                "LOW",
            ),
            (
                "Citations & References",
                {"references"},
                ["references", "bibliography", r"\[\d+\]"],
                "references citations bibliography prior literature",
                "Supports academic attribution and traceability to prior foundational work.",
                "Ensure complete bibliographic references accompany all external claims.",
                "MEDIUM",
            ),
        ],
    },
    "security_policy": {
        "label": "Security Policy & Governance Standard",
        "areas": [
            (
                "Scope & Applicability",
                {"abstract", "introduction", "body"},
                ["scope", "applies to", "applicability", "purpose", "covered systems", "assets"],
                "policy scope applicability purpose covered assets personnel",
                "Defines exact personnel, systems, and environments governed by the policy.",
                "Define explicit policy boundaries and covered asset classes.",
                "HIGH",
            ),
            (
                "Roles & Responsibilities",
                {"body"},
                ["role", "responsibility", "responsibilities", "owner", "custodian", "administrator", "ciso", "rbac"],
                "roles responsibilities owner administrator accountability governance",
                "Assigns enforceable accountability for implementation and oversight.",
                "Specify designated owners responsible for compliance and exceptions.",
                "HIGH",
            ),
            (
                "Security Controls & Requirements",
                {"methodology", "body"},
                ["shall", "must", "encryption", "authentication", "access control", "logging", "backup", "mfa"],
                "mandatory security controls encryption access authentication auditing",
                "Establishes concrete technical obligations expected from conforming systems.",
                "Document explicit technical security rules and enforcement standards.",
                "HIGH",
            ),
            (
                "Incident Handling & Escalation",
                {"discussion", "body"},
                ["incident", "breach", "escalation", "notification", "response", "containment", "reporting"],
                "incident response breach escalation reporting containment",
                "Timely incident escalation limits blast radius and satisfies notification duties.",
                "Include incident classification, response SLAs, and reporting paths.",
                "MEDIUM",
            ),
            (
                "Review, Exceptions & Governance Procedures",
                {"conclusion", "body"},
                ["review", "annual", "audit", "exception", "waiver", "revision history", "enforcement"],
                "periodic review audit exception management enforcement governance",
                "Periodic reviews ensure policy controls stay aligned with evolving threats.",
                "Specify policy review cadence and formal exception approval rules.",
                "LOW",
            ),
        ],
    },
    "general_technical": {
        "label": "Technical Document",
        "areas": [
            (
                "Purpose & Scope",
                {"abstract", "introduction"},
                ["purpose", "scope", "overview", "introduction", "summary", "objective"],
                "purpose scope overview objectives background",
                "Establishes document intent and intended readership.",
                "Summarize the document scope and objectives.",
                "LOW",
            ),
            (
                "Core Technical Content / Specifications",
                {"methodology", "architecture", "body"},
                ["system", "process", "procedure", "component", "shall", "must", "method", "architecture"],
                "technical specification implementation workflow details procedures",
                "Provides the primary verifiable technical subject matter of the document.",
                "Ensure core procedures or specifications are clearly structured.",
                "MEDIUM",
            ),
            (
                "Validation, Evidence or References",
                {"results", "experiments", "references"},
                ["test", "validation", "result", "table", "reference", "benchmark", "evidence"],
                "validation test evidence metrics results references",
                "Supports reproducibility and traceability of stated technical claims.",
                "Link supporting metrics or reference documents where claims are made.",
                "LOW",
            ),
        ],
    },
}


def _classify_document_profile(doc, detected_sections: list[dict]) -> tuple[str, str]:
    """Infer genuine document category from filename, detected headings, and extracted content."""
    fname_low = doc.original_filename.lower()
    headings_low = " ".join(s["section_heading"].lower() for s in detected_sections[:80])
    sample_pages = doc.pages[:8] + (doc.pages[-3:] if len(doc.pages) > 8 else [])
    sample_low = " ".join(p.text.lower()[:2500] for p in sample_pages if p.has_text)
    full_head_sample = f"{fname_low} {headings_low} {sample_low}"

    control_codes_hits = len(re.findall(r"\b(?:ac|at|au|ca|cm|cp|ia|ir|ma|mp|pe|pl|pm|ps|pt|ra|sa|sc|si|sr)-\d+\b", sample_low))
    if (
        "800-53" in fname_low
        or "control catalog" in full_head_sample
        or "security and privacy controls" in full_head_sample
        or (control_codes_hits >= 5 and any(m in sample_low for m in ("control:", "related controls", "control enhancements")))
    ):
        return "security_control_catalog", _DOCUMENT_PROFILE_SPECS["security_control_catalog"]["label"]

    has_academic_cues = (
        doc.document_type == "research_paper"
        and any(k in full_head_sample for k in ("abstract", "et al.", "arxiv", "bleu", "we propose", "references"))
    ) or ("abstract" in headings_low and any(k in full_head_sample for k in ("experiments", "et al.", "references", "arxiv")))
    if has_academic_cues and "srs" not in fname_low and "requirements specification" not in full_head_sample:
        return "research_paper", _DOCUMENT_PROFILE_SPECS["research_paper"]["label"]

    normative_count = len(re.findall(r"\b(?:shall|must)\b", sample_low))
    if (
        "srs" in fname_low
        or "requirements specification" in full_head_sample
        or "functional requirement" in full_head_sample
        or (normative_count >= 3 and any(k in full_head_sample for k in ("req-", "fr-", "nfr-", "acceptance criteria", "srs", "specification")))
    ):
        return "srs", _DOCUMENT_PROFILE_SPECS["srs"]["label"]

    if (
        "policy" in fname_low
        or "security policy" in full_head_sample
        or (any(k in full_head_sample for k in ("roles and responsibilities", "incident response", "policy statement")) and normative_count >= 1)
    ):
        return "security_policy", _DOCUMENT_PROFILE_SPECS["security_policy"]["label"]

    if any(k in full_head_sample for k in ("architecture", "system design", "data flow", "microservice", "deployment", "technical design", "api specification")):
        return "technical_design", _DOCUMENT_PROFILE_SPECS["technical_design"]["label"]

    return "general_technical", _DOCUMENT_PROFILE_SPECS["general_technical"]["label"]


def _evaluate_document_missing_info(
    doc,
    profile_key: str,
    detected_sections: list[dict],
) -> tuple[list[MissingInfoItem], list[str], list[str]]:
    """
    Document-aware, evidence-based missing-information evaluator across headings,
    body paragraphs, tables, appendices, and semantic chunks using equivalent terminology.
    Returns (missing_info_items, missing_area_names, inconclusive_notes).
    """
    spec = _DOCUMENT_PROFILE_SPECS.get(profile_key, _DOCUMENT_PROFILE_SPECS["general_technical"])
    extracted_pages = [p for p in doc.pages if p.has_text and p.text.strip()]
    extracted_ratio = len(extracted_pages) / max(1, doc.total_pages)
    total_words = sum(p.word_count for p in doc.pages)
    poor_extraction = (extracted_ratio < 0.5) or (total_words < 25) or (len(extracted_pages) == 0)

    section_types_present = {s["section_type"] for s in detected_sections}
    items: list[MissingInfoItem] = []
    missing_names: list[str] = []
    inconclusive_notes: list[str] = []

    for area_name, expected_types, syn_patterns, sem_query, why_matters, rec_action, importance in spec["areas"]:
        if poor_extraction:
            inconclusive_notes.append(
                f"{area_name}: Extraction incomplete ({len(extracted_pages)}/{doc.total_pages} pages, {total_words} words)."
            )
            items.append(MissingInfoItem(
                id=str(uuid.uuid4()),
                area=area_name,
                status="INCONCLUSIVE",
                explanation=(
                    f"Only {len(extracted_pages)} of {doc.total_pages} page(s) yielded extractable text ({total_words} words), "
                    f"so coverage of '{area_name}' cannot be reliably verified."
                ),
                why_it_matters=why_matters,
                supporting_evidence=f"Examined {len(extracted_pages)} extracted page(s); extraction coverage is too incomplete for verification.",
                page_number=None,
                confidence="LOW",
                suggested_action="Provide a higher-quality text-selectable document or OCR scan before verifying completeness.",
            ))
            continue

        # 1. Check structural section headings & non-generic equivalent section types
        specific_types = expected_types - {"body"}
        matched_section = next(
            (
                s for s in detected_sections
                if len(s.get("sample_text", "").split()) >= 10
                and (
                    (s["section_type"] in specific_types)
                    or any(
                        (re.search(pat, s["section_heading"].lower()) if (pat.startswith(r"\b") or pat.startswith(r"sp ") or pat.startswith(r"\[")) else pat in s["section_heading"].lower())
                        for pat in syn_patterns
                    )
                )
            ),
            None,
        )

        # 2. Search ALL extracted pages (headings, paragraphs, tables, appendices) using equivalent terminology
        page_hits: list[tuple[int, int, str]] = []
        for p in extracted_pages:
            p_low = p.text.lower()
            syn_count = 0
            best_line = ""
            for pat in syn_patterns:
                is_regex = pat.startswith(r"\b") or pat.startswith(r"sp ") or pat.startswith(r"\[")
                found = re.search(pat, p_low) if is_regex else (pat in p_low)
                if found:
                    syn_count += 1
                    if not best_line:
                        for ln in p.text.splitlines():
                            ln_c = ln.strip()
                            if len(ln_c) >= 18 and (re.search(pat, ln_c.lower()) if is_regex else pat in ln_c.lower()):
                                best_line = ln_c[:220]
                                break
            if syn_count > 0:
                page_hits.append((syn_count, p.page_number, best_line or p.text[:220]))

        page_hits.sort(key=lambda x: x[0], reverse=True)

        # 3. Semantic ChromaDB retrieval check
        cands = _gather_substantive_candidates(doc, sem_query, max_candidates=3)
        strong_sem = next((c for c in cands if c["score"] >= 0.30 and len(c["text"].split()) >= 15), None)
        moderate_sem = next((c for c in cands if c["score"] >= 0.28), None)

        if matched_section or (page_hits and page_hits[0][0] >= 2) or (strong_sem and page_hits):
            if page_hits:
                _, ev_page, ev_quote = page_hits[0]
            elif strong_sem:
                ev_page, ev_quote = strong_sem["page_number"], strong_sem["text"][:220]
            else:
                ev_page, ev_quote = matched_section["start_page"], matched_section["sample_text"][:220]

            items.append(MissingInfoItem(
                id=str(uuid.uuid4()),
                area=area_name,
                status="PRESENT",
                explanation=(
                    f"Substantive coverage for '{area_name}' verified under equivalent terminology "
                    f"across {len(page_hits) or 1} page(s) (first located on Page {ev_page})."
                ),
                why_it_matters=why_matters,
                supporting_evidence=f"[Page {ev_page}] {ev_quote}",
                page_number=ev_page,
                confidence="HIGH" if (page_hits and page_hits[0][0] >= 2) or (matched_section and page_hits) else "MEDIUM",
                suggested_action="No action required; coverage verified in extracted text.",
            ))
        elif page_hits or moderate_sem:
            if page_hits:
                _, ev_page, ev_quote = page_hits[0]
            else:
                ev_page, ev_quote = moderate_sem["page_number"], moderate_sem["text"][:220]
            inconclusive_notes.append(f"{area_name}: Indirect or partial mention on Page {ev_page}; full depth unconfirmed.")
            items.append(MissingInfoItem(
                id=str(uuid.uuid4()),
                area=area_name,
                status="INCONCLUSIVE",
                explanation=(
                    f"Partial or indirect mention related to '{area_name}' appears on Page {ev_page}, "
                    f"but a dedicated section or detailed criteria could not be conclusively verified."
                ),
                why_it_matters=why_matters,
                supporting_evidence=f"[Page {ev_page}] {ev_quote}",
                page_number=ev_page,
                confidence="LOW",
                suggested_action=rec_action,
            ))
        else:
            missing_names.append(area_name)
            items.append(MissingInfoItem(
                id=str(uuid.uuid4()),
                area=area_name,
                status="POTENTIALLY MISSING",
                explanation=(
                    f"Searched headings, paragraphs, tables, appendices, and semantic chunks across all "
                    f"{len(extracted_pages)} extracted page(s) of '{doc.original_filename}' (profile: {spec['label']}); "
                    f"no matching section or equivalent terminology for '{area_name}' was found."
                ),
                why_it_matters=why_matters,
                supporting_evidence=(
                    f"Examined {len(extracted_pages)} extracted page(s) and {len(detected_sections)} structural section(s) "
                    f"for equivalent terms ({', '.join(p for p in syn_patterns[:4] if not p.startswith(chr(92)))})."
                ),
                page_number=None,
                confidence="HIGH" if len(extracted_pages) >= 2 and total_words >= 80 else "MEDIUM",
                suggested_action=rec_action,
            ))

    return items, missing_names, inconclusive_notes


def _build_evidence_recommendations(
    doc,
    missing_items: list[MissingInfoItem],
    findings: list[AnalysisFinding],
    failed_pages: int,
    failed_page_nums: list[int],
) -> list[RecommendationItem]:
    """
    Generate deduplicated, evidence-linked recommendations strictly from detected findings,
    potentially missing/inconclusive areas, or verified extraction gaps. Never invents page numbers.
    """
    recs: list[RecommendationItem] = []
    seen_keys: set[str] = set()

    if failed_pages > 0:
        pages_preview = ", ".join(str(n) for n in failed_page_nums[:8])
        recs.append(RecommendationItem(
            id=str(uuid.uuid4()),
            title=f"Review {failed_pages} Unextracted / Image-Only Page(s)",
            category="Documentation quality",
            explanation=f"{failed_pages} of {doc.total_pages} page(s) yielded empty text during extraction (pages: {pages_preview}).",
            reason="Missing page text prevents RAG indexing and compliance/gap verification for those pages.",
            source_reference=f"Page Extraction Audit ({failed_pages}/{doc.total_pages} pages empty)",
            page_number=failed_page_nums[0] if failed_page_nums else None,
            section_heading=None,
            corrective_action="Run OCR or export a selectable-text PDF for the skipped pages and re-index.",
            priority="HIGH" if (failed_pages / max(1, doc.total_pages)) > 0.25 else "MEDIUM",
            confidence="HIGH",
        ))

    for m in missing_items:
        if m.status not in ("POTENTIALLY MISSING", "INCONCLUSIVE"):
            continue
        key = m.area.lower()
        if key in seen_keys:
            continue
        seen_keys.add(key)

        area_low = m.area.lower()
        if "security" in area_low or "incident" in area_low or "control" in area_low:
            cat = "Security"
        elif "reference" in area_low or "trace" in area_low or "acceptance" in area_low:
            cat = "Traceability"
        elif m.status == "INCONCLUSIVE":
            cat = "Clarity"
        else:
            cat = "Completeness"

        priority = "HIGH" if (m.status == "POTENTIALLY MISSING" and any(k in area_low for k in ("functional", "non-functional", "security", "acceptance", "scope"))) else ("MEDIUM" if m.status == "POTENTIALLY MISSING" else "LOW")
        recs.append(RecommendationItem(
            id=str(uuid.uuid4()),
            title=(f"Address Missing Area: {m.area}" if m.status == "POTENTIALLY MISSING" else f"Clarify Partial Coverage: {m.area}"),
            category=cat,
            explanation=m.explanation,
            reason=m.why_it_matters,
            source_reference=f"Missing Info ({m.status}): {m.area}",
            page_number=m.page_number,
            section_heading=None,
            corrective_action=m.suggested_action,
            priority=priority,
            confidence=m.confidence,
        ))

    for f in findings:
        if f.category not in ("unsupported_claim", "inconsistency"):
            continue
        key = f"{f.category}:{f.page_number}:{f.title.lower()}"
        if key in seen_keys:
            continue
        seen_keys.add(key)
        is_claim = f.category == "unsupported_claim"
        recs.append(RecommendationItem(
            id=str(uuid.uuid4()),
            title=f"{f.title} (Page {f.page_number})",
            category="Technical detail" if is_claim else "Clarity",
            explanation=f.description,
            reason=f.explanation,
            source_reference=f"Finding [{f.category}] on Page {f.page_number}",
            page_number=f.page_number,
            section_heading=None,
            corrective_action=f.suggested_revision,
            priority="MEDIUM" if is_claim else "LOW",
            confidence="MEDIUM",
        ))

    return recs


def analyze_technical_document(doc_id: str) -> DocumentAnalysisReport:
    """
    Capability B — Document-Aware Technical Analysis:
      - Identifies clean, deduplicated section hierarchy with level & inferred/detected status.
      - Classifies the actual document profile (Control Catalog vs SRS vs Design vs Research Paper vs Policy).
      - Evaluates document-appropriate Missing Info across all extracted pages using synonyms.
      - Links deduplicated Recommendations strictly to detected gaps or internal findings.
    """
    doc = load_document(doc_id)
    if not doc:
        raise ValueError(f"Document {doc_id} not found.")

    findings: list[AnalysisFinding] = []
    unsupported_claims: list[str] = []
    inconsistencies: list[str] = []
    verified_findings: list[str] = []

    all_sections = _extract_document_structure(doc)
    profile_key, profile_label = _classify_document_profile(doc, all_sections)

    # 1. Verified Key Content Probes (preserved internally for API & summary compatibility)
    primary_probes = [
        (
            "Purpose, Scope & Overview",
            ("abstract", "introduction", "body"),
            "abstract introduction overview scope purpose main objectives control catalog",
        ),
        (
            "Core Technical Content / Controls",
            ("methodology", "architecture", "body"),
            "methodology architecture system components implementation controls protocol",
        ),
        (
            "Evaluation, Validation or Guidance",
            ("experiments", "results", "conclusion", "discussion"),
            "experiments evaluation benchmark measured results discussion supplemental guidance",
        ),
    ]

    for label, preferred_types, sem_query in primary_probes:
        matched_section = next((s for s in all_sections if s["section_type"] in preferred_types and len(s.get("sample_text", "").split()) >= 10), None)
        cands = _gather_substantive_candidates(doc, sem_query, max_candidates=3)
        best = cands[0] if cands else None

        if best and best["score"] >= 0.24:
            quote = best["text"][:240]
            sec_title = best.get("section_heading") or (matched_section["section_heading"] if matched_section else "Document Body")
            msg = f"{label}: Verified on Page {best['page_number']} ({sec_title})."
            verified_findings.append(msg)
            findings.append(AnalysisFinding(
                id=str(uuid.uuid4()),
                category="verified_finding",
                title=f"Verified: {label}",
                description=f"Substantive content found on Page {best['page_number']} under '{sec_title}'.",
                page_number=best["page_number"],
                quoted_text=quote,
                severity="low",
                explanation=msg,
                suggested_revision="Verified from uploaded document text; no corrective change required.",
                accepted=False,
            ))
        elif matched_section:
            msg = f"{label}: Section '{matched_section['section_heading']}' identified on Page {matched_section['start_page']}."
            verified_findings.append(msg)

    # 2. Document-Aware Missing Information Assessment
    missing_info_items, missing_sections, inconclusive_findings = _evaluate_document_missing_info(
        doc, profile_key, all_sections
    )
    for m_item in missing_info_items:
        if m_item.status == "POTENTIALLY MISSING":
            findings.append(AnalysisFinding(
                id=str(uuid.uuid4()),
                category="missing_info",
                title=f"Missing Technical Information: {m_item.area}",
                description=m_item.explanation,
                page_number=1,
                quoted_text=None,
                severity="medium",
                explanation=m_item.why_it_matters,
                suggested_revision=m_item.suggested_action,
                accepted=False,
            ))
        elif m_item.status == "INCONCLUSIVE":
            findings.append(AnalysisFinding(
                id=str(uuid.uuid4()),
                category="inconclusive",
                title=f"Inconclusive Detail: {m_item.area}",
                description=m_item.explanation,
                page_number=m_item.page_number or 1,
                quoted_text=m_item.supporting_evidence[:220],
                severity="low",
                explanation=m_item.why_it_matters,
                suggested_revision=m_item.suggested_action,
                accepted=False,
            ))

    # 3. Page-by-Page Claims & Ambiguous Qualifiers (preserved internally for recommendation linkage;
    #    skipped for reference control catalogs like NIST SP 800-53 where catalog phrasing uses qualifiers like 'relatively small')
    if profile_key != "security_control_catalog":
        seen_lines: set[str] = set()
        for page in doc.pages:
            if not page.has_text:
                continue
            lines = [line.strip() for line in page.text.split("\n") if len(line.strip()) > 30]
            for line in lines:
                if _is_boilerplate_or_toc(line) or re.search(r"\.{4,}\s*\d+", line):
                    continue
                line_lower = line.lower()
                line_key = line_lower[:90]
                if line_key in seen_lines:
                    continue

                superlatives = [
                    "superior in quality", "state of the art", "state-of-the-art",
                    "perfect accuracy", "optimal performance", "infinitely scalable",
                    "best-in-class", "zero defects",
                ]
                for sup in superlatives:
                    if sup in line_lower and not any(cit in line_lower for cit in ["table", "figure", "[", "%", "percent", "bleu", "demonstrated in"]):
                        seen_lines.add(line_key)
                        unsupported_claims.append(f"[Page {page.page_number}] {line[:120]}")
                        findings.append(AnalysisFinding(
                            id=str(uuid.uuid4()),
                            category="unsupported_claim",
                            title="Unsubstantiated Performance Claim",
                            description=f"Statement on Page {page.page_number} uses absolute phrasing ('{sup}') without inline metric or citation.",
                            page_number=page.page_number,
                            quoted_text=line[:220],
                            severity="medium",
                            explanation="Absolute performance or quality assertions require supporting empirical metrics, table citations, or references.",
                            suggested_revision=f"Support the statement '{sup}' on Page {page.page_number} with quantified metrics or references.",
                            accepted=False,
                        ))
                        break

                ambiguities = ["very fast", "significantly less time", "relatively small", "almost always", "virtually zero", "minimal latency"]
                for amb in ambiguities:
                    if amb in line_lower:
                        seen_lines.add(line_key)
                        inconsistencies.append(f"[Page {page.page_number}] {line[:120]}")
                        inconclusive_findings.append(f"[Page {page.page_number}] Ambiguous qualifier '{amb}': {line[:100]}")
                        findings.append(AnalysisFinding(
                            id=str(uuid.uuid4()),
                            category="inconsistency",
                            title=f"Ambiguous Technical Qualifier ('{amb}')",
                            description=f"Vague qualifier on Page {page.page_number} cannot be objectively verified.",
                            page_number=page.page_number,
                            quoted_text=line[:220],
                            severity="low",
                            explanation="Replace subjective qualifiers with exact numeric tolerances, percentiles, or units.",
                            suggested_revision=f"Replace ambiguous qualifier '{amb}' on Page {page.page_number} with an explicit tolerance or unit.",
                            accepted=False,
                        ))
                        break

    extracted_pages = sum(1 for p in doc.pages if p.has_text)
    failed_page_nums = [p.page_number for p in doc.pages if not p.has_text]
    failed_pages = len(failed_page_nums)

    # Cap stored sections at 240 for UI pagination while keeping exact total count visible
    displayed_sections = all_sections[:240]
    recommendation_items = _build_evidence_recommendations(
        doc, missing_info_items, findings, failed_pages, failed_page_nums
    )

    summary = (
        f"Analyzed '{doc.original_filename}' as {profile_label} across {doc.total_pages} page(s) "
        f"({extracted_pages} extracted, {failed_pages} failed/empty). "
        f"Identified {len(all_sections)} structural section(s) ({len(displayed_sections)} displayed), "
        f"{len(missing_sections)} potentially missing area(s), "
        f"{len([m for m in missing_info_items if m.status == 'INCONCLUSIVE'])} inconclusive area(s), "
        f"and {len(recommendation_items)} evidence-linked recommendation(s)."
    )

    report = DocumentAnalysisReport(
        document_id=doc.id,
        document_title=doc.original_filename,
        total_pages=doc.total_pages,
        analyzed_at=datetime.now(timezone.utc).isoformat(),
        inferred_document_category=profile_label,
        document_profile_key=profile_key,
        findings=findings,
        executive_summary=summary,
        missing_sections=missing_sections,
        unsupported_claims=unsupported_claims,
        inconsistencies=inconsistencies,
        verified_findings=verified_findings,
        inconclusive_findings=inconclusive_findings,
        detected_sections=displayed_sections,
        detected_sections_total=len(all_sections),
        detected_sections_displayed=len(displayed_sections),
        missing_info_items=missing_info_items,
        recommendation_items=recommendation_items,
    )

    cache_path = EXTRACTED_DATA_DIR / f"{doc.id}_analysis.json"
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(), f, ensure_ascii=False, indent=2)

    return report


# ─────────────────────────────────────────────────────────────
# CAPABILITY C: ON-DEMAND DOCUMENT-SPECIFIC COMPLIANCE CHECKER
# ─────────────────────────────────────────────────────────────

def load_on_demand_compliance_report(doc_id: str) -> ComplianceReport | None:
    """
    Load a previously requested on-demand compliance assessment for `doc_id` if one exists.
    Ignores legacy automatic 5-check caches cleanly.
    """
    cache_path = EXTRACTED_DATA_DIR / f"{doc_id}_compliance.json"
    if not cache_path.is_file():
        return None
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("mode") != "on_demand" or data.get("needs_standard_clarification"):
            return None
        return ComplianceReport(**data)
    except Exception as exc:
        logger.debug(f"Ignoring unreadable compliance cache for {doc_id}: {exc}")
        return None


def _parse_checklist_lines(text: str, source_page: int | None = None) -> list[dict]:
    """
    Extract individual numbered, bulleted, or normative ('shall'/'must') requirement clauses
    from checklist text or a standard/policy document page.
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []

    raw_items: list[tuple[str | None, str]] = []
    req_start_re = re.compile(
        r"^(?:((?:REQ|FR|NFR|SEC|POL|STD|CHK|AC|AU|CM|IA|SC|SI|CLAUSE|SECTION|R)[-_ ]?\d+(?:[.\-]\d+)*|\d+(?:\.\d+)*|\([a-z0-9]+\)|[-•\*]))(?:\s*[:.\-\)])?\s+(.+)$",
        re.IGNORECASE,
    )

    current_id: str | None = None
    current_buf: list[str] = []

    for ln in lines:
        if (
            _is_boilerplate_or_toc(ln, min_words=2)
            or re.search(r"\.{4,}\s*\d+\s*$", ln)
            or re.match(r"^(?:page|pg\.?)\s+\d+(?:\s+of\s+\d+)?$", ln, re.IGNORECASE)
        ):
            continue
        m = req_start_re.match(ln)
        if m:
            if current_buf:
                raw_items.append((current_id, " ".join(current_buf).strip()))
            prefix = m.group(1).strip()
            body = m.group(2).strip()
            current_id = None if prefix in ("-", "*", "•") else prefix.rstrip(".:-)")
            current_buf = [body]
        elif current_buf and not ln.endswith(":") and len(ln.split()) >= 2:
            current_buf.append(ln)
        else:
            if current_buf:
                raw_items.append((current_id, " ".join(current_buf).strip()))
                current_id = None
                current_buf = []
            if re.search(r"\b(shall|must|required to|needs to|is responsible for|at least|no more than|within)\b", ln.lower()) and len(ln.split()) >= 5:
                raw_items.append((None, ln))

    if current_buf:
        raw_items.append((current_id, " ".join(current_buf).strip()))

    if not raw_items:
        for sent in re.split(r"(?<=[.!?])\s+", text.strip()):
            s_clean = sent.strip()
            if len(s_clean.split()) >= 5 and re.search(r"\b(shall|must|should|required to|needs to|provide|enforce|support|verify)\b", s_clean.lower()):
                if not _is_boilerplate_or_toc(s_clean, min_words=4):
                    raw_items.append((None, s_clean))

    extracted: list[dict] = []
    seen_text: set[str] = set()
    for custom_id, req_text in raw_items:
        clean = re.sub(r"\s+", " ", req_text).strip()
        if len(clean.split()) < 4:
            continue
        if _is_boilerplate_or_toc(clean, min_words=4):
            continue
        key = clean[:120].lower()
        if key in seen_text:
            continue
        seen_text.add(key)

        short_title = clean[:72].rstrip(".,;:") + ("..." if len(clean) > 72 else "")
        extracted.append({
            "custom_id": custom_id,
            "name": short_title,
            "description": clean,
            "source_page": source_page,
        })
    return extracted


_DOMAIN_SCOPE_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Healthcare / HIPAA Protected Health Information", ("hipaa", "protected health information", "patient medical record", "electronic health record", "business associate agreement", "clinical trial patient")),
    ("Payment Card Industry (PCI-DSS)", ("pci-dss", "pci dss", "cardholder data", "payment card", "primary account number", "cvv")),
    ("Mobile Platform (iOS / Android)", ("ios app store", "google play", "mobile biometric", "face id", "touch id", "android apk")),
    ("Automotive / Avionics Functional Safety", ("iso 26262", "do-178c", "airworthiness", "automotive ecu", "asil-d", "asil-c")),
    ("Hardware Synthesis / Physical Facility", ("fpga", "verilog", "vhdl", "asic fabrication", "physical badge access", "fire suppression", "sprinkler system", "hvac control")),
    ("EU GDPR Data Subject Governance", ("gdpr", "data protection officer", "right to erasure", "data subject access request", "supervisory authority")),
]

_NEGATION_MARKERS = (
    "not supported",
    "unsupported",
    "unencrypted",
    "plaintext",
    "plain text",
    "disabled by default",
    "is disabled",
    "are disabled",
    "without authentication",
    "no authentication",
    "no encryption",
    "without encryption",
    "not implemented",
    "no audit log",
    "no backup",
    "omitted",
    "does not support",
    "does not provide",
    "does not enforce",
)


def _parse_manual_requirements_lines(text: str) -> list[dict]:
    """
    Method A parser: preserve EVERY non-empty user-entered line in original order
    without silently merging or dropping requirements. Auto-generates REQ-01, REQ-02...
    when explicit IDs are not supplied.
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    parsed: list[dict] = []
    explicit_id_re = re.compile(
        r"^((?:REQ|FR|NFR|SEC|POL|STD|CHK|AC|AU|CM|IA|SC|SI|CLAUSE|SECTION|R)[-_ ]?\d+(?:[.\-]\d+)*)\s*[:.\-\)]+\s*(.+)$",
        re.IGNORECASE,
    )
    bullet_num_re = re.compile(r"^(?:\d+(?:\.\d+)*[.\):]?|[-•\*])\s+(.+)$")

    for idx, raw_line in enumerate(lines, 1):
        explicit_id: str | None = None
        body = raw_line
        m_exp = explicit_id_re.match(raw_line)
        if m_exp:
            explicit_id = m_exp.group(1).strip().upper()
            body = m_exp.group(2).strip()
        else:
            m_bul = bullet_num_re.match(raw_line)
            if m_bul and len(m_bul.group(1).strip()) >= 3:
                body = m_bul.group(1).strip()

        clean = re.sub(r"\s+", " ", body).strip()
        if not clean:
            continue
        rid = explicit_id or f"REQ-{idx:02d}"
        short_title = clean[:72].rstrip(".,;:") + ("..." if len(clean) > 72 else "")
        parsed.append({
            "id": rid,
            "name": short_title,
            "description": clean,
            "source_page": None,
        })
    return parsed


def extract_requirements_from_standard(
    standard_doc_id: str | None = None,
    checklist_text: str | None = None,
    max_requirements: int = 25,
) -> tuple[list[dict], str, str | None, int]:
    """
    Extract real verifiable requirements from either an uploaded standard/policy/checklist
    document (Method B) OR pasted manual lines (Method A), tracking the total count
    before applying the `max_requirements` cap.

    Returns (requirements_list, resolved_standard_name, source_doc_id, total_extracted_count).
    """
    all_reqs: list[dict] = []
    seen_global: set[str] = set()
    std_name = "Manual Requirements Checklist"
    resolved_doc_id = standard_doc_id

    if standard_doc_id:
        std_doc = load_document(standard_doc_id)
        if not std_doc:
            raise ValueError(f"Standard document '{standard_doc_id}' was not found.")
        std_name = std_doc.original_filename
        for page in std_doc.pages:
            if not page.has_text:
                continue
            page_reqs = _parse_checklist_lines(page.text, source_page=page.page_number)
            for item in page_reqs:
                if len(item["description"].split()) < 5:
                    continue
                gkey = item["description"][:120].lower()
                if gkey in seen_global:
                    continue
                seen_global.add(gkey)
                all_reqs.append(item)
        total_extracted_count = len(all_reqs)
        capped_reqs = all_reqs[:max_requirements]
        formatted: list[dict] = []
        for idx, r in enumerate(capped_reqs, 1):
            rid = r["custom_id"] if r.get("custom_id") and len(r["custom_id"]) <= 18 else f"REQ-{idx:02d}"
            formatted.append({
                "id": rid,
                "name": r["name"],
                "description": r["description"],
                "source_page": r.get("source_page"),
            })
        return formatted, std_name, resolved_doc_id, total_extracted_count

    if checklist_text and checklist_text.strip():
        manual_items = _parse_manual_requirements_lines(checklist_text)
        return manual_items[:max_requirements], std_name, None, len(manual_items)

    return [], std_name, resolved_doc_id, 0


def extract_requirements_preview(
    standard_document_id: str | None = None,
    checklist_text: str | None = None,
    max_requirements: int = 60,
) -> ExtractRequirementsResponse:
    """
    Method B / review helper: extract and return requirements for user review, editing,
    and selection BEFORE running compliance evaluation.
    """
    reqs, std_name, std_id, total_found = extract_requirements_from_standard(
        standard_doc_id=standard_document_id,
        checklist_text=checklist_text,
        max_requirements=max_requirements,
    )
    needs_review = len(reqs) == 0
    clarity_msg = None
    if needs_review:
        clarity_msg = (
            f"No clear requirement clauses or normative obligations ('shall'/'must'/numbered rules) were extracted "
            f"from '{std_name}'. Review the document text or enter requirements manually in Method A."
        )
    elif total_found > 25:
        clarity_msg = (
            f"Extracted {total_found} requirement clauses from '{std_name}'. Showing up to {len(reqs)} below for review; "
            f"please select at most 25 requirements per compliance assessment run."
        )

    return ExtractRequirementsResponse(
        standard_name=std_name,
        standard_document_id=std_id,
        total_extracted=total_found,
        returned_count=len(reqs),
        max_limit=25,
        needs_manual_review=needs_review,
        clarity_message=clarity_msg,
        requirements=[
            ComplianceRequirementInput(
                id=r["id"],
                name=r["name"],
                description=r["description"],
                source_page=r.get("source_page"),
            )
            for r in reqs
        ],
    )


def _extract_numeric_constraints(text: str) -> list[tuple[str, float, str]]:
    """Extract numeric bounds like 'within 200 ms', '<= 5 seconds', 'at least 99%'."""
    low = text.lower()
    patterns = re.findall(
        r"\b(within|under|less than|no more than|at most|<=|<|at least|minimum|>=|>)?\s*(\d+(?:\.\d+)?)\s*(ms|milliseconds?|seconds?|s|minutes?|hours?|%|percent|gb|mb|kb|hz|bits)\b",
        low,
    )
    results = []
    for op, num_str, unit in patterns:
        norm_unit = unit.rstrip("s") if unit not in ("ms", "s", "bits") else unit
        if norm_unit == "millisecond":
            norm_unit = "ms"
        elif norm_unit == "second":
            norm_unit = "s"
        elif norm_unit == "percent":
            norm_unit = "%"
        results.append(((op or "exact").strip(), float(num_str), norm_unit))
    return results


def _build_not_applicable_item(req: dict, target_doc, reason: str) -> ComplianceItem:
    return ComplianceItem(
        id=req["id"],
        requirement_name=req["name"],
        requirement_description=req["description"],
        status="NOT APPLICABLE",
        required_information=req["description"],
        missing_information=[],
        evidence_text=None,
        target_document_title=target_doc.original_filename,
        page_number=None,
        source_standard_page=req.get("source_page"),
        explanation=reason,
        recommendation="Confirm that this requirement lies outside the intended technical/regulatory scope of the target document.",
        suggested_revision=None,
        confidence="HIGH",
        accepted=False,
    )


def _assess_single_requirement_against_target(req: dict, target_doc) -> ComplianceItem:
    """
    Individually verify one extracted requirement against evidence strictly from `target_doc`.
    Supports: COMPLIANT | PARTIALLY COMPLIANT | NON-COMPLIANT | INCONCLUSIVE | NOT APPLICABLE.

    Key invariants:
    - A missing ChromaDB retrieval result alone NEVER causes NON-COMPLIANT.
    - NON-COMPLIANT is assigned only when document evidence contradicts the requirement OR
      when full-document verification confirms an in-scope mandatory obligation is absent.
    - Out-of-scope conditional or domain-specific requirements resolve to NOT APPLICABLE.
    - Insufficient, ambiguous, or unindexed evidence resolves to INCONCLUSIVE.
    """
    req_desc = req["description"]
    req_low = req_desc.lower()
    req_terms = [
        t for t in re.findall(r"\b[a-z0-9\-]{3,}\b", req_low)
        if t not in _REQ_STOPWORDS and not t.isdigit()
    ]
    req_terms = list(dict.fromkeys(req_terms))

    extracted_pages_count = sum(1 for p in target_doc.pages if p.has_text)
    if extracted_pages_count == 0:
        return ComplianceItem(
            id=req["id"],
            requirement_name=req["name"],
            requirement_description=req_desc,
            status="INCONCLUSIVE",
            required_information=req_desc,
            missing_information=["No extractable text pages available in target document."],
            evidence_text=None,
            target_document_title=target_doc.original_filename,
            page_number=None,
            source_standard_page=req.get("source_page"),
            explanation=f"'{target_doc.original_filename}' has 0 extracted text pages, so compliance cannot be verified automatically.",
            recommendation="Run OCR or provide a text-selectable version of the target document before assessing compliance.",
            suggested_revision=None,
            accepted=False,
        )

    full_target_low = " ".join(p.text.lower() for p in target_doc.pages if p.has_text)

    # 1. Explicit conditional scope ("If mobile iOS biometric...", "Where hardware FPGA...")
    conditional_match = re.match(
        r"^(?:if|where|when)\s+([a-z0-9\s\-/]{4,55}?)(?:,|\bare used\b|\bis used\b|\bis enabled\b|\bsupported\b)",
        req_low,
    )
    if conditional_match:
        scope_phrase = conditional_match.group(1).strip()
        scope_words = [
            w for w in re.findall(r"[a-z0-9\-]{3,}", scope_phrase)
            if w not in _REQ_STOPWORDS and w not in ("used", "enabled", "supported", "feature", "mode")
        ]
        if scope_words and not any(re.search(r"\b" + re.escape(w) + r"\b", full_target_low) for w in scope_words):
            return _build_not_applicable_item(
                req,
                target_doc,
                f"Requirement applies conditionally when '{scope_phrase}', which does not appear anywhere in '{target_doc.original_filename}'.",
            )

    # 2. Specialized domain/platform scope check so out-of-scope rules are not penalized as NON-COMPLIANT
    for domain_label, domain_markers in _DOMAIN_SCOPE_RULES:
        if any(m in req_low for m in domain_markers):
            if not any(m in full_target_low for m in domain_markers):
                return _build_not_applicable_item(
                    req,
                    target_doc,
                    f"Requirement falls under '{domain_label}' scope, which is outside the scope of '{target_doc.original_filename}'.",
                )

    candidates, chroma_chunk_count, chroma_hit_count = _gather_substantive_candidates_with_stats(
        target_doc, req_desc, max_candidates=6
    )

    req_constraints = _extract_numeric_constraints(req_desc)
    best_cand = None
    best_matched_terms: list[str] = []
    best_missing_terms: list[str] = []
    best_coverage = 0.0

    for cand in candidates:
        c_low = cand["text"].lower()
        matched = [t for t in req_terms if re.search(r"\b" + re.escape(t) + r"\b", c_low)]
        missing = [t for t in req_terms if t not in matched]
        coverage = len(matched) / max(1, len(req_terms))
        cand_rank = coverage * 0.65 + min(1.0, cand["score"]) * 0.35
        best_rank = best_coverage * 0.65 + min(1.0, best_cand["score"]) * 0.35 if best_cand else -1.0
        if cand_rank > best_rank:
            best_cand = cand
            best_matched_terms = matched
            best_missing_terms = missing
            best_coverage = coverage

    is_mandatory = bool(
        re.search(r"\b(shall|must|mandatory|required to|needs to|prohibited|at least|no more than|within)\b", req_low)
    )
    target_is_normative_spec = bool(
        re.search(r"\b(shall|must|requirement|requirements|specification|compliance|security|policy|control)\b", full_target_low)
    )

    # Whole-document term presence check independent of ChromaDB hits
    doc_matched_terms = [
        t for t in req_terms if re.search(r"\b" + re.escape(t) + r"\b", full_target_low)
    ]
    doc_term_ratio = len(doc_matched_terms) / max(1, len(req_terms))

    if not best_cand or best_coverage < 0.15 or (best_cand["score"] < 0.22 and best_coverage < 0.25):
        # Missing ChromaDB index/retrieval alone CANNOT produce NON-COMPLIANT.
        if chroma_chunk_count == 0 or (chroma_hit_count == 0 and doc_term_ratio >= 0.20):
            return ComplianceItem(
                id=req["id"],
                requirement_name=req["name"],
                requirement_description=req_desc,
                status="INCONCLUSIVE",
                required_information=f"Evidence addressing: {', '.join(req_terms[:8]) or req_desc}",
                missing_information=[
                    "Insufficient ChromaDB retrieval coverage" if chroma_chunk_count > 0 else "Document has 0 indexed ChromaDB vectors",
                    f"Partial terminology overlap without decisive section ({', '.join(doc_matched_terms[:5]) or 'none'})",
                ],
                evidence_text=None,
                target_document_title=target_doc.original_filename,
                page_number=None,
                source_standard_page=req.get("source_page"),
                explanation=(
                    f"Insufficient decisive evidence retrieved for '{target_doc.original_filename}' "
                    f"(indexed vectors: {chroma_chunk_count}, semantic hits: {chroma_hit_count}). "
                    f"Absence of a ChromaDB match alone does not prove non-compliance; manual review is required."
                ),
                recommendation=f"Index '{target_doc.original_filename}' (if unindexed) and manually inspect sections related to: {req_desc}",
                suggested_revision=None,
                accepted=False,
            )

        # Only mark NON-COMPLIANT for absent evidence when verified across all extracted pages of an in-scope mandatory specification
        if is_mandatory and target_is_normative_spec and doc_term_ratio < 0.35:
            return ComplianceItem(
                id=req["id"],
                requirement_name=req["name"],
                requirement_description=req_desc,
                status="NON-COMPLIANT",
                required_information=f"Mandatory provision covering: {', '.join(req_terms[:8]) or req_desc}",
                missing_information=[f"Verified absent across all {extracted_pages_count} extracted page(s): {', '.join(req_terms[:8]) or req['name']}"],
                evidence_text=None,
                target_document_title=target_doc.original_filename,
                page_number=None,
                source_standard_page=req.get("source_page"),
                explanation=(
                    f"Verified across all {extracted_pages_count} extracted page(s) and {chroma_chunk_count} indexed chunk(s) "
                    f"of '{target_doc.original_filename}': while this document defines in-scope system specifications, "
                    f"no qualifying provision satisfies mandatory requirement {req['id']}."
                ),
                recommendation=f"Add specification details to '{target_doc.original_filename}' explicitly satisfying: {req_desc}",
                suggested_revision=f"Specify compliance implementation for {req['id']}: {req_desc}",
                accepted=False,
            )

        return ComplianceItem(
            id=req["id"],
            requirement_name=req["name"],
            requirement_description=req_desc,
            status="INCONCLUSIVE",
            required_information=f"Evidence addressing: {', '.join(req_terms[:8]) or req_desc}",
            missing_information=[f"No clear verification passage found covering: {', '.join(req_terms[:6]) or req['name']}"],
            evidence_text=None,
            target_document_title=target_doc.original_filename,
            page_number=None,
            source_standard_page=req.get("source_page"),
            explanation=(
                f"Evidence in '{target_doc.original_filename}' across {extracted_pages_count} page(s) is insufficient "
                f"to confirm or refute '{req['name']}'."
            ),
            recommendation=f"Verify manually whether '{req['id']}' applies and document an explicit provision if in scope.",
            suggested_revision=None,
            accepted=False,
        )

    evidence_quote = best_cand["text"][:480]
    page_num = best_cand["page_number"]
    cand_score = best_cand["score"]
    c_low_best = best_cand["text"].lower()
    missing_info_list: list[str] = []

    constraint_contradiction = False
    if req_constraints:
        cand_constraints = _extract_numeric_constraints(best_cand["text"])
        for r_op, r_val, r_unit in req_constraints:
            matching_unit = [c for c in cand_constraints if c[2] == r_unit]
            if not matching_unit:
                missing_info_list.append(f"Quantitative specification missing: {r_op} {r_val:g} {r_unit}".strip())
            else:
                c_val = matching_unit[0][1]
                if r_op in ("within", "under", "less than", "no more than", "at most", "<=", "<") and c_val > r_val:
                    constraint_contradiction = True
                    missing_info_list.append(
                        f"Constraint exceeded: target specifies {c_val:g} {r_unit}, exceeding required max {r_val:g} {r_unit}"
                    )
                elif r_op in ("at least", "minimum", ">=", ">") and c_val < r_val:
                    constraint_contradiction = True
                    missing_info_list.append(
                        f"Constraint below threshold: target specifies {c_val:g} {r_unit}, below required {r_val:g} {r_unit}"
                    )

    specific_protocols = re.findall(r"\b(?:aes[- ]\d+|tls\s*\d+(?:\.\d+)?|sha[- ]\d+|oauth2?|saml|mfa|rbac)\b", req_low)
    for proto in specific_protocols:
        if proto not in c_low_best:
            missing_info_list.append(f"Specific mechanism/standard not verified in passage: '{proto.upper()}'")

    explicit_negation_hit = None
    if best_coverage >= 0.25:
        passage_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", c_low_best) if len(s.strip()) >= 12]
        min_sent_overlap = max(2, len(req_terms) // 3)
        for sent in passage_sents:
            sent_hits = sum(1 for t in req_terms if re.search(r"\b" + re.escape(t) + r"\b", sent))
            if sent_hits < min_sent_overlap:
                continue
            for neg in _NEGATION_MARKERS:
                if neg in sent and neg not in req_low:
                    explicit_negation_hit = neg
                    missing_info_list.append(f"Contradicting practice indicated in target passage ('{neg}')")
                    break
            if explicit_negation_hit:
                break

    if best_missing_terms and best_coverage < 0.70:
        missing_info_list.append(f"Unverified requirement aspects: {', '.join(best_missing_terms[:6])}")

    if constraint_contradiction or explicit_negation_hit:
        status = "NON-COMPLIANT"
        conf_level = "HIGH"
        expl = (
            f"Passage on Page {page_num} of '{target_doc.original_filename}' conflicts with requirement criteria "
            f"({'; '.join(missing_info_list)})."
        )
        rec = f"Revise '{target_doc.original_filename}' on Page {page_num} to satisfy required compliance criteria ({'; '.join(missing_info_list)})."
        sugg_rev = f"Update Page {page_num} specification to conform to: {req_desc}"
    elif cand_score >= 0.28 and best_coverage >= 0.60 and not missing_info_list:
        status = "COMPLIANT"
        conf_level = "HIGH" if cand_score >= 0.38 and best_coverage >= 0.70 else "MEDIUM"
        expl = (
            f"Passage on Page {page_num} of '{target_doc.original_filename}' (relevance {cand_score:.2f}, concept match {int(best_coverage*100)}%) "
            f"substantively satisfies the requirement ({', '.join(best_matched_terms[:6])})."
        )
        rec = "Evidence matches requirement criteria; verify during sign-off."
        sugg_rev = None
    elif any(
        def_m in c_low_best
        for def_m in ("maintained separately", "documented separately", "defined elsewhere", "to be determined", "pending review")
    ) and best_coverage < 0.70 and len(
        [
            s for s in re.split(r"(?<=[.!?])\s+|\n+", c_low_best)
            if any(dm in s for dm in ("maintained separately", "documented separately", "defined elsewhere", "to be determined", "pending review"))
            and sum(1 for t in req_terms if re.search(r"\b" + re.escape(t) + r"\b", s)) >= 2
        ]
    ) > 0:
        status = "INCONCLUSIVE"
        conf_level = "LOW"
        expl = (
            f"Passage on Page {page_num} of '{target_doc.original_filename}' references this topic ({', '.join(best_matched_terms[:5])}) "
            f"but defers the operative specification externally or marks it pending."
        )
        rec = f"Review the referenced external specification alongside Page {page_num} to verify compliance for: {req_desc}"
        sugg_rev = f"Incorporate concrete compliance details for {req['id']} directly into Page {page_num}."
    elif (cand_score >= 0.24 and best_coverage >= 0.35) or (len(best_matched_terms) >= 2 and best_coverage >= 0.30 and not constraint_contradiction):
        status = "PARTIALLY COMPLIANT"
        conf_level = "MEDIUM" if len(best_matched_terms) >= 3 else "LOW"
        expl = (
            f"Page {page_num} of '{target_doc.original_filename}' covers part of the requirement ({', '.join(best_matched_terms[:5])}), "
            f"but omits or leaves unverified: {'; '.join(missing_info_list) or 'complete requirement details'}."
        )
        rec = f"Expand Page {page_num} or related sections to address: {'; '.join(missing_info_list) or req_desc}."
        sugg_rev = f"Supplement Page {page_num} to explicitly cover: {'; '.join(missing_info_list) or req_desc}"
    else:
        status = "INCONCLUSIVE"
        conf_level = "LOW"
        expl = (
            f"Candidate passage on Page {page_num} (relevance {cand_score:.2f}) has weak or indirect alignment "
            f"and does not provide sufficient evidence to confirm or refute all criteria."
        )
        rec = f"Perform manual inspection of '{target_doc.original_filename}' around Page {page_num} for: {req_desc}"
        sugg_rev = f"Clarify specification against: {req_desc}"

    return ComplianceItem(
        id=req["id"],
        requirement_name=req["name"],
        requirement_description=req_desc,
        status=status,
        required_information=req_desc,
        missing_information=missing_info_list,
        evidence_text=evidence_quote,
        target_document_title=target_doc.original_filename,
        page_number=page_num,
        source_standard_page=req.get("source_page"),
        explanation=expl,
        recommendation=rec,
        suggested_revision=sugg_rev,
        confidence=conf_level,
        accepted=False,
    )


def evaluate_on_demand_compliance(
    target_document_id: str,
    standard_document_id: str | None = None,
    standard_name: str | None = None,
    checklist_text: str | None = None,
    custom_requirements: list[ComplianceRequirementInput] | None = None,
) -> ComplianceReport:
    """
    Run an explicit on-demand compliance evaluation of `target_document_id` against a
    user-provided standard document, manual checklist lines (Method A), or reviewed/selected
    extracted requirements (Method B).
    Never invents clauses and never compares a standard against itself.
    """
    target_doc = load_document(target_document_id)
    if not target_doc:
        raise ValueError(f"Target document '{target_document_id}' not found.")

    resolved_std_doc_id = standard_document_id
    has_custom = bool(custom_requirements and len(custom_requirements) > 0)
    if not has_custom and not resolved_std_doc_id and not (checklist_text and checklist_text.strip()) and standard_name:
        clean_std = standard_name.strip().lower()
        for doc_sum in load_all_documents():
            if doc_sum.id == target_document_id:
                continue
            fname_low = doc_sum.original_filename.lower()
            if clean_std in fname_low or fname_low in clean_std:
                resolved_std_doc_id = doc_sum.id
                break

    if not has_custom and not resolved_std_doc_id and not (checklist_text and checklist_text.strip()):
        missing_std_label = standard_name or "the applicable compliance standard or checklist"
        msg = (
            f"Cannot check '{target_doc.original_filename}' against '{missing_std_label}' because its "
            f"requirements have not been provided. Please enter requirements manually (Method A) or upload a "
            f"reference standard/checklist (Method B)."
        )
        return ComplianceReport(
            document_id=target_doc.id,
            document_title=target_doc.original_filename,
            standard_name=standard_name or "Unprovided Standard",
            standard_document_id=None,
            standard_source="clarification_required",
            mode="on_demand",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            needs_standard_clarification=True,
            clarification_message=msg,
            requirements_extracted_total=0,
            requirements_evaluated_count=0,
            requirements_limit=25,
            requirements_truncated=False,
            items=[],
            summary=msg,
        )

    if resolved_std_doc_id and resolved_std_doc_id == target_document_id:
        raise ValueError("Reference standard/checklist and target document cannot be the same file.")

    req_limit = 25
    if has_custom:
        cleaned_custom = [r for r in custom_requirements if r.description and r.description.strip()]
        total_extracted = len(cleaned_custom)
        requirements = [
            {
                "id": (r.id.strip() if r.id and r.id.strip() else f"REQ-{i:02d}"),
                "name": (r.name.strip() if r.name and r.name.strip() else r.description.strip()[:72]),
                "description": r.description.strip(),
                "source_page": r.source_page,
            }
            for i, r in enumerate(cleaned_custom[:req_limit], 1)
        ]
        used_std_id = resolved_std_doc_id
        resolved_std_name = standard_name or ("Uploaded Reference Standard" if used_std_id else "Manual Requirements Checklist")
        if used_std_id:
            sdoc = load_document(used_std_id)
            if sdoc:
                resolved_std_name = sdoc.original_filename
    else:
        requirements, resolved_std_name, used_std_id, total_extracted = extract_requirements_from_standard(
            standard_doc_id=resolved_std_doc_id,
            checklist_text=checklist_text,
            max_requirements=req_limit,
        )

    if not requirements:
        msg = (
            f"No verifiable numbered, bulleted, or normative requirements could be extracted "
            f"from '{standard_name or resolved_std_name}'. Review the source text or enter requirements manually."
        )
        return ComplianceReport(
            document_id=target_doc.id,
            document_title=target_doc.original_filename,
            standard_name=standard_name or resolved_std_name,
            standard_document_id=used_std_id,
            standard_source="clarification_required",
            mode="on_demand",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            needs_standard_clarification=True,
            clarification_message=msg,
            requirements_extracted_total=0,
            requirements_evaluated_count=0,
            requirements_limit=req_limit,
            requirements_truncated=False,
            items=[],
            summary=msg,
        )

    items: list[ComplianceItem] = []
    counts = {
        "COMPLIANT": 0,
        "PARTIALLY COMPLIANT": 0,
        "NON-COMPLIANT": 0,
        "INCONCLUSIVE": 0,
        "NOT APPLICABLE": 0,
    }

    for req in requirements:
        item = _assess_single_requirement_against_target(req, target_doc)
        items.append(item)
        counts[item.status] = counts.get(item.status, 0) + 1

    was_truncated = total_extracted > len(items)
    not_evaluated_count = max(0, total_extracted - len(items))
    verifiable_denom = counts["COMPLIANT"] + counts["PARTIALLY COMPLIANT"] + counts["NON-COMPLIANT"]
    if verifiable_denom > 0:
        rate_pct = round(100.0 * counts["COMPLIANT"] / verifiable_denom, 1)
        rate_expl = (
            f"Document match rate: {counts['COMPLIANT']} / {verifiable_denom} = {rate_pct:.1f}% "
            f"(denominator = COMPLIANT + PARTIALLY COMPLIANT + NON-COMPLIANT; excludes "
            f"{counts['INCONCLUSIVE']} INCONCLUSIVE and {counts['NOT APPLICABLE']} NOT APPLICABLE requirement(s))."
        )
    else:
        rate_pct = None
        rate_expl = (
            f"No compliance percentage computed because all {len(items)} evaluated requirement(s) resolved to "
            f"INCONCLUSIVE ({counts['INCONCLUSIVE']}) or NOT APPLICABLE ({counts['NOT APPLICABLE']})."
        )

    display_std = standard_name.strip() if standard_name and standard_name.strip() else resolved_std_name
    limit_note = (
        f"Extraction & evaluation counts: {total_extracted} requirement(s) extracted, {len(items)} evaluated "
        f"(25-requirement limit per run). {not_evaluated_count} additional extracted requirement(s) were not evaluated — "
        f"provide targeted sections or a focused checklist to assess the remaining {not_evaluated_count} requirement(s)."
        if was_truncated
        else f"Extraction & evaluation counts: {total_extracted} requirement(s) extracted, {len(items)} evaluated (up to {req_limit} requirements per on-demand run)."
    )
    summary = (
        f"Document-level assessment of '{target_doc.original_filename}' against '{display_std}' "
        f"({total_extracted} extracted, {len(items)} evaluated): "
        f"{counts['COMPLIANT']} COMPLIANT, {counts['PARTIALLY COMPLIANT']} PARTIALLY COMPLIANT, "
        f"{counts['NON-COMPLIANT']} NON-COMPLIANT, {counts['INCONCLUSIVE']} INCONCLUSIVE, "
        f"{counts['NOT APPLICABLE']} NOT APPLICABLE. {rate_expl} {limit_note} "
        f"DOCUMIND provides an evidence-based document assessment using MiniLM and ChromaDB, "
        f"not official regulatory certification or proof of operational/organisational compliance."
    )

    report = ComplianceReport(
        document_id=target_doc.id,
        document_title=target_doc.original_filename,
        standard_name=display_std,
        standard_document_id=used_std_id,
        standard_source="uploaded_document" if used_std_id else "checklist_text",
        mode="on_demand",
        evaluated_at=datetime.now(timezone.utc).isoformat(),
        compliant_count=counts["COMPLIANT"],
        partially_compliant_count=counts["PARTIALLY COMPLIANT"],
        non_compliant_count=counts["NON-COMPLIANT"],
        inconclusive_count=counts["INCONCLUSIVE"],
        not_applicable_count=counts["NOT APPLICABLE"],
        missing_count=len([it for it in items if it.missing_information]),
        manual_review_count=counts["INCONCLUSIVE"],
        compliance_rate_percent=rate_pct,
        compliance_rate_explanation=rate_expl,
        needs_standard_clarification=False,
        clarification_message=None,
        requirements_extracted_total=total_extracted,
        requirements_evaluated_count=len(items),
        requirements_limit=req_limit,
        requirements_truncated=was_truncated,
        items=items,
        summary=summary,
    )

    cache_path = EXTRACTED_DATA_DIR / f"{target_doc.id}_compliance.json"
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
