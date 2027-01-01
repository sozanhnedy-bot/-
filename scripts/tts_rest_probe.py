"""Ask the speech model directly, from the runner, with the project's keys.

The app got 403 twice; this prints the status and the body for each key and model so the reason is
read rather than guessed. The key itself is never printed.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent?key={}"
BODY = {
    "contents": [{"parts": [{"text": "اقرأ النص ده زي ما هو: أهلاً، أنا صوتك في التطبيق."}]}],
    "generationConfig": {
        "responseModalities": ["AUDIO"],
        "speechConfig": {
            "languageCode": "ar-EG",
            "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}},
        },
    },
}
MODELS = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]


def probe(label: str, key: str, model: str) -> None:
    if not key.strip():
        print(f"{label} / {model}: no key")
        return
    data = json.dumps(BODY).encode()
    request = urllib.request.Request(URL.format(model, key.strip()), data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = response.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(payload)
                parts = (parsed.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                audio = ""
                for part in parts:
                    inline = part.get("inlineData") or {}
                    if inline.get("data"):
                        audio = inline.get("data")
                        break
                print(f"{label} / {model}: {response.status} audio_bytes_base64={len(audio)}")
            except Exception as error:  # noqa: BLE001
                print(f"{label} / {model}: {response.status} unparsed ({error})")
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace").replace("\n", " ").replace("\r", " ")
        print(f"{label} / {model}: HTTP {error.code} {body[:400]}")
    except Exception as error:  # noqa: BLE001
        print(f"{label} / {model}: {type(error).__name__} {error}")


def main() -> None:
    keys = {
        "AI_API_KEY": os.environ.get("AI_API_KEY", ""),
        "FIREBASE_API_KEY": os.environ.get("FIREBASE_API_KEY", ""),
    }
    for label, key in keys.items():
        for model in MODELS:
            probe(label, key, model)


if __name__ == "__main__":
    main()
