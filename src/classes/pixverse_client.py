"""
 @file
 @brief PixVerse API client (prototype) for the OpenShot Generate dialog.

 Two implementations share one interface:
   - MockPixVerseClient: no network, no credits. Simulates submit/poll and
     writes a locally generated sample MP4 so the dialog -> import flow can
     be exercised end to end.
   - PixVerseClient: real calls against https://app-api.pixverse.ai
     (POST /openapi/v2/video/text/generate, /video/img/generate,
      GET  /openapi/v2/video/result/{video_id}).
     Requires an API key from https://platform.pixverse.ai
     NOTE: API credits are separate from PixVerse Web / CPP credits.

 @section LICENSE
 Copyright (c) 2008-2026 OpenShot Studios, LLC
 This file is part of OpenShot Video Editor (http://www.openshot.org),
 licensed under the GNU General Public License v3 or later.
"""

import base64
import json
import os
import shutil
import time
import urllib.request
import uuid
from dataclasses import dataclass, field

API_BASE = "https://app-api.pixverse.ai"


@dataclass
class GenerationRequest:
    prompt: str
    model: str = "v6"
    duration: int = 5            # seconds
    aspect_ratio: str = "16:9"
    quality: str = "720p"
    reference_image: str = ""    # local path, optional (image-to-video)
    generate_audio: bool = False


@dataclass
class GenerationResult:
    video_id: str
    status: str = "pending"      # pending | running | succeeded | failed
    progress: int = 0            # 0-100, best effort
    url: str = ""
    error: str = ""
    extra: dict = field(default_factory=dict)


# Rough per-second credit estimates for the pre-flight confirmation only.
# Real billing is decided by PixVerse; the dialog labels these as estimates.
_RATE_PER_SECOND = {
    ("v6", "360p"): 6, ("v6", "540p"): 8, ("v6", "720p"): 12, ("v6", "1080p"): 24,
    ("c1", "360p"): 6, ("c1", "540p"): 8, ("c1", "720p"): 12, ("c1", "1080p"): 24,
    ("v7", "480p"): 8, ("v7", "720p"): 12, ("v7", "1080p"): 24, ("v7", "2k"): 36,
}


def estimate_credits(req):
    rate = _RATE_PER_SECOND.get((req.model, req.quality), 12)
    return rate * max(1, int(req.duration))


class MockPixVerseClient:
    """Offline stand-in: simulates queueing/rendering, writes a sample MP4."""

    def __init__(self, output_dir, total_seconds=6.0):
        self.output_dir = output_dir
        self.total_seconds = total_seconds
        self._jobs = {}

    def submit(self, req):
        video_id = "mock-" + uuid.uuid4().hex[:12]
        self._jobs[video_id] = {"req": req, "started": time.monotonic()}
        return GenerationResult(video_id=video_id, status="pending")

    def poll(self, video_id):
        job = self._jobs[video_id]
        elapsed = time.monotonic() - job["started"]
        progress = min(100, int(elapsed / self.total_seconds * 100))
        if progress < 100:
            return GenerationResult(video_id=video_id, status="running",
                                    progress=progress)
        path = self._write_sample(job["req"], video_id)
        return GenerationResult(video_id=video_id, status="succeeded",
                                progress=100, url=path)

    def download(self, result, dest_path):
        shutil.copyfile(result.url, dest_path)
        return dest_path

    def _write_sample(self, req, video_id):
        # Self-contained sample: no ffmpeg dependency (the host app may
        # run with a modified library path, and Windows users may not
        # have ffmpeg on PATH). Aspect/duration are not honored in mock
        # mode; the point is exercising dialog -> download -> import.
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, video_id + ".mp4")
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(_MOCK_SAMPLE_MP4_B64))
        return path


# 640x360, 2s, H.264/yuv420p solid-color sample for mock mode.
_MOCK_SAMPLE_MP4_B64 = (
    "AAAAIGZ0eXBpc29tAAACAGlzb21pc28yYXZjMW1wNDEAAAV0bW9vdgAAAGxtdmhkAAAAAAAAAAAA"
    "AAAAAAAD6AAAB9AAAQAAAQAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAA"
    "AABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAABJ50cmFrAAAAXHRraGQAAAADAAAA"
    "AAAAAAAAAAABAAAAAAAAB9AAAAAAAAAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAA"
    "AAAAAAAAAABAAAAAAoAAAAFoAAAAAAAkZWR0cwAAABxlbHN0AAAAAAAAAAEAAAfQAAAEAAABAAAA"
    "AAQWbWRpYQAAACBtZGhkAAAAAAAAAAAAAAAAAAAwAAAAYABVxAAAAAAALWhkbHIAAAAAAAAAAHZp"
    "ZGUAAAAAAAAAAAAAAABWaWRlb0hhbmRsZXIAAAADwW1pbmYAAAAUdm1oZAAAAAEAAAAAAAAAAAAA"
    "ACRkaW5mAAAAHGRyZWYAAAAAAAAAAQAAAAx1cmwgAAAAAQAAA4FzdGJsAAAAwXN0c2QAAAAAAAAA"
    "AQAAALFhdmMxAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAAAAoABaABIAAAASAAAAAAAAAABFUxhdmM2"
    "My4yNC4xMDAgbGlieDI2NAAAAAAAAAAAAAAAGP//AAAAN2F2Y0MBZAAe/+EAGmdkAB6s2UCgL/lw"
    "EQAAAwABAAADADAPFi2WAQAGaOvhksiw/fj4AAAAABBwYXNwAAAAAQAAAAEAAAAUYnRydAAAAAAA"
    "ABqoAAAAAAAAABhzdHRzAAAAAAAAAAEAAAAwAAACAAAAABRzdHNzAAAAAAAAAAEAAAABAAABiGN0"
    "dHMAAAAAAAAALwAAAAEAAAQAAAAAAQAACgAAAAABAAAEAAAAAAEAAAAAAAAAAQAAAgAAAAABAAAK"
    "AAAAAAEAAAQAAAAAAQAAAAAAAAABAAACAAAAAAEAAAoAAAAAAQAABAAAAAABAAAAAAAAAAEAAAIA"
    "AAAAAQAACgAAAAABAAAEAAAAAAEAAAAAAAAAAQAAAgAAAAABAAAKAAAAAAEAAAQAAAAAAQAAAAAA"
    "AAABAAACAAAAAAEAAAoAAAAAAQAABAAAAAABAAAAAAAAAAEAAAIAAAAAAQAACgAAAAABAAAEAAAA"
    "AAEAAAAAAAAAAQAAAgAAAAABAAAKAAAAAAEAAAQAAAAAAQAAAAAAAAABAAACAAAAAAEAAAoAAAAA"
    "AQAABAAAAAABAAAAAAAAAAEAAAIAAAAAAQAACgAAAAABAAAEAAAAAAEAAAAAAAAAAQAAAgAAAAAB"
    "AAAKAAAAAAEAAAQAAAAAAQAAAAAAAAABAAACAAAAAAEAAAgAAAAAAgAAAgAAAAAcc3RzYwAAAAAA"
    "AAABAAAAAQAAADAAAAABAAAA1HN0c3oAAAAAAAAAAAAAADAAAAMRAAAAFAAAABEAAAARAAAAEQAA"
    "ABoAAAATAAAAEQAAABEAAAAaAAAAEwAAABEAAAARAAAAGgAAABMAAAARAAAAEQAAABoAAAATAAAA"
    "EQAAABEAAAAaAAAAEwAAABEAAAARAAAAGgAAABMAAAARAAAAEQAAABoAAAATAAAAEQAAABEAAAAa"
    "AAAAEwAAABEAAAARAAAAGQAAABMAAAARAAAAEQAAABkAAAATAAAAEQAAABEAAAAaAAAAEwAAABEA"
    "AAAUc3RjbwAAAAAAAAABAAAFpAAAAGJ1ZHRhAAAAWm1ldGEAAAAAAAAAIWhkbHIAAAAAAAAAAG1k"
    "aXJhcHBsAAAAAAAAAAAAAAAALWlsc3QAAAAlqXRvbwAAAB1kYXRhAAAAAQAAAABMYXZmNjMuMTYu"
    "MTAwAAAACGZyZWUAAAaybWRhdAAAAq4GBf//qtxF6b3m2Ui3lizYINkj7u94MjY0IC0gY29yZSAx"
    "NjQgcjMxMDggMzFlMTlmOSAtIEguMjY0L01QRUctNCBBVkMgY29kZWMgLSBDb3B5bGVmdCAyMDAz"
    "LTIwMjMgLSBodHRwOi8vd3d3LnZpZGVvbGFuLm9yZy94MjY0Lmh0bWwgLSBvcHRpb25zOiBjYWJh"
    "Yz0xIHJlZj0zIGRlYmxvY2s9MTowOjAgYW5hbHlzZT0weDM6MHgxMTMgbWU9aGV4IHN1Ym1lPTcg"
    "cHN5PTEgcHN5X3JkPTEuMDA6MC4wMCBtaXhlZF9yZWY9MSBtZV9yYW5nZT0xNiBjaHJvbWFfbWU9"
    "MSB0cmVsbGlzPTEgOHg4ZGN0PTEgY3FtPTAgZGVhZHpvbmU9MjEsMTEgZmFzdF9wc2tpcD0xIGNo"
    "cm9tYV9xcF9vZmZzZXQ9LTIgdGhyZWFkcz02IGxvb2thaGVhZF90aHJlYWRzPTEgc2xpY2VkX3Ro"
    "cmVhZHM9MCBucj0wIGRlY2ltYXRlPTEgaW50ZXJsYWNlZD0wIGJsdXJheV9jb21wYXQ9MCBjb25z"
    "dHJhaW5lZF9pbnRyYT0wIGJmcmFtZXM9MyBiX3B5cmFtaWQ9MiBiX2FkYXB0PTEgYl9iaWFzPTAg"
    "ZGlyZWN0PTEgd2VpZ2h0Yj0xIG9wZW5fZ29wPTAgd2VpZ2h0cD0yIGtleWludD0yNTAga2V5aW50"
    "X21pbj0yNCBzY2VuZWN1dD00MCBpbnRyYV9yZWZyZXNoPTAgcmNfbG9va2FoZWFkPTQwIHJjPWNy"
    "ZiBtYnRyZWU9MSBjcmY9MzIuMCBxY29tcD0wLjYwIHFwbWluPTAgcXBtYXg9NjkgcXBzdGVwPTQg"
    "aXBfcmF0aW89MS40MCBhcT0xOjEuMDAAgAAAAFtliIQAO//+py/gUxt6FFy9vyWDCNr/YRi4kgXb"
    "0nGJwgAAAwAAAwAAAwDHaGuPiyuH2TgAAAMDPgDbBjw+QvQt4rQ8BQx1inEAIEAAAAMAAAMAAAMA"
    "AAMAAC3hAAAAEEGaJGxDv/pYAAADAAADAy4AAAANQZ5CeIX/AAADAAAI+QAAAA0BnmF0Qr8AAAMA"
    "AAqYAAAADQGeY2pCvwAAAwAACpkAAAAWQZpoSahBaJlMCHf/+lgAAAMAAAMDLwAAAA9BnoZFESwv"
    "/wAAAwAACPkAAAANAZ6ldEK/AAADAAAKmQAAAA0BnqdqQr8AAAMAAAqYAAAAFkGarEmoQWyZTAh3"
    "//pYAAADAAADAy4AAAAPQZ7KRRUsL/8AAAMAAAj5AAAADQGe6XRCvwAAAwAACpgAAAANAZ7rakK/"
    "AAADAAAKmAAAABZBmvBJqEFsmUwId//6WAAAAwAAAwMvAAAAD0GfDkUVLC//AAADAAAI+QAAAA0B"
    "ny10Qr8AAAMAAAqZAAAADQGfL2pCvwAAAwAACpgAAAAWQZs0SahBbJlMCHf/+lgAAAMAAAMDLgAA"
    "AA9Bn1JFFSwv/wAAAwAACPkAAAANAZ9xdEK/AAADAAAKmAAAAA0Bn3NqQr8AAAMAAAqYAAAAFkGb"
    "eEmoQWyZTAh3//pYAAADAAADAy8AAAAPQZ+WRRUsL/8AAAMAAAj4AAAADQGftXRCvwAAAwAACpkA"
    "AAANAZ+3akK/AAADAAAKmQAAABZBm7xJqEFsmUwId//6WAAAAwAAAwMuAAAAD0Gf2kUVLC//AAAD"
    "AAAI+QAAAA0Bn/l0Qr8AAAMAAAqYAAAADQGf+2pCvwAAAwAACpkAAAAWQZvgSahBbJlMCHf/+lgA"
    "AAMAAAMDLwAAAA9Bnh5FFSwv/wAAAwAACPgAAAANAZ49dEK/AAADAAAKmAAAAA0Bnj9qQr8AAAMA"
    "AAqZAAAAFkGaJEmoQWyZTAh3//pYAAADAAADAy4AAAAPQZ5CRRUsL/8AAAMAAAj5AAAADQGeYXRC"
    "vwAAAwAACpgAAAANAZ5jakK/AAADAAAKmQAAABVBmmhJqEFsmUwIb//zIAAAAwAAB6UAAAAPQZ6G"
    "RRUsL/8AAAMAAAj5AAAADQGepXRCvwAAAwAACpkAAAANAZ6nakK/AAADAAAKmAAAABVBmqxJqEFs"
    "mUwIZ//kQAAAAwAAGBAAAAAPQZ7KRRUsL/8AAAMAAAj5AAAADQGe6XRCvwAAAwAACpgAAAANAZ7r"
    "akK/AAADAAAKmAAAABZBmu9JqEFsmUwIV/8AAAMAAAMAAK2BAAAAD0GfDUUVLCv/AAADAAAKmQAA"
    "AA0Bny5qQr8AAAMAAAqZ"
)


class PixVerseClient:
    """Real PixVerse OpenAPI client. Not exercised by the mock prototype."""

    def __init__(self, api_key, timeout=30):
        if not api_key:
            raise ValueError("PixVerse API key is required")
        self.api_key = api_key
        self.timeout = timeout

    def _headers(self, content_type="application/json"):
        return {"API-KEY": self.api_key,
                "Ai-trace-id": str(uuid.uuid4()),
                "Content-Type": content_type}

    def _post_json(self, path, payload):
        request = urllib.request.Request(
            API_BASE + path, data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(), method="POST")
        with urllib.request.urlopen(request, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _get_json(self, path):
        request = urllib.request.Request(
            API_BASE + path, headers=self._headers(), method="GET")
        with urllib.request.urlopen(request, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def upload_image(self, image_path):
        # Multipart upload per docs: POST /openapi/v2/image/upload -> Resp.img_id
        boundary = "----openshot" + uuid.uuid4().hex
        with open(image_path, "rb") as fh:
            data = fh.read()
        body = (("--%s\r\n" % boundary).encode()
                + ('Content-Disposition: form-data; name="image"; '
                   'filename="%s"\r\n' % os.path.basename(image_path)).encode()
                + b"Content-Type: application/octet-stream\r\n\r\n"
                + data + ("\r\n--%s--\r\n" % boundary).encode())
        request = urllib.request.Request(
            API_BASE + "/openapi/v2/image/upload", data=body,
            headers=self._headers("multipart/form-data; boundary=" + boundary),
            method="POST")
        with urllib.request.urlopen(request, timeout=self.timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return payload["Resp"]["img_id"]

    def submit(self, req):
        payload = {"model": req.model, "prompt": req.prompt,
                   "duration": int(req.duration), "quality": req.quality,
                   "generate_audio_switch": bool(req.generate_audio)}
        if req.reference_image:
            payload["img_id"] = self.upload_image(req.reference_image)
            path = "/openapi/v2/video/img/generate"
        else:
            payload["aspect_ratio"] = req.aspect_ratio
            path = "/openapi/v2/video/text/generate"
        response = self._post_json(path, payload)
        if response.get("ErrCode") != 0:
            raise RuntimeError("PixVerse submit failed: %s" % response)
        return GenerationResult(video_id=str(response["Resp"]["video_id"]),
                                status="pending")

    def poll(self, video_id):
        response = self._get_json("/openapi/v2/video/result/" + video_id)
        resp = response.get("Resp", {})
        status_code = resp.get("status")
        # 1 = succeeded, 5 = processing (per PixVerse docs); others = failed
        if status_code == 1:
            return GenerationResult(video_id=video_id, status="succeeded",
                                    progress=100, url=resp.get("url", ""))
        if status_code == 5:
            return GenerationResult(video_id=video_id, status="running")
        return GenerationResult(video_id=video_id, status="failed",
                                error=str(response))

    def download(self, result, dest_path):
        urllib.request.urlretrieve(result.url, dest_path)
        return dest_path
