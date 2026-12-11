"""Automated verification tests for GTA Clips VI Auto-Publisher Agent."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import AgentConfig
from main import run_agent
from utils.caption_parser import resolve_metadata
from utils.token_store import persist_rotated_tokens


def test_posting_md_parsing() -> None:
    sample_md = """
# Batch 4 Posting Pack

## Clip 1 — JASON'S NEW ABILITY
**Hook A:** Jason's slow-mo ability on a moving seaplane is unreal
**Caption:** GTA 6 Combat Focus on a seaplane wing with Lucia taking off. Would you survive this mission?
#GTA6 #GTAVI #TechnoGamerz #Lucia
"""
    meta = resolve_metadata(
        video_filename="01_jasons-new-ability__hookcard.mp4",
        posting_md=sample_md,
    )
    assert "JASON" in meta.title.upper(), f"Unexpected title: {meta.title}"
    assert "#Shorts" in meta.youtube_title, f"Missing #Shorts tag: {meta.youtube_title}"
    assert "#TechnoGamerz" in meta.hashtags, f"Missing hashtag: {meta.hashtags}"
    assert "Combat Focus" in meta.caption, f"Unexpected caption: {meta.caption}"


def test_sidecar_txt_parsing() -> None:
    txt = "GTA 6 Too Real\nPolice impounded Jason's car while he escaped on a bicycle!\n#GTA6 #CoryxKenshin"
    meta = resolve_metadata("01_gta-6-too-real__stack.mp4", sidecar_txt=txt)
    assert meta.title == "GTA 6 Too Real"
    assert "#CoryxKenshin" in meta.hashtags


def test_default_platform_toggles() -> None:
    cfg = AgentConfig(
        dry_run=True,
        enable_youtube=True,
        enable_tiktok=True,
        enable_facebook=False,
        enable_instagram=False,
    )
    assert cfg.enabled_platforms() == ["youtube", "tiktok"]

    cfg.enable_facebook = True
    cfg.enable_instagram = True
    assert cfg.enabled_platforms() == ["youtube", "tiktok", "facebook", "instagram"]


def test_dry_run_orchestrator() -> None:
    cfg = AgentConfig(
        dry_run=True,
        enable_youtube=True,
        enable_tiktok=True,
        enable_facebook=True,
        enable_instagram=False,
    )
    res = run_agent(cfg)
    assert res["status"] == "dry_run_ok"
    assert res["platforms"] == ["youtube", "tiktok", "facebook"]


def test_local_token_persistence() -> None:
    with tempfile.TemporaryDirectory() as td:
        env_file = Path(td) / ".env"
        env_file.write_text(
            "TIKTOK_ACCESS_TOKEN=old_acc\nTIKTOK_REFRESH_TOKEN=old_ref\n",
            encoding="utf-8",
        )
        persist_rotated_tokens(
            {"TIKTOK_ACCESS_TOKEN": "new_acc_123", "TIKTOK_REFRESH_TOKEN": "new_ref_456"},
            env_path=env_file,
        )
        updated = env_file.read_text(encoding="utf-8")
        assert "TIKTOK_ACCESS_TOKEN=new_acc_123" in updated
        assert "TIKTOK_REFRESH_TOKEN=new_ref_456" in updated


if __name__ == "__main__":
    test_posting_md_parsing()
    test_sidecar_txt_parsing()
    test_default_platform_toggles()
    test_dry_run_orchestrator()
    test_local_token_persistence()
    print("ALL TESTS PASSED!")
