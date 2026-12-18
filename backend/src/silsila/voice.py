"""Voice notes to text: Amazon Transcribe first, then Whisper on Groq."""

from __future__ import annotations

import json
import logging
import os
import time
from uuid import uuid4

import httpx

log = logging.getLogger(__name__)
PATIENCE = 45  # seconds
# Left to guess, Whisper writes these in the wrong script, so it is told the language and shown a few words
# it will hear. Hindi and English it tells apart by itself, and people who picked one often mix both.
EXPECT = {
    "mr": "स्वेटर, जॅकेट, शाल, ब्लँकेट, साइज दहा, वय बारा वर्षे.",
    "pa": "ਸਵੈਟਰ, ਜੈਕਟ, ਸ਼ਾਲ, ਕੰਬਲ, ਸਾਈਜ਼ ਦਸ, ਉਮਰ ਬਾਰਾਂ ਸਾਲ।",
    "bn": "সোয়েটার, জ্যাকেট, শাল, কম্বল, সাইজ দশ, বয়স বারো বছর।",
    "gu": "સ્વેટર, જેકેટ, શાલ, ધાબળો, સાઇઝ દસ, ઉંમર બાર વર્ષ.",
}


def transcribe(sound: bytes, language: str | None = None) -> str | None:
    for way in (_amazon, _whisper):
        try:
            if text := way(sound, language):
                return text
        except Exception as problem:
            log.warning("%s failed: %s", way.__name__, type(problem).__name__)
    return None


def _amazon(sound: bytes, language: str | None) -> str | None:
    bucket = os.environ.get("VOICE_BUCKET")
    if not bucket:
        return None
    import boto3

    s3, speech = boto3.client("s3"), boto3.client("transcribe")
    name = f"voice-{uuid4().hex}"
    s3.put_object(Bucket=bucket, Key=f"{name}.ogg", Body=sound)
    try:
        speech.start_transcription_job(
            TranscriptionJobName=name, Media={"MediaFileUri": f"s3://{bucket}/{name}.ogg"}, MediaFormat="ogg",
            IdentifyLanguage=True, LanguageOptions=["hi-IN", "en-IN", *([f"{language}-IN"] if language in EXPECT else [])],
            OutputBucketName=bucket, OutputKey=f"{name}.json",
        )  # fmt: skip
        until = time.monotonic() + PATIENCE
        while time.monotonic() < until:
            time.sleep(1.5)
            state = speech.get_transcription_job(TranscriptionJobName=name)["TranscriptionJob"]["TranscriptionJobStatus"]
            if state == "FAILED":
                return None
            if state == "COMPLETED":
                result = json.loads(s3.get_object(Bucket=bucket, Key=f"{name}.json")["Body"].read())
                return result["results"]["transcripts"][0]["transcript"]
        return None
    finally:
        # A voice is personal. Nothing is kept once it has been read.
        s3.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": f"{name}.ogg"}, {"Key": f"{name}.json"}]})


def _whisper(sound: bytes, language: str | None) -> str | None:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return None
    told = {"language": language, "prompt": EXPECT[language]} if language in EXPECT else {}
    answer = httpx.post(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        headers={"authorization": f"Bearer {key}"},
        files={"file": ("voice.ogg", sound, "audio/ogg")},
        data={"model": "whisper-large-v3", "response_format": "json", **told},
        timeout=30,
    )
    answer.raise_for_status()
    return answer.json()["text"].strip()
