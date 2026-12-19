"""Parses BeyondGTAClips POSTING*.md files or sidecar .txt files into platform-ready metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_HASHTAGS = ["#GTA6", "#GTAVI", "#GTAClips", "#GamingShorts", "#ViceCity"]
STYLE_SUFFIX_RE = re.compile(
    r"__(hookcard|stack|news|bubble|cinematic|fullscreen)$",
    flags=re.IGNORECASE,
)
DATE_INDEX_PREFIX_RE = re.compile(r"^(?:\d{4}-\d{2}-\d{2}[_-]+)?\d{1,2}[_-]+")


@dataclass
class ClipMetadata:
    title: str
    caption: str
    hashtags: list[str] = field(default_factory=lambda: list(DEFAULT_HASHTAGS))

    @property
    def youtube_title(self) -> str:
        base = _strip_markdown(self.title).strip()
        if "#shorts" not in base.lower() and len(base) <= 91:
            base = f"{base} #Shorts"
        return base[:100]

    @property
    def full_caption(self) -> str:
        clean_caption = _strip_markdown(self.caption).strip()
        existing_lower = clean_caption.lower()
        missing_tags = [t for t in self.hashtags if t.lower() not in existing_lower]
        if missing_tags:
            return f"{clean_caption}\n\n{' '.join(missing_tags)}".strip()
        return clean_caption

    @property
    def youtube_tags(self) -> list[str]:
        seen: set[str] = set()
        tags: list[str] = []
        for t in self.hashtags:
            clean = t.lstrip("#").strip()
            if clean and clean.lower() not in seen:
                seen.add(clean.lower())
                tags.append(clean)
        return tags[:15]


def _strip_markdown(text: str) -> str:
    """Removes raw Markdown formatting (**bold**, *italic*, `code`) so captions stay clean."""
    cleaned = re.sub(r"[*_`]+", "", text)
    cleaned = re.sub(r"^\s*[:—-]+\s*", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip().strip('"').strip("'")


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"['’]", "", text.lower())
    return re.sub(r"[^a-z0-9]+", " ", cleaned).strip()


def _humanize_filename(video_filename: str) -> str:
    stem = Path(video_filename).stem
    stem = STYLE_SUFFIX_RE.sub("", stem)
    stem = DATE_INDEX_PREFIX_RE.sub("", stem)
    words = [w for w in re.split(r"[-_]+", stem) if w]
    if not words:
        return "Insane GTA 6 Moment"
    return " ".join(words).title()


def _extract_slug(video_filename: str) -> str:
    stem = Path(video_filename).stem
    stem = STYLE_SUFFIX_RE.sub("", stem)
    stem = DATE_INDEX_PREFIX_RE.sub("", stem)
    return _normalize_text(stem)


def parse_sidecar_txt(txt_content: str, video_filename: str) -> ClipMetadata:
    lines = [_strip_markdown(line) for line in txt_content.splitlines() if line.strip()]
    if not lines:
        return fallback_metadata(video_filename)

    title = lines[0][:95]
    hashtags = re.findall(r"#[A-Za-z0-9_]+", txt_content)
    caption_lines = [line for line in lines[1:] if not re.fullmatch(r"(?:#[A-Za-z0-9_]+\s*)+", line)]
    caption = "\n".join(caption_lines).strip() or f"{title} — GTA 6 daily viral clip!"
    return ClipMetadata(title=title, caption=caption, hashtags=hashtags or list(DEFAULT_HASHTAGS))


def parse_posting_markdown(md_content: str, video_filename: str) -> ClipMetadata | None:
    """Matches a clip inside one or more combined POSTING*.md files by exact filename or slug."""
    exact_name = Path(video_filename).name.lower()
    exact_stem = Path(video_filename).stem.lower()
    slug = _extract_slug(video_filename)

    sections = re.split(r"(?m)^##+\s+", md_content)
    best_section = ""

    # Pass 1: Exact filename match (most reliable across multiple daily packs)
    for sec in sections:
        sec_lower = sec.lower()
        if exact_name in sec_lower or exact_stem in sec_lower:
            best_section = sec
            break

    # Pass 2: Normalized slug match (handles minor naming variations)
    if not best_section and slug:
        for sec in sections:
            if slug in _normalize_text(sec):
                best_section = sec
                break

    if not best_section:
        return None

    # Prefer explicit **Title:** line if present; otherwise fall back to section header
    title_match = re.search(
        r"(?im)^\s*(?:\*\*Title\s*:\*\*|\*\*Title\*\*\s*:|Title\s*:)\s*(.+)$",
        best_section,
    )
    if title_match:
        clean_title = _strip_markdown(title_match.group(1))
    else:
        first_line = best_section.splitlines()[0].strip()
        clean_title = _strip_markdown(first_line)
        clean_title = re.sub(r"^(Clip\s*\d+\s*[:—-]\s*)", "", clean_title, flags=re.IGNORECASE).strip()

    if not clean_title:
        clean_title = _humanize_filename(video_filename)

    # Match both "**Caption:**\nText" and "**Caption**: Text" without leaking trailing "**"
    caption_match = re.search(
        r"(?is)(?:\*\*Caption\s*:\*\*|\*\*Caption\*\*\s*[:—-]|Caption\s*[:—-])\s*\n?\s*(.+?)(?:\n\s*\n|\n\*\*|\n#|$)",
        best_section,
    )
    hook_match = re.search(
        r"(?is)(?:\*\*(?:On-Screen\s+Hook|Hook\s*A)\s*:\*\*|\*\*(?:On-Screen\s+Hook|Hook\s*A)\*\*\s*[:—-]|(?:On-Screen\s+Hook|Hook\s*A)\s*[:—-])\s*(.+?)(?:\n|$)",
        best_section,
    )

    # Prefer dedicated **Hashtags:** block; fall back to all hashtags in section
    hashtags_block = re.search(
        r"(?is)(?:\*\*Hashtags\s*:\*\*|\*\*Hashtags\*\*\s*:|Hashtags\s*:)\s*\n?\s*(.+?)(?:\n\s*\n|\n##|$)",
        best_section,
    )
    if hashtags_block:
        hashtags = re.findall(r"#[A-Za-z0-9_]+", hashtags_block.group(1))
    else:
        hashtags = re.findall(r"#[A-Za-z0-9_]+", best_section)

    if caption_match:
        caption = _strip_markdown(caption_match.group(1))
    elif hook_match:
        caption = _strip_markdown(hook_match.group(1))
    else:
        caption = f"{clean_title} — Daily GTA 6 viral moment!"

    return ClipMetadata(
        title=clean_title[:95],
        caption=caption,
        hashtags=hashtags[:12] if hashtags else list(DEFAULT_HASHTAGS),
    )


def fallback_metadata(video_filename: str) -> ClipMetadata:
    title = _humanize_filename(video_filename)
    return ClipMetadata(
        title=f"{title} | GTA 6",
        caption=f"{title} — What would you do in GTA 6 Vice City?",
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
