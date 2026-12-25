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

import json
import os
import shutil
import subprocess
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
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, video_id + ".mp4")
        width, height = {"16:9": (1280, 720), "9:16": (720, 1280),
                         "1:1": (960, 960), "4:3": (1152, 864),
                         "3:4": (864, 1152)}.get(req.aspect_ratio, (1280, 720))
        seconds = min(max(1, int(req.duration)), 5)
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            subprocess.run(
                [ffmpeg, "-y", "-f", "lavfi",
                 "-i", "testsrc2=size=%dx%d:rate=24:duration=%d"
                       % (width, height, seconds),
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", path],
                check=True, capture_output=True)
        else:  # last resort so the import path still gets a file
            with open(path, "wb") as fh:
                fh.write(b"\x00" * 1024)
        return path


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
