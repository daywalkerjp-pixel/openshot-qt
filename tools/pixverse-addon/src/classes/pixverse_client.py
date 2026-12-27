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
    seed: int = 0                # 0 = unset
    count: int = 1
    multi_shot: bool = True
    off_peak: bool = False
    relax_mode: bool = False
    mode: str = "video"
    reference_images: list = None
    source_video: str = ""
    reference_videos: list = None
    reference_audios: list = None
    transparent_background: bool = False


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
    ("pixverse-v7", "480p"): 8, ("pixverse-v7", "720p"): 12, ("pixverse-v7", "1080p"): 24, ("pixverse-v7", "2k"): 36,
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


class CliPixVerseClient:
    """Backend driving the official PixVerse CLI (npm package `pixverse`).

    The CLI authenticates with the user's own PixVerse account via OAuth
    (`pixverse auth login`), so generation spends the account's normal
    Web/CPP credits -- unlike the developer API, whose credits are a
    separate pool and which only offers PixVerse's own models. The CLI
    also exposes third-party models hosted by PixVerse (Seedance, Kling,
    Veo, Wan, ...), which is why it is the recommended backend for a
    personal/fork build.

    Commands used (CLI v1.5.1):
      pixverse create video --prompt ... -m <model> -d <s> -q <quality>
                            --aspect-ratio <r> [--image <path>]
                            [--audio|--no-audio] --no-wait --json
      pixverse task status <id> --json
      pixverse asset download <id> --dest <dir> --json
    JSON field names are parsed defensively (id/video_id/task_id,
    status/state, url/video_url/download_url) because the exact schema
    is not part of the CLI's documented contract. Verified against a
    real run 2026-12-25 (Seedance 2.0 Fast, 5s, 720p, 135 account
    credits): submit returns {video_id, status: "submitted",
    cost_credits, params}; task status returns status 1 + media URL
    on success; asset download returns {id, type, file}.
    """

    def __init__(self, cli_path="pixverse", timeout=120):
        self.cli_path = cli_path or "pixverse"
        self.timeout = timeout

    def fetch_balance(self):
        """Return (total, daily, bonus) credits or raise."""
        payload = self._run_json(["account", "info", "--json"])
        def find(obj, keys):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k in keys and isinstance(v, (int, float)):
                        return v
                for v in obj.values():
                    r = find(v, keys)
                    if r is not None:
                        return r
            return None
        total = find(payload, ("total", "balance", "credits",
                               "credit_balance", "remaining"))
        daily = find(payload, ("daily", "daily_credits"))
        bonus = find(payload, ("bonus", "bonus_credits"))
        if total is None and daily is not None:
            total = (daily or 0) + (bonus or 0)
        return total, daily, bonus

    def fetch_video_capabilities(self, mode="video"):
        """Return (model_ids, constraints) from `capabilities --json`.

        The CLI bundles the official capability registry, so the model
        list and per-model duration/quality/aspect choices stay current
        when PixVerse adds or removes models -- no dialog update needed.
        Raises RuntimeError if the CLI or the registry is unavailable.
        """
        payload = self._run_json(["capabilities", "--json"])
        try:
            video = (payload["capability_domains"]["create"]
                     ["modes"][mode])
            model_ids = list(video["model_ids"])
            params = video["model_parameters"]
            constraints = {}
            for model in model_ids:
                quality = params["quality"][model]
                if "enum" in quality:
                    qualities = list(quality["enum"])
                else:
                    # Model ID fixes the quality (e.g. Kling *-pro);
                    # the registry states it in the description.
                    import re
                    match = re.search(
                        r"(\d+p)", quality.get("description", ""))
                    qualities = [match.group(1)] if match else ["720p"]
                aspect = params.get("aspect_ratio", {}).get(
                    model, {})
                aspects = (list(aspect["enum"]) if "enum" in aspect
                           else ["16:9", "9:16", "1:1"])
                constraints[model] = {
                    "duration": list(
                        params.get("duration", {}).get(
                            model, {}).get("enum", [5])),
                    "quality": qualities,
                    "aspect": aspects,
                }
        except (KeyError, TypeError) as exc:
            raise RuntimeError(
                "Unexpected capabilities format from PixVerse CLI: %s"
                % exc)
        if not model_ids:
            raise RuntimeError("PixVerse CLI reported no video models")
        cli_version = (payload.get("cli") or {}).get("version", "")
        # Defaults and cross-parameter rules also come from the
        # registry, not from constants here.
        defaults = {"model": video.get("default_model", ""),
                    "duration": {}, "multi_shot": None}
        for model in model_ids:
            entry = params.get("duration", {}).get(model, {})
            if "default" in entry:
                defaults["duration"][model] = entry["default"]
        multi = (video.get("parameters") or {}).get("multi_shot") or {}
        if "default" in multi:
            defaults["multi_shot"] = bool(multi["default"])
        rules = []
        for rule in video.get("rules") or []:
            when = rule.get("when") or {}
            image = (rule.get("parameters") or {}).get("image") or {}
            if image.get("required") and when.get("model"):
                rules.append({"image_required": when["model"]})
        for model, model_rules in (video.get("model_rules")
                                   or {}).items():
            for rule in model_rules or []:
                when = rule.get("when") or {}
                dur = (rule.get("parameters") or {}).get(
                    "duration") or {}
                if when.get("quality") and dur.get("enum"):
                    rules.append({
                        "model": model, "quality": when["quality"],
                        "durations": list(dur["enum"])})
        return model_ids, constraints, cli_version, defaults, rules

    # -- subprocess plumbing -------------------------------------------
    def _run_json(self, args, stdin_text=None):
        import subprocess
        # The host app may run packaged (AppImage/bundle) with its own
        # library paths exported; inheriting them breaks the external
        # CLI's node runtime (observed: exit 127 inside OpenShot's
        # AppImage). Strip loader/Python overrides for the child.
        env = {key: value for key, value in os.environ.items()
               if key not in ("LD_LIBRARY_PATH", "LD_PRELOAD",
                              "PYTHONHOME", "PYTHONPATH")}
        command = [self.cli_path] + args
        if os.name == "nt":
            # npm installs the CLI as a .cmd shim on Windows, which
            # CreateProcess cannot launch directly; route it through
            # cmd.exe. Resolve via PATH first so a bare "pixverse"
            # also works.
            import shutil
            resolved = shutil.which(self.cli_path) or self.cli_path
            if resolved.lower().endswith((".cmd", ".bat")):
                # Prefer running the CLI's JS entry with node directly:
                # cmd.exe /c mangles quoted arguments containing spaces
                # or non-ASCII text (observed on Japanese Windows: the
                # CLI exited 0 with no output at all).
                entry = os.path.join(
                    os.path.dirname(resolved), "node_modules",
                    "pixverse", "dist", "index.js")
                node = shutil.which("node")
                if node and os.path.isfile(entry):
                    command = [node, entry] + args
                else:
                    command = [os.environ.get("COMSPEC", "cmd.exe"),
                               "/c", resolved] + args
        try:
            # On Windows, console children (node.exe) flash a black
            # terminal window on every call -- including each status
            # poll -- unless CREATE_NO_WINDOW is set.
            creationflags = (subprocess.CREATE_NO_WINDOW
                             if os.name == "nt" else 0)
            proc = subprocess.run(
                command, capture_output=True, text=True,
                encoding="utf-8", errors="replace",
                input=stdin_text,
                timeout=self.timeout, env=env,
                creationflags=creationflags)
        except FileNotFoundError:
            raise RuntimeError(
                "PixVerse CLI not found: %s\nInstall it with "
                "`npm install -g pixverse`, then run `pixverse auth login`."
                % self.cli_path)
        except subprocess.TimeoutExpired:
            raise RuntimeError("PixVerse CLI timed out: %s" % " ".join(args))
        stdout = (proc.stdout or "").strip()
        payload = None
        if stdout:
            try:
                payload = json.loads(stdout)
            except ValueError:
                # Tolerate log lines around the JSON object.
                start, end = stdout.find("{"), stdout.rfind("}")
                if 0 <= start < end:
                    try:
                        payload = json.loads(stdout[start:end + 1])
                    except ValueError:
                        payload = None
        if proc.returncode != 0:
            detail = (proc.stderr or stdout or "").strip()
            hint = ""
            if proc.returncode == 3:
                hint = "\nRun `pixverse auth login` to sign in."
            elif proc.returncode == 4:
                hint = "\nAccount credits are insufficient for this request."
            raise RuntimeError("PixVerse CLI failed (exit %d): %s%s"
                               % (proc.returncode, detail[:500], hint))
        if payload is None:
            raise RuntimeError(
                "PixVerse CLI returned no JSON (exit %d): %s"
                % (proc.returncode,
                   (stdout or (proc.stderr or "").strip())[:500]))
        return payload

    @staticmethod
    def _find(payload, keys):
        """Depth-first search for the first non-empty value among keys."""
        if isinstance(payload, dict):
            for key in keys:
                value = payload.get(key)
                if value not in (None, "", [], {}):
                    return value
            for value in payload.values():
                found = CliPixVerseClient._find(value, keys)
                if found is not None:
                    return found
        elif isinstance(payload, list):
            for item in payload:
                found = CliPixVerseClient._find(item, keys)
                if found is not None:
                    return found
        return None

    # -- interface ------------------------------------------------------
    def submit(self, req):
        # Prompt goes through stdin ("--prompt -"): argument quoting
        # through cmd.exe on Windows corrupts spaces/non-ASCII text.
        mode = getattr(req, "mode", "video") or "video"
        model = {"v7": "pixverse-v7"}.get(req.model, req.model)
        images = list(getattr(req, "reference_images", None) or [])
        if not images and req.reference_image:
            images = [req.reference_image]
        if mode == "upscale":
            args = ["create", "upscale",
                    "--video", req.source_video,
                    "-q", "2160p", "--idempotency-key",
                    uuid.uuid4().hex, "--no-wait", "--json"]
            payload = self._run_json(args)
            video_id = self._find(
                payload, ("video_id", "task_id", "id"))
            if video_id is None:
                raise RuntimeError(
                    "PixVerse CLI submit returned no task id: %s"
                    % str(payload)[:500])
            return GenerationResult(
                video_id=str(video_id), status="pending",
                extra={"submit": payload})
        args = ["create", mode,
                "--prompt", "-",
                "-m", model,
                "-q", req.quality,
                "--no-wait", "--json"]
        if mode in ("video", "transition", "reference"):
            args += ["-d", str(int(req.duration)),
                     "--audio" if req.generate_audio
                     else "--no-audio"]
        if mode in ("video", "reference", "image"):
            args += ["--aspect-ratio", req.aspect_ratio]
        if mode == "video" and images:
            args += ["--image", images[0]]
        if mode in ("transition", "reference", "edit", "image") and images:
            args += ["--images"] + images
        if mode == "edit" and req.source_video:
            args += ["--video", req.source_video]
        if mode in ("reference", "edit"):
            if getattr(req, "reference_videos", None):
                args += ["--videos"] + list(req.reference_videos)
            if getattr(req, "reference_audios", None):
                args += ["--audios"] + list(req.reference_audios)
        if mode in ("video", "transition", "reference", "image"):
            if getattr(req, "seed", 0):
                args += ["--seed", str(int(req.seed))]
            if getattr(req, "count", 1) and int(req.count) > 1:
                args += ["--count", str(int(req.count))]
        if mode == "video":
            args.append("--multi-shot"
                        if getattr(req, "multi_shot", True)
                        else "--no-multi-shot")
        if mode in ("video", "transition", "image") and getattr(
                req, "relax_mode", False):
            args.append("--relax-mode")
        if mode == "image" and getattr(
                req, "transparent_background", False):
            args += ["--background", "transparent"]
        args += ["--idempotency-key", uuid.uuid4().hex]
        if mode in ("video", "transition", "reference") and getattr(
                req, "off_peak", False):
            args.append("--off-peak")
        payload = self._run_json(args, stdin_text=req.prompt)
        video_id = self._find(payload, ("video_id", "task_id", "id"))
        if video_id is None:
            raise RuntimeError("PixVerse CLI submit returned no task id: %s"
                               % str(payload)[:500])
        return GenerationResult(video_id=str(video_id), status="pending",
                                extra={"submit": payload})

    def poll(self, video_id):
        payload = self._run_json(["task", "status", str(video_id), "--json"])
        status = self._find(payload, ("status", "state"))
        url = self._find(payload, ("url", "video_url", "download_url")) or ""
        # CLI contract: done=1; retry=5,9,10; failed=7,8,17.
        if status == 1 or (isinstance(status, str)
                           and status.lower() in ("succeeded", "success",
                                                  "completed", "done")):
            return GenerationResult(video_id=video_id, status="succeeded",
                                    progress=100, url=str(url),
                                    extra={"poll": payload})
        if status in (7, 8, 17) or (isinstance(status, str)
                                    and status.lower() in ("failed",
                                                           "error")):
            return GenerationResult(video_id=video_id, status="failed",
                                    error=str(payload)[:500])
        progress = self._find(payload, ("progress", "percent")) or 0
        try:
            progress = int(progress)
        except (TypeError, ValueError):
            progress = 0
        return GenerationResult(video_id=video_id, status="running",
                                progress=max(0, min(99, progress)))

    def download(self, result, dest_path):
        # Prefer `asset download`: the media CDN URL from task status
        # returned HTTP 403 to a plain urllib fetch in a real run
        # (2026-12-25, Seedance 2.0 Fast test), while the CLI download
        # worked. Fall back to the URL only if the CLI path fails.
        try:
            return self._download_via_cli(result, dest_path)
        except RuntimeError:
            if result.url.startswith(("http://", "https://")):
                urllib.request.urlretrieve(result.url, dest_path)
                return dest_path
            raise

    def _download_via_cli(self, result, dest_path):
        dest_dir = os.path.dirname(os.path.abspath(dest_path))
        os.makedirs(dest_dir, exist_ok=True)
        before = set(os.listdir(dest_dir))
        payload = self._run_json(
            ["asset", "download", str(result.video_id),
             "--dest", dest_dir, "--json"])
        path = self._find(payload, ("path", "file", "dest", "local_path"))
        if not path or not os.path.isfile(str(path)):
            new_files = [name for name in os.listdir(dest_dir)
                         if name not in before]
            if not new_files:
                raise RuntimeError(
                    "PixVerse CLI download produced no file: %s"
                    % str(payload)[:500])
            path = os.path.join(dest_dir, sorted(new_files)[-1])
        if os.path.abspath(str(path)) != os.path.abspath(dest_path):
            shutil.move(str(path), dest_path)
        return dest_path
