"""Searches YouTube for IPO-Watcher analyst videos and summarizes their recommendations."""
import json
import re
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from googleapiclient.discovery import build
from youtube_transcript_api import YouTubeTranscriptApi, TranscriptsDisabled, NoTranscriptFound

from ai.provider_factory import get_provider
from ai.base_provider import AIMessage
from config import config

# Trusted Indian finance channel IDs (prioritized in search)
TRUSTED_CHANNELS = [
    "UCh9MdmKWAMcFMxiiFzS4FNg",  # Pranjal Kamra
    "UCsvqVGtbbyHaMoevxPAq9Fg",  # CA Rachana Ranade
    "UCqW8jxh4tH1Z1sWPbkGWL4g",  # Akshat Shrivastava
]


@dataclass
class YouTubeAnalysis:
    videos_analyzed: int = 0
    analyst_recommendations: list[dict] = field(default_factory=list)
    consensus: str = "mixed"         # "subscribe" | "avoid" | "mixed"
    sentiment_score: float = 0.0     # -1.0 to 1.0
    key_themes: list[str] = field(default_factory=list)
    top_concerns: list[str] = field(default_factory=list)
    ai_summary: str = ""
    error: Optional[str] = None


def analyze_youtube(company_name: str, ipo_open_date: Optional[str] = None) -> dict:
    """Search YouTube, fetch transcripts, and summarize analyst sentiment."""
    try:
        videos = _search_videos(company_name, ipo_open_date)
        if not videos:
            return asdict(YouTubeAnalysis(error="No analyst videos found"))

        recommendations = []
        for video in videos[:6]:
            transcript = _get_transcript(video["id"])
            if not transcript:
                continue
            analysis = _analyze_transcript(transcript, company_name, video["title"])
            if analysis:
                analysis["channel"] = video.get("channel_title", "Unknown")
                analysis["video_title"] = video["title"]
                analysis["video_id"] = video["id"]
                recommendations.append(analysis)

        if not recommendations:
            return asdict(YouTubeAnalysis(error="Could not fetch transcripts for any videos"))

        return asdict(_aggregate_recommendations(recommendations))

    except Exception as e:
        return asdict(YouTubeAnalysis(error=str(e)))


def _search_videos(company_name: str, ipo_open_date: Optional[str] = None) -> list[dict]:
    if not config.YOUTUBE_API_KEY:
        return []

    youtube = build("youtube", "v3", developerKey=config.YOUTUBE_API_KEY)
    query = f"{company_name} IPO-Watcher review analysis"

    # Published within 45 days of IPO-Watcher open date
    published_after = None
    if ipo_open_date:
        try:
            open_dt = datetime.strptime(ipo_open_date, "%d-%b-%Y")
            published_after = (open_dt - timedelta(days=45)).strftime("%Y-%m-%dT00:00:00Z")
        except ValueError:
            pass

    search_kwargs = {
        "q": query,
        "type": "video",
        "maxResults": 10,
        "order": "relevance",
        "relevanceLanguage": "en",
        "part": "snippet",
    }
    if published_after:
        search_kwargs["publishedAfter"] = published_after

    response = youtube.search().list(**search_kwargs).execute()
    videos = []
    for item in response.get("items", []):
        video_id = item["id"]["videoId"]
        snippet = item["snippet"]
        title = snippet.get("title", "")

        # Filter: title must mention the company or "IPO-Watcher"
        if company_name.split()[0].lower() not in title.lower() and "ipo" not in title.lower():
            continue

        videos.append({
            "id": video_id,
            "title": title,
            "channel_title": snippet.get("channelTitle", ""),
            "published_at": snippet.get("publishedAt", ""),
        })

    return videos


def _get_transcript(video_id: str) -> Optional[str]:
    try:
        transcript_list = YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "en-IN"])
        return " ".join(entry["text"] for entry in transcript_list)
    except (TranscriptsDisabled, NoTranscriptFound):
        return None
    except Exception:
        return None


def _analyze_transcript(transcript: str, company_name: str, video_title: str) -> Optional[dict]:
    provider = get_provider()
    prompt_template = (Path(__file__).parent.parent / "ai" / "prompts" / "youtube_summary.txt").read_text()

    # Truncate transcript to ~4000 tokens
    max_chars = config.CHUNK_SIZE_TOKENS * 3
    if len(transcript) > max_chars:
        transcript = transcript[:max_chars] + "... [truncated]"

    try:
        response = provider.complete(
            messages=[AIMessage(
                role="user",
                content=f"Company: {company_name}\nVideo Title: {video_title}\n\nTranscript:\n{transcript}"
            )],
            system_prompt=prompt_template,
            max_tokens=800,
            temperature=0.2,
        )
        return _parse_json_response(response.content)
    except Exception:
        return None


def _aggregate_recommendations(recommendations: list[dict]) -> YouTubeAnalysis:
    subscribe_count = sum(1 for r in recommendations if r.get("recommendation") == "subscribe")
    avoid_count = sum(1 for r in recommendations if r.get("recommendation") == "avoid")
    total = len(recommendations)

    if subscribe_count > avoid_count and subscribe_count >= total * 0.5:
        consensus = "subscribe"
        sentiment_score = subscribe_count / total
    elif avoid_count > subscribe_count and avoid_count >= total * 0.5:
        consensus = "avoid"
        sentiment_score = -(avoid_count / total)
    else:
        consensus = "mixed"
        sentiment_score = (subscribe_count - avoid_count) / total if total else 0.0

    all_concerns = []
    all_themes = []
    for r in recommendations:
        all_concerns.extend(r.get("main_concerns", []))
        all_themes.extend(r.get("key_reasons", []))

    summary = (
        f"{total} analyst video(s) analyzed. "
        f"Consensus: {consensus} ({subscribe_count} subscribe, {avoid_count} avoid). "
    )
    if all_concerns:
        summary += f"Top concern: {all_concerns[0]}."

    return YouTubeAnalysis(
        videos_analyzed=total,
        analyst_recommendations=recommendations,
        consensus=consensus,
        sentiment_score=round(sentiment_score, 3),
        key_themes=list(dict.fromkeys(all_themes))[:5],
        top_concerns=list(dict.fromkeys(all_concerns))[:5],
        ai_summary=summary,
    )


def _parse_json_response(text: str) -> Optional[dict]:
    try:
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(text[start:end])
    except (json.JSONDecodeError, ValueError):
        pass
    return None
