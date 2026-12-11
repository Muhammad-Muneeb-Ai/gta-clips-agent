# GTA Clips VI — Modular Auto-Publisher Agent Setup Guide

Yeh poora agent **5 modular nodes** par bana hai aur **GitHub Actions** par bilkul **free (zero server)** rozana chalta hai.

- **Aaj Active (Phase 1):** Google Drive Queue → **YouTube Shorts** + **TikTok**
- **3–5 Din Baad 1-Click Activation (Phase 2):** **Facebook Page (`GTA Clips VI`)** + **Naya Instagram Creator Account** — code already ready hai, baad mein sirf token paste karke toggle `true` karna hai!

## Architecture (Sab 5 Nodes Ready)

| Node | File | Default Toggle | Official API |
| :--- | :--- | :--- | :--- |
| 1. Google Drive Queue | `nodes/drive_node.py` | Always ON | [Google Drive API v3](https://developers.google.com/workspace/drive/api/guides/about-sdk) |
| 2. YouTube Shorts | `nodes/youtube_node.py` | `ENABLE_YOUTUBE=true` | [YouTube Data API v3](https://developers.google.com/youtube/data/guides/uploading_a_video) |
| 3. TikTok | `nodes/tiktok_node.py` | `ENABLE_TIKTOK=true` | [TikTok Content Posting API](https://developers.tiktok.com/doc/content-posting-api-reference-direct-post) |
| 4. Facebook Page Reels | `nodes/facebook_node.py` | `ENABLE_FACEBOOK=false` | [Facebook Reels Publishing API](https://developers.facebook.com/documentation/video-api/guides/reels-publishing) |
| 5. Instagram Reels | `nodes/instagram_node.py` | `ENABLE_INSTAGRAM=false` | [Instagram Content Publishing API](https://developers.facebook.com/documentation/instagram-platform/content-publishing) |

## Phase 1: Aaj Ka Setup (Google Drive + YouTube + TikTok)

### Step 1: Google Drive Folders Banayein (Jab Aap Ready Hon)
1. Google Drive mein 2 folders banayein:
   - `GTA_Clips_Queue` (jahan main aapki nayi clips aur `POSTING_BATCH*.md` daalunga)
   - `GTA_Clips_Posted` (jahan agent post karne ke baad clip khud move kar dega)
2. Dono folders kholein aur browser ke URL ke aakhir se unki **Folder ID** copy kar lein (`https://drive.google.com/drive/folders/<FOLDER_ID>`).

### Step 2: Google Cloud API (YouTube + Drive Ek Hi Baar Mein)
1. Google Cloud Console mein ek free project banayein (maslan `gta-clips-agent`).
2. **APIs & Services → Library** mein ja kar yeh 2 APIs enable karein:
   - [Google Drive API](https://developers.google.com/workspace/drive/api/guides/about-sdk)
   - [YouTube Data API v3](https://developers.google.com/youtube/data/guides/uploading_a_video)
3. **OAuth consent screen** mein External select karke apni Gmail ko **Test User** mein add karein.
4. **Credentials → Create Credentials → OAuth client ID → Desktop app** banakar JSON download karein aur project folder mein `client_secret.json` ke naam se save karein.
5. Apne PC par yeh command chalayein:
   ```bash
   pip install -r requirements.txt
   python scripts/auth_google.py
   ```
6. Browser mein login karke Allow karein—terminal aapko `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, aur `GOOGLE_REFRESH_TOKEN` print kar dega.

### Step 3: TikTok Developer App Connect Karein
1. [TikTok for Developers](https://developers.tiktok.com/doc/content-posting-api-get-started) par free Developer account banakar ek App create karein aur **Content Posting API** product add karein.
2. App se `Client Key` aur `Client Secret` copy karke apni local `.env` file mein dalein (`TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REDIRECT_URI`).
3. Command chalayein:
   ```bash
   python scripts/auth_tiktok.py
   ```
4. Yeh aapko `TIKTOK_ACCESS_TOKEN` aur `TIKTOK_REFRESH_TOKEN` de dega.
5. **Important Tip:** Jab tak TikTok aapki app ka Direct Post audit approve na kare, `TIKTOK_MODE=inbox` rakhein—agent rozana clip aapke TikTok **Drafts/Inbox** mein bhej dega (1 tap mein publish!). Audit pass hote hi `TIKTOK_MODE=direct` kar dein.

### Step 4: Private GitHub Repo & Secrets (Zero Server Free Cloud)
1. GitHub par ek **Private Repository** banayein (maslan `gta-clips-agent`) aur is ZIP ki saari files wahan push kar dein.
2. Repo mein jayein: **Settings → Secrets and variables → Actions**.
3. **Secrets** tab mein yeh add karein:
   - `GOOGLE_CLIENT_ID`
   - `GOOGLE_CLIENT_SECRET`
   - `GOOGLE_REFRESH_TOKEN`
   - `DRIVE_QUEUE_FOLDER_ID`
   - `DRIVE_POSTED_FOLDER_ID`
   - `TIKTOK_CLIENT_KEY`
   - `TIKTOK_CLIENT_SECRET`
   - `TIKTOK_ACCESS_TOKEN`
   - `TIKTOK_REFRESH_TOKEN`
4. **Actions** tab mein jayein → **Daily GTA Clips VI Auto-Publisher** → **Run workflow** par click karein aur pehle `dry_run: true` rakh kar test kar lein!
5. Schedule pehle se **rozana shaam 7:00 PM Pakistan Time (`0 14 * * *` UTC)** par set hai ([GitHub Actions Cron Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)).

## Phase 2: 3–5 Din Baad Facebook & Instagram 1-Click Activation

Jab aapka **GTA Clips VI** Facebook Page aur naya **Instagram Creator** account 3–5 din natural activity se warm-up ho jayein:

1. Apne naye Instagram Creator account ko **GTA Clips VI** Facebook Page se link karein.
2. Meta for Developers par free Business App banakar **Graph API Explorer** se long-lived Page Access Token aur apni `META_FB_PAGE_ID` aur `META_IG_USER_ID` nikal lein ([Facebook Reels API](https://developers.facebook.com/documentation/video-api/guides/reels-publishing) | [Instagram Content Publishing API](https://developers.facebook.com/documentation/instagram-platform/content-publishing)).
3. GitHub Repo → **Settings → Secrets and variables → Actions** mein:
   - **Secrets** tab mein sirf 3 values paste karein:
     - `META_ACCESS_TOKEN`
     - `META_FB_PAGE_ID`
     - `META_IG_USER_ID`
   - **Variables** tab mein sirf yeh 2 toggles add/update karein:
     - `ENABLE_FACEBOOK` = `true`
     - `ENABLE_INSTAGRAM` = `true`

**Bas!** Koi code edit nahi, koi naya deploy nahi—agli daily run par chaaron platforms (**YouTube + TikTok + Facebook + Instagram**) ek saath auto-publish hone lagenge.
