"""Automatic token persistence for rotated OAuth secrets (Local .env + GitHub Actions Secrets)."""

from __future__ import annotations

import base64
import os
import re
from pathlib import Path

import requests

from utils.logger import get_logger

logger = get_logger("token_store")


def _update_local_env(updates: dict[str, str], env_path: Path = Path(".env")) -> bool:
    """Updates key=value lines in local .env file if present (for laptop runs)."""
    if not env_path.exists():
        return False

    content = env_path.read_text(encoding="utf-8")
    for key, val in updates.items():
        if not val:
            continue
        pattern = re.compile(rf"(?m)^{re.escape(key)}=.*$")
        if pattern.search(content):
            content = pattern.sub(f"{key}={val}", content)
        else:
            if content and not content.endswith("\n"):
                content += "\n"
            content += f"{key}={val}\n"

    env_path.write_text(content, encoding="utf-8")
    logger.info("Updated rotated token(s) in local %s: %s", env_path.name, ", ".join(updates.keys()))
    return True


def _encrypt_github_secret(public_key_b64: str, secret_value: str) -> str:
    """Encrypts a secret value using GitHub's libsodium public key (SealedBox)."""
    from nacl import encoding, public

    public_key = public.PublicKey(public_key_b64.encode("utf-8"), encoding.Base64Encoder())
    sealed_box = public.SealedBox(public_key)
    encrypted = sealed_box.encrypt(secret_value.encode("utf-8"))
    return base64.b64encode(encrypted).decode("utf-8")


def _update_github_secrets(updates: dict[str, str]) -> bool:
    """Updates rotated tokens directly in GitHub Repository Secrets when running in GitHub Actions."""
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    pat = os.getenv("GH_PAT_SECRETS", "").strip()
    if not repo or not pat:
        return False

    headers = {
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    pk_resp = requests.get(
        f"https://api.github.com/repos/{repo}/actions/secrets/public-key",
        headers=headers,
        timeout=20,
    )
    if not pk_resp.ok:
        logger.warning("Could not fetch GitHub Actions public key (%s): %s", pk_resp.status_code, pk_resp.text)
        return False

    pk_data = pk_resp.json()
    key_id = pk_data["key_id"]
    public_key = pk_data["key"]

    updated_keys: list[str] = []
    for name, value in updates.items():
        if not value:
            continue
        encrypted_value = _encrypt_github_secret(public_key, value)
        put_resp = requests.put(
            f"https://api.github.com/repos/{repo}/actions/secrets/{name}",
            headers=headers,
            json={"encrypted_value": encrypted_value, "key_id": key_id},
            timeout=20,
        )
        if put_resp.status_code in (201, 204):
            updated_keys.append(name)
        else:
            logger.warning("Failed to update GitHub Secret %s (%s): %s", name, put_resp.status_code, put_resp.text)

    if updated_keys:
        logger.info("Auto-saved rotated token(s) to GitHub Secrets: %s", ", ".join(updated_keys))
        return True
    return False


def persist_rotated_tokens(updates: dict[str, str], env_path: Path = Path(".env")) -> None:
    """Persists rotated tokens to GitHub Secrets (in cloud) and/or local .env (on laptop)."""
    clean = {k: v.strip() for k, v in updates.items() if v and v.strip()}
    if not clean:
        return

    gh_ok = False
    try:
        gh_ok = _update_github_secrets(clean)
    except Exception as exc:
        logger.warning("GitHub Secret auto-update skipped due to error: %s", exc)

    local_ok = False
    try:
        local_ok = _update_local_env(clean, env_path=env_path)
    except Exception as exc:
        logger.warning("Local .env auto-update skipped due to error: %s", exc)

    if not gh_ok and not local_ok:
        logger.warning(
            "Rotated tokens were NOT persisted (set GH_PAT_SECRETS in GitHub Secrets or run locally with .env)."
        )
