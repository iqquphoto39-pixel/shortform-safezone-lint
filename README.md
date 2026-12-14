# shortform-safezone-lint

Pre-upload CLI linter for vertical short-form videos targeting **TikTok**, **Instagram Reels**, and **YouTube Shorts**.

It checks exported video files locally using `ffprobe` and `ffmpeg` with zero runtime Python dependencies:

- **Resolution check**: Compares video dimensions against the platform target (default `1080x1920`).
- **Audio presence and silence check**: Verifies an audio stream exists and flags mostly silent tracks via `ffmpeg` `silencedetect`.
- **Platform upload limits**: Validates file size, duration, and container format (`mp4`/`mov`) against per-platform limits in `rules.json`.
- **Safe-zone coordinate lint**: Checks optional on-screen overlay bounding boxes (JSON) against platform UI margin estimates.

## Requirements

- Python >= 3.11
- External `ffmpeg` and `ffprobe` binaries installed on `PATH` (not bundled with this package).

## Installation

```bash
pip install .
```

For local development with tests:

```bash
pip install -e ".[test]"
```

After installation, run either `shortform-safezone-lint` or `python -m shortform_safezone_lint`.

## Usage

```bash
shortform-safezone-lint path/to/video.mp4 --platform tiktok
shortform-safezone-lint path/to/video.mp4 --platform ig --overlays overlays.json
shortform-safezone-lint path/to/video.mp4 --platform shorts --json
shortform-safezone-lint path/to/video.mp4 --platform shorts --rules custom_rules.json
```

### Example `overlays.json`

Each overlay specifies pixel coordinates (`x`, `y`, `width`, `height`) from the top-left corner of the video frame:

```json
[
  {"id": "title", "x": 100, "y": 200, "width": 800, "height": 100},
  {"id": "caption", "x": 80, "y": 1350, "width": 820, "height": 120}
]
```

### Machine-Readable Output (`--json`)

```bash
shortform-safezone-lint path/to/video.mp4 --platform shorts --json
```

Outputs a JSON object with `passed`, `platform`, `video`, `checks`, `issues`, and `unsafe_areas`.

### Custom Rules (`--rules`)

Pass a custom JSON file with `--rules <path>` to adjust limits, tighten duration caps (for example, 180s for Instagram Reels discovery), or define additional platform profiles.

## Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | All enabled checks passed. |
| `1` | One or more lint checks failed (resolution, audio, upload limits, safe zone, or missing video stream). |
| `2` | Input or execution error (invalid CLI arguments, missing/unreadable file, invalid JSON, unknown platform, or `ffprobe` error). |

## Built-in Rules and Sources

Platform specifications can change over time. Values below reflect the sources checked on **2026-12-14**. Entries marked **community estimate** are practical approximations rather than official platform specifications.

### Upload Limits and Video Format

| Platform | Rule | Default Value | Source / Status | Checked On | Notes |
| --- | --- | --- | --- | --- | --- |
| `tiktok` | `aspect_ratio` | `9:16` | [TikTok Ads Help](https://ads.tiktok.com/help/article/tiktok-auction-in-feed-ads) | 2026-12-14 | Recommended for full-screen vertical feed. |
| `tiktok` | `resolution` | `1080x1920` | Community estimate (not an official fixed requirement) | - | Standard 1080p vertical export target; TikTok Ads docs specify `>=540x960` minimum for 9:16. |
| `tiktok` | `max_duration_sec` | `600` (10 min) | [TikTok Ads Help](https://ads.tiktok.com/help/article/tiktok-auction-in-feed-ads) | 2026-12-14 | In-feed ad specification (`up to 10 minutes`); organic post duration limits vary by account and upload path. |
| `tiktok` | `max_file_size_bytes` | `524288000` (500 MB) | [TikTok Ads Help](https://ads.tiktok.com/help/article/tiktok-auction-in-feed-ads) | 2026-12-14 | Auction In-Feed Ads spec; organic web/mobile upload limits vary by upload path. |
| `tiktok` | `allowed_containers` | `mp4`, `mov` | [TikTok Ads Help](https://ads.tiktok.com/help/article/tiktok-auction-in-feed-ads) | 2026-12-14 | Narrowed to `mp4`/`mov` as the common subset across all three platforms; TikTok Ads also accepts `mpeg`, `3gp`, and `avi`. |
| `ig` | `aspect_ratio` | `9:16` | [Meta Instagram Graph API](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) | 2026-12-14 | Recommended for Reels to avoid cropping or letterboxing. |
| `ig` | `resolution` | `1080x1920` | Community estimate (not an official fixed requirement) | - | Standard 1080p vertical export target; Graph API docs specify max 1920px width. |
| `ig` | `max_duration_sec` | `900` (15 min) | [Meta Instagram Graph API](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) | 2026-12-14 | Graph API Reels limit; in-app Reels allow up to 20 min, while Reels over 3 min may not be recommended to non-followers. |
| `ig` | `max_file_size_bytes` | `314572800` (300 MB) | [Meta Instagram Graph API](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) | 2026-12-14 | Graph API Reels container limit; direct app uploads may permit larger files. |
| `ig` | `allowed_containers` | `mp4`, `mov` | [Meta Instagram Graph API](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) | 2026-12-14 | MOV or MP4 required for Reels containers. |
| `shorts` | `aspect_ratio` | `9:16` | [YouTube Help (Shorts)](https://support.google.com/youtube/answer/15424877) | 2026-12-14 | Shorts accept vertical (`9:16`) or square (`1:1`) videos. |
| `shorts` | `resolution` | `1080x1920` | Community estimate (not an official fixed requirement) | - | Standard 1080p vertical export target. |
| `shorts` | `max_duration_sec` | `180` (3 min) | [YouTube Help (Shorts)](https://support.google.com/youtube/answer/15424877) | 2026-12-14 | Vertical/square videos up to 3 minutes qualify as Shorts. |
| `shorts` | `max_file_size_bytes` | `274877906944` (256 GB) | [YouTube Help (Upload Limits)](https://support.google.com/youtube/answer/71673) | 2026-12-14 | 256 GB or 12 hours, whichever is less; unverified accounts are limited to 15 minutes by default. |
| `shorts` | `allowed_containers` | `mp4`, `mov` | [YouTube Help (Encoding)](https://support.google.com/youtube/answer/1722171), [YouTube Help (Supported Formats)](https://support.google.com/youtube/troubleshooter/2888402) | 2026-12-14 | MP4 is listed in recommended upload encoding (`answer/1722171`); `.MOV` and `.MP4` are listed in supported file formats (`troubleshooter/2888402`). |

Notes on built-in upload limits:

- **TikTok duration and file size**: The default `600` s (`10` min) and `500` MB values follow the TikTok Auction In-Feed Ads specification. Organic post limits vary by account and upload path.
- **TikTok containers**: TikTok Ads also accepts `mpeg`, `3gp`, and `avi`, but this tool narrows the default to `mp4` and `mov` as the common subset across all three platforms (override via `--rules` if needed).
- **YouTube upload size**: YouTube's maximum upload limit is 256 GB or 12 hours, whichever is less, and unverified accounts are limited to 15 minutes by default.

### Safe-Zone Margins (Approximate Community Estimates)

The percentages below are **community estimates, not official fixed platform values**. On-screen UI overlays vary across devices, screen aspect ratios, app versions, and ad/organic layouts. Adjust them via `--rules` to fit your workflow.

| Platform | Top | Bottom | Left | Right | Status |
| --- | --- | --- | --- | --- | --- |
| `tiktok` | `8%` | `15%` | `2%` | `12%` | Community estimate |
| `ig` | `10%` | `20%` | `2%` | `10%` | Community estimate |
| `shorts` | `5%` | `25%` | `0%` | `15%` | Community estimate |

### Audio Silence Defaults (Community Estimates)

| Setting | Default | Status |
| --- | --- | --- |
| `silence_threshold_db` | `-40.0` | Community estimate |
| `min_silence_sec` | `1.0` | Community estimate |
| `max_silent_ratio` | `0.5` | Community estimate |

## Running Tests

```bash
pip install -e ".[test]"
python -B -m pytest -q
```

Integration tests synthesize short MP4 test clips in a temporary directory using `ffmpeg`. If `ffmpeg` or `ffprobe` is not installed on `PATH`, those integration tests are skipped automatically while unit tests still run.

## License

MIT. See LICENSE.
