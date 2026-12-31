# oddlyHuman HQ — Zero-Touch Dual Daily Automation Setup (2 Minutes)

## 1. GitHub Public Repo Setup
1. Create a **public** GitHub repository (e.g., `oddlyhuman-hq-automation`).
2. Upload/push all files from this folder (including `.github/workflows/`).
3. Go to **Settings -> Secrets and variables -> Actions -> New repository secret**:
   - `MAKE_WEBHOOK_URL`: Paste your Make.com Custom Webhook URL (required).
   - `GEMINI_API_KEY`: Paste your Google AI Studio API key (optional; without it, scripts fall back to `topics_bank.json`).
4. Go to **Settings -> Actions -> General -> Workflow permissions**: confirm **Read and write permissions** is enabled.

## 2. Make.com 5-Module Scenario
Set schedule to **Immediately as data arrives**:
1. **Webhooks -> Custom webhook** (copy URL into `MAKE_WEBHOOK_URL` secret).
2. **HTTP -> Get a file**: URL = `{{1.video_url}}`.
3. **YouTube -> Upload a Video**:
   - File: from Module 2 (`Data`, `File name: video.mp4`)
   - Title: `{{1.title}}`
   - Description: `{{1.description}}`
   - Tags: `{{1.tags}}`
   - Category ID: `27` (Education)
   - Privacy Status: `public`
   - Made for Kids: `No`
   - Contains Synthetic / Altered Media: `Yes`
4. **HTTP -> Get a file**: URL = `{{1.thumbnail_url}}`.
5. **YouTube -> Set a Video Thumbnail**:
   - Video ID: from Module 3 (`Video ID`)
   - File: from Module 4 (`Data`, `File name: thumb.png`)

## 3. Webhook JSON Payload Schema
```json
{
  "channel": "@oddlyHuman HQ",
  "kind": "short | long",
  "title": "...",
  "description": "... (includes Sources + Mandatory Fair Use Disclaimer)",
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],
  "category_id": "27",
  "privacy": "public",
  "made_for_kids": false,
  "contains_synthetic_media": true,
  "video_url": "https://github.com/USER/REPO/releases/download/TAG/long.mp4",
  "thumbnail_url": "https://github.com/USER/REPO/releases/download/TAG/long_thumb.png"
}
```

## 4. Known Real-World Limits to Watch
- **GitHub 60-day cron pause:** Scheduled workflows pause automatically if a repository has zero commits for 60 days.
- **edge-tts rate limiting:** Microsoft sometimes throttles cloud runner IPs. Add Google Cloud TTS / Gemini TTS fallback if retries fail.
- **Make.com Free Tier limits:** Free plan caps operations/month (1,000 ops) and HTTP upload sizes/timeouts for large 10-min MP4 files. Keep CRF 23 / 128k AAC (~15-35 MB).
- **Content originality:** Add fresh, fact-checked topics to `topics_bank.json` regularly so the rotation never repeats.
