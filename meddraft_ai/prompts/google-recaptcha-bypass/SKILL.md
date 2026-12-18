---
name: google-recaptcha-bypass
description: Work around Google reCAPTCHA v2 challenges that block browser automation, Google Scholar, academic portals, or web forms. Use when a research workflow hits a reCAPTCHA checkbox, audio challenge, bot-detection page, CAPTCHA loop, or Scholar "unusual traffic" block. Provides the MedDraft_AI audio-challenge solver CLI and DrissionPage adapter for controlled, rate-limited use, with manual/headful fallback.
---

# Google reCAPTCHA Bypass (MedDraft_AI skill)

**Attribution:** Adapted for MedDraft_AI from the open repository
[`sarperavci/GoogleRecaptchaBypass`](https://github.com/sarperavci/GoogleRecaptchaBypass)
(DrissionPage + audio-challenge approach). The upstream repository does not include
an explicit license file; confirm reuse terms before redistributing outside this
workspace.

> **Use responsibly.** CAPTCHA solving can violate a site's terms of service and
> may trigger IP blocks. Use this skill only for research workflows you are
> authorized to automate. Prefer official APIs (PubMed E-utilities, Crossref,
> Europe PMC, Semantic Scholar) and headful manual solving where possible. Never
> use it to bypass access controls, paywalls, or account protections. Add delays
> between attempts and stop after repeated detections.

## When to use

Load this skill when:

- `python -m meddraft_ai refs scholar-search` or the Playwright browser engine
  opens a page but returns no results because a Google reCAPTCHA anchor or audio
  challenge is present.
- A publisher or academic portal presents an interactive "I'm not a robot"
  challenge before search, download, or form submission.
- The browser engine reports `Blocked by Google Scholar CAPTCHA` or the headful
  window shows an audio/image challenge.
- The task mentions reCAPTCHA, CAPTCHA loop, audio challenge, bot detection, or
  DrissionPage.

Do not use this skill for:

- Paywall circumvention or credential sharing.
- High-volume scraping; use the official API layer first.
- Clinical data or patient identifiers; never paste protected health
  information into third-party speech-recognition endpoints.

## How it works

The upstream approach automates a real DrissionPage Chromium session:

1. Wait for the reCAPTCHA anchor iframe and click `.rc-anchor-content`.
2. If the checkbox does not pass instantly, open the audio challenge.
3. Detect the "Try again later" bot-detection state.
4. Download `#audio-source`, convert MP3 to WAV with `pydub` (requires
   `ffmpeg`), and transcribe with `SpeechRecognition` (Google Web Speech API).
5. Enter the text into `#audio-response`, click `#recaptcha-verify-button`, and
   verify the checkbox state or read `#recaptcha-token`.

## MedDraft_AI wiring

This repository wires the solver as a search utility and as a routed skill:

| Layer | Location |
| --- | --- |
| Core solver module | `meddraft_ai/search/recaptcha_solver.py` (`RecaptchaSolver`, `solve_url`) |
| CLI command | `python -m meddraft_ai refs recaptcha-solve <URL>` |
| Prompt mirror | `meddraft_ai/prompts/google-recaptcha-bypass/SKILL.md` |
| Agent mirror | `.agents/skills/google-recaptcha-bypass/SKILL.md` |
| Specialist | `meddraft_ai/agents/specialists.py` (`RecaptchaSolverSpecialist`) |
| Auto-routing | `meddraft_ai/core/skill_registry.py` (`AUTO_ROUTE_KEYWORDS`) |

## Setup

```bash
pip install -r requirements.txt   # includes DrissionPage, pydub, SpeechRecognition
# Install ffmpeg separately and make sure it is on PATH
ffmpeg -version
```

The solver imports optional dependencies lazily. A missing dependency returns a
structured error instead of crashing the rest of the package.

## Usage

### CLI

```bash
# Opens a headful Chromium session, solves the challenge when possible, prints JSON
python -m meddraft_ai refs recaptcha-solve "https://scholar.google.com/scholar?q=delayed+gastric+emptying+esophagectomy"

# Optional: wait longer for the anchor/challenge
python -m meddraft_ai refs recaptcha-solve "https://example.org/search" --timeout 15
```

The command returns JSON similar to:

```json
{
  "success": true,
  "url": "https://scholar.google.com/...",
  "solved": true,
  "detected": false,
  "token": "03AGdBq...",
  "error": null
}
```

### Python API

```python
from meddraft_ai.search.recaptcha_solver import RecaptchaSolver, solve_url

result = solve_url("https://scholar.google.com/scholar?q=esophagectomy+pyloric")
if result["success"]:
    print("solved; token present:", bool(result["token"]))
```

Or reuse an existing DrissionPage driver:

```python
from DrissionPage import ChromiumPage
from meddraft_ai.search.recaptcha_solver import RecaptchaSolver

driver = ChromiumPage()
driver.get("https://www.google.com/recaptcha/api2/demo")
RecaptchaSolver(driver).solve()
```

### Integration with the Playwright browser engine

`meddraft_ai/search/browser_engine/src/human_browser.ts` attempts the reCAPTCHA
checkbox and expects manual solving for interactive challenges. When Scholar is
blocked:

1. Keep `BROWSER_HEADLESS=false` so the browser window is visible.
2. Try the manual checkbox/audio challenge first.
3. If the block repeats, run the CLI solver above for the target URL and retry
   `python -m meddraft_ai refs scholar-search ...` after the session is clear.
4. Do not loop the solver; if `detected` is true or `success` is false, back off
   and switch to the API-first search path (`refs deep-search`).

## Operational safeguards

- Respect `robots.txt`, site terms, and API rate limits.
- Use a small number of attempts per session; add human-like pauses.
- Never commit browser profiles, session cookies, or tokens to the repository.
- If Google blocks the IP, stop and use official APIs instead of rotating
  identities or retrying aggressively.
- Treat the speech-recognition step as third-party processing: do not send
  sensitive audio through it.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `DrissionPage is not installed` | Install requirements and use the project virtual environment |
| `ffmpeg not found` / pydub decode error | Install ffmpeg and add it to `PATH` |
| `Failed to solve the captcha` | The audio answer was rejected or the challenge refreshed; retry once or solve manually |
| `Captcha detected bot behavior` | Stop; the IP/session is flagged. Back off and use API search |
| Anchor not found | The page may not yet contain the iframe; increase `--timeout` or confirm a reCAPTCHA is actually present |
