"""Parses BeyondGTAClips POSTING*.md files or sidecar .txt files into platform-ready metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_HASHTAGS = ["#GTA6", "#GTAVI", "#GTAClips", "#GamingShorts", "#ViceCity"]


@dataclass
class ClipMetadata:
    title: str
    caption: str
    hashtags: list[str] = field(default_factory=lambda: list(DEFAULT_HASHTAGS))

    @property
    def youtube_title(self) -> str:
        base = self.title.strip()
        if "#shorts" not in base.lower() and len(base) <= 91:
            base = f"{base} #Shorts"
        return base[:100]

    @property
    def full_caption(self) -> str:
        tag_str = " ".join(self.hashtags)
        if tag_str and tag_str not in self.caption:
            return f"{self.caption.strip()}\n\n{tag_str}".strip()
        return self.caption.strip()

    @property
    def youtube_tags(self) -> list[str]:
        return [t.lstrip("#") for t in self.hashtags if t.startswith("#")][:15]


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"['’]", "", text.lower())
    return re.sub(r"[^a-z0-9]+", " ", cleaned).strip()


def _humanize_filename(video_filename: str) -> str:
    stem = Path(video_filename).stem
    stem = re.sub(r"__(hookcard|stack|news|bubble|cinematic)$", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"^\d+[_-]+", "", stem)
    words = [w for w in re.split(r"[-_]+", stem) if w]
    if not words:
        return "Insane GTA 6 Moment"
    return " ".join(words).title()


def _extract_slug(video_filename: str) -> str:
    stem = Path(video_filename).stem
    stem = re.sub(r"__(hookcard|stack|news|bubble|cinematic)$", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"^\d+[_-]+", "", stem)
    return _normalize_text(stem)


def parse_sidecar_txt(txt_content: str, video_filename: str) -> ClipMetadata:
    lines = [line.strip() for line in txt_content.splitlines() if line.strip()]
    if not lines:
        return fallback_metadata(video_filename)

    title = lines[0][:95]
    hashtags = re.findall(r"#[A-Za-z0-9_]+", txt_content)
    caption_lines = [line for line in lines[1:] if not re.fullmatch(r"(?:#[A-Za-z0-9_]+\s*)+", line)]
    caption = "\n".join(caption_lines).strip() or f"{title} — GTA 6 daily viral clip!"
    return ClipMetadata(title=title, caption=caption, hashtags=hashtags or list(DEFAULT_HASHTAGS))


def parse_posting_markdown(md_content: str, video_filename: str) -> ClipMetadata | None:
    """Matches a clip inside a BeyondGTAClips POSTING*.md file by filename or slug."""
    slug = _extract_slug(video_filename)
    sections = re.split(r"(?m)^##+\s+", md_content)
    best_section = ""

    for sec in sections:
        sec_norm = _normalize_text(sec)
        if slug and slug in sec_norm:
            best_section = sec
            break

    if not best_section:
        return None

    first_line = best_section.splitlines()[0].strip()
    clean_title = re.sub(r"[*_`]+", "", first_line)
    clean_title = re.sub(r"^(Clip\s*\d+\s*[:—-]\s*)", "", clean_title, flags=re.IGNORECASE).strip()
    if not clean_title:
        clean_title = _humanize_filename(video_filename)

    # Try to grab Caption block or Hook A
    caption_match = re.search(
        r"(?is)(?:\*\*Caption\*\*|Caption)\s*[:—-]\s*(.+?)(?:\n\s*\n|\n\*\*|\n#|$)",
        best_section,
    )
    hook_match = re.search(
        r"(?is)(?:\*\*Hook\s*A\*\*|Hook\s*A)\s*[:—-]\s*(.+?)(?:\n|$)",
        best_section,
    )
    hashtags = re.findall(r"#[A-Za-z0-9_]+", best_section)

    if caption_match:
        caption = caption_match.group(1).strip().strip('"')
    elif hook_match:
        caption = hook_match.group(1).strip().strip('"')
    else:
        caption = f"{clean_title} — Daily GTA 6 viral moments!"

    return ClipMetadata(
        title=clean_title[:95],
        caption=caption,
        hashtags=hashtags[:12] if hashtags else list(DEFAULT_HASHTAGS),
    )


def fallback_metadata(video_filename: str) -> ClipMetadata:
    title = _humanize_filename(video_filename)
    return ClipMetadata(
        title=f"{title} | GTA 6",
        caption=f"{title} — What would you do first in Vice City? 🎮🔥",
        hashtags=list(DEFAULT_HASHTAGS),
    )


def resolve_metadata(
    video_filename: str,
    sidecar_txt: str | None = None,
    posting_md: str | None = None,
) -> ClipMetadata:
    if sidecar_txt:
        return parse_sidecar_txt(sidecar_txt, video_filename)
    if posting_md:
        parsed = parse_posting_markdown(posting_md, video_filename)
        if parsed:
            return parsed
    return fallback_metadata(video_filename)
