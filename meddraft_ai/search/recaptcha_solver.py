"""Audio-challenge solver for Google reCAPTCHA v2.

Adapted for MedDraft_AI from sarperavci/GoogleRecaptchaBypass
(https://github.com/sarperavci/GoogleRecaptchaBypass). Use only for
research workflows you are authorized to automate and respect site terms.
Optional dependencies (DrissionPage, pydub, speech_recognition) are imported
lazily so importing this module never breaks the rest of the package.
"""

from __future__ import annotations

import random
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Optional

DEFAULT_TIMEOUT = 7
DETECTION_TIMEOUT = 0.05


class RecaptchaSolver:
    """Solve a Google reCAPTCHA v2 audio challenge in a DrissionPage session."""

    def __init__(self, driver: Any, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.driver = driver
        self.timeout = timeout

    def solve(self) -> None:
        """Click the checkbox and complete the audio challenge if required.

        Raises:
            RuntimeError: if the challenge is absent, bot behavior is detected,
                or the audio answer is rejected.
        """
        self.driver.wait.ele_displayed("@title=reCAPTCHA", timeout=self.timeout)
        time.sleep(0.1)
        iframe_inner = self.driver("@title=reCAPTCHA")

        iframe_inner.wait.ele_displayed(".rc-anchor-content", timeout=self.timeout)
        iframe_inner(".rc-anchor-content", timeout=1).click()
        time.sleep(0.3)
        if self.is_solved():
            return

        iframe = self.driver("xpath://iframe[contains(@title, 'recaptcha')]")
        iframe.wait.ele_displayed("#recaptcha-audio-button", timeout=self.timeout)
        iframe("#recaptcha-audio-button", timeout=1).click()
        time.sleep(0.3)

        if self.is_detected():
            raise RuntimeError("Captcha detected bot behavior")

        iframe.wait.ele_displayed("#audio-source", timeout=self.timeout)
        audio_url = iframe("#audio-source").attrs.get("src")
        if not audio_url:
            raise RuntimeError("Audio challenge source URL missing")

        answer = self._transcribe_audio(audio_url)
        iframe("#audio-response").input(answer.lower())
        iframe("#recaptcha-verify-button").click()
        time.sleep(0.4)

        if not self.is_solved():
            raise RuntimeError("Failed to solve the captcha")

    # Backwards-compatible name used in the upstream README/examples.
    def solveCaptcha(self) -> None:  # noqa: N802 - upstream API name
        self.solve()

    def _transcribe_audio(self, audio_url: str) -> str:
        """Download the challenge MP3, convert to WAV, and transcribe it."""
        try:
            import pydub
            import speech_recognition
        except ImportError as exc:  # pragma: no cover - optional dependency guard
            raise RuntimeError(
                "Audio solver requires pydub and SpeechRecognition; "
                "install requirements.txt and ffmpeg."
            ) from exc

        with tempfile.TemporaryDirectory(prefix="meddraft_recaptcha_") as tmpdir:
            mp3_path = Path(tmpdir) / f"{random.randrange(1, 1_000_000)}.mp3"
            wav_path = Path(tmpdir) / f"{random.randrange(1, 1_000_000)}.wav"
            try:
                urllib.request.urlretrieve(audio_url, str(mp3_path))
                sound = pydub.AudioSegment.from_mp3(str(mp3_path))
                sound.export(str(wav_path), format="wav")
                recognizer = speech_recognition.Recognizer()
                with speech_recognition.AudioFile(str(wav_path)) as source:
                    audio = recognizer.record(source)
                return recognizer.recognize_google(audio)
            except Exception as exc:
                raise RuntimeError(f"Audio challenge failed: {exc}") from exc

    def is_solved(self) -> bool:
        """Return True when the reCAPTCHA checkbox is marked solved."""
        try:
            element = self.driver.ele(".recaptcha-checkbox-checkmark", timeout=1)
            attrs = getattr(element, "attrs", {}) or {}
            return bool(attrs.get("style")) or attrs.get("aria-checked") == "true"
        except Exception:
            return False

    def is_detected(self) -> bool:
        """Return True when the page shows the bot-detection warning."""
        try:
            element = self.driver.ele("Try again later", timeout=DETECTION_TIMEOUT)
            return bool(element.states().is_displayed)
        except Exception:
            return False

    def get_token(self) -> Optional[str]:
        """Return the reCAPTCHA response token when present."""
        try:
            return self.driver.ele("#recaptcha-token").attrs.get("value")
        except Exception:
            return None



def solve_url(url: str, timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Open *url* in a DrissionPage Chromium session and solve the challenge.

    Returns a JSON-serializable dictionary. Missing optional dependencies or
    solver failures are reported in ``error`` rather than raised.
    """
    result: dict[str, Any] = {
        "success": False,
        "url": url,
        "solved": False,
        "detected": False,
        "token": None,
        "error": None,
    }
    if not url:
        result["error"] = "A URL is required."
        return result
    try:
        from DrissionPage import ChromiumPage
    except ImportError:
        result["error"] = (
            "DrissionPage is not installed. Run pip install -r requirements.txt "
            "and install ffmpeg."
        )
        return result

    driver = None
    try:
        driver = ChromiumPage()
        driver.get(url)
        time.sleep(1.0)
        solver = RecaptchaSolver(driver, timeout=timeout)
        solver.solve()
        result["solved"] = solver.is_solved()
        result["detected"] = solver.is_detected()
        result["token"] = solver.get_token()
        result["success"] = bool(result["solved"])
        if not result["success"]:
            result["error"] = "Challenge did not reach a solved state."
    except Exception as exc:
        result["error"] = str(exc)
        try:
            if driver is not None:
                result["detected"] = RecaptchaSolver(driver, timeout=timeout).is_detected()
        except Exception:
            pass
    finally:
        if driver is not None:
            try:
                driver.close()
            except Exception:
                pass
    return result
