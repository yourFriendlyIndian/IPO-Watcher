"""Downloads, parses, and AI-analyzes a Red Herring Prospectus PDF."""
import json
import re
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Optional

import pdfplumber

from ai.provider_factory import get_provider
from ai.base_provider import AIMessage
from config import config

SECTION_HEADERS = [
    "RISK FACTORS",
    "OBJECTS OF THE ISSUE",
    "FINANCIAL STATEMENTS",
    "INDUSTRY OVERVIEW",
    "BUSINESS OVERVIEW",
    "OUR PROMOTERS",
    "LITIGATION",
    "BASIS OF ISSUE PRICE",
    "SUMMARY FINANCIAL INFORMATION",
    "MANAGEMENT",
]


@dataclass
class RHPAnalysis:
    company_name: str
    issue_size_cr: Optional[float] = None
    price_band: Optional[str] = None
    lot_size: Optional[int] = None
    objects_of_issue: list[str] = field(default_factory=list)
    key_risks: list[str] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)
    positive_factors: list[str] = field(default_factory=list)
    promoter_holding_pct: Optional[float] = None
    debt_equity_ratio: Optional[float] = None
    pe_ratio: Optional[float] = None
    ai_sentiment: str = "neutral"
    ai_recommendation: str = "neutral"
    ai_reasoning: str = ""
    confidence_score: float = 0.5
    pages_analyzed: int = 0
    error: Optional[str] = None


def analyze_rhp(pdf_path: Path, company_name: str) -> dict:
    """Full pipeline: extract text → chunk → AI analysis → structured result."""
    try:
        sections = _extract_sections(pdf_path)
        if not sections:
            return asdict(RHPAnalysis(company_name=company_name, error="Could not extract text from PDF"))

        chunk_results = _analyze_chunks(sections, company_name)
        final = _synthesize(chunk_results, company_name, len(sections))
        return asdict(final)

    except Exception as e:
        return asdict(RHPAnalysis(company_name=company_name, error=str(e)))


def _extract_sections(pdf_path: Path) -> dict[str, str]:
    """Extract text by section from the PDF."""
    sections = {}
    current_section = "GENERAL"
    current_text = []
    page_count = 0

    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages[:config.MAX_PDF_PAGES]:
                page_count += 1
                text = page.extract_text() or ""
                lines = text.split("\n")

                for line in lines:
                    upper = line.strip().upper()
                    matched = next((h for h in SECTION_HEADERS if h in upper), None)
                    if matched and len(line.strip()) < 80:
                        if current_text:
                            sections[current_section] = "\n".join(current_text)
                        current_section = matched
                        current_text = []
                    else:
                        current_text.append(line)

        if current_text:
            sections[current_section] = "\n".join(current_text)

    except Exception as e:
        raise RuntimeError(f"PDF extraction failed: {e}") from e

    return sections


def _chunk_text(text: str, max_tokens: int) -> list[str]:
    """Split text into chunks of approximately max_tokens."""
    provider = get_provider()
    words = text.split()
    chunks = []
    current_chunk = []
    current_tokens = 0

    for word in words:
        word_tokens = max(1, len(word) // 3)
        if current_tokens + word_tokens > max_tokens and current_chunk:
            chunks.append(" ".join(current_chunk))
            current_chunk = [word]
            current_tokens = word_tokens
        else:
            current_chunk.append(word)
            current_tokens += word_tokens

    if current_chunk:
        chunks.append(" ".join(current_chunk))

    return chunks


def _analyze_chunks(sections: dict, company_name: str) -> list[dict]:
    """Run AI analysis on each key section."""
    provider = get_provider()
    prompt_template = (Path(__file__).parent.parent / "ai" / "prompts" / "rhp_analysis.txt").read_text()

    results = []
    priority_sections = ["RISK FACTORS", "OBJECTS OF THE ISSUE", "BASIS OF ISSUE PRICE",
                         "SUMMARY FINANCIAL INFORMATION", "OUR PROMOTERS", "LITIGATION"]

    for section_name in priority_sections:
        text = sections.get(section_name, "")
        if not text or len(text.strip()) < 100:
            continue

        chunks = _chunk_text(text, config.CHUNK_SIZE_TOKENS)
        for i, chunk in enumerate(chunks[:3]):  # max 3 chunks per section
            try:
                response = provider.complete(
                    messages=[AIMessage(
                        role="user",
                        content=f"Company: {company_name}\nSection: {section_name} (chunk {i+1}/{len(chunks)})\n\n{chunk}"
                    )],
                    system_prompt=prompt_template,
                    max_tokens=1500,
                    temperature=0.2,
                )
                parsed = _parse_json_response(response.content)
                if parsed:
                    parsed["section"] = section_name
                    results.append(parsed)
            except Exception:
                continue

    return results


def _synthesize(chunk_results: list[dict], company_name: str, pages_analyzed: int) -> RHPAnalysis:
    """Combine chunk results into a single RHPAnalysis."""
    all_risks = []
    all_red_flags = []
    all_positives = []
    all_objects = []
    sentiments = []

    for r in chunk_results:
        all_risks.extend(r.get("risk_factors", []))
        all_red_flags.extend(r.get("red_flags", []))
        all_positives.extend(r.get("positive_factors", []))
        all_objects.extend(r.get("objects_of_issue", []))
        if r.get("sentiment"):
            sentiments.append(r["sentiment"])

    # Determine overall sentiment
    pos = sentiments.count("positive")
    neg = sentiments.count("negative")
    overall_sentiment = "positive" if pos > neg else ("negative" if neg > pos else "neutral")
    recommendation = "subscribe" if overall_sentiment == "positive" else (
        "avoid" if overall_sentiment == "negative" else "neutral"
    )
    confidence = min(0.9, 0.4 + len(chunk_results) * 0.1)

    # Synthesize reasoning
    reasoning = f"Analysis based on {len(chunk_results)} sections. "
    if all_red_flags:
        reasoning += f"Key concerns: {'; '.join(all_red_flags[:2])}. "
    if all_positives:
        reasoning += f"Positives: {'; '.join(all_positives[:2])}."

    return RHPAnalysis(
        company_name=company_name,
        objects_of_issue=list(dict.fromkeys(all_objects))[:5],
        key_risks=list(dict.fromkeys(all_risks))[:8],
        red_flags=list(dict.fromkeys(all_red_flags))[:5],
        positive_factors=list(dict.fromkeys(all_positives))[:5],
        ai_sentiment=overall_sentiment,
        ai_recommendation=recommendation,
        ai_reasoning=reasoning,
        confidence_score=round(confidence, 2),
        pages_analyzed=pages_analyzed,
    )


def _parse_json_response(text: str) -> Optional[dict]:
    try:
        # Extract JSON block if wrapped in markdown
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        # Try direct parse
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(text[start:end])
    except (json.JSONDecodeError, ValueError):
        pass
    return None
