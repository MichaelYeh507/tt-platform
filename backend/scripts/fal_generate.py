"""Generate ambient loop candidates from the arena still via fal.ai's queue API.

Usage:
  python fal_generate.py <model_id> <out_basename> [duration_s]

Reads FAL_KEY from backend/.env and never prints it. Prints request ids,
statuses and output URLs only. A 404 on submit means the model id does not
exist and nothing was charged; billing happens only when a request runs.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))
KEY = os.environ.get("FAL_KEY", "")
if not KEY:
    sys.exit("FAL_KEY is not set in backend/.env")

# The arena still MagicPath generated, already on public storage, so no upload
# step is needed for the image-to-video input.
IMAGE_URL = (
    "https://storage.googleapis.com/storage.magicpath.ai/generated-images/"
    "ed2b06ae-f48c-4e20-9b38-df46ff859523.png"
)

PROMPT = (
    "Slow atmospheric haze drifting through a dark empty broadcast arena, "
    "subtle volumetric light shimmer in the single spotlight beam above the "
    "table tennis table, faint dust particles floating in the light, "
    "completely static camera, no people, no text, very slow gentle ambient "
    "motion, cinematic"
)
NEGATIVE = (
    "camera movement, pan, zoom, tilt, people, players, crowd, text, logo, "
    "watermark, flicker, fast motion, cuts, scene change"
)


def _request(url: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Key {KEY}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


def main() -> None:
    model = sys.argv[1]
    out_base = sys.argv[2]
    duration = sys.argv[3] if len(sys.argv) > 3 else "5"

    payload = {
        "prompt": PROMPT,
        "negative_prompt": NEGATIVE,
        "image_url": IMAGE_URL,
        "duration": duration,
    }

    print(f"submitting to {model} ...")
    try:
        submitted = _request(f"https://queue.fal.run/{model}", payload)
    except urllib.error.HTTPError as err:
        body = err.read().decode()[:500]
        print(f"submit failed: HTTP {err.code}: {body}")
        sys.exit(2 if err.code == 404 else 1)

    request_id = submitted["request_id"]
    status_url = submitted["status_url"]
    response_url = submitted["response_url"]
    print(f"request {request_id} queued")

    while True:
        time.sleep(6)
        status = _request(status_url)
        state = status.get("status")
        print(f"  {state}", flush=True)
        if state == "COMPLETED":
            break
        if state in ("FAILED", "CANCELLED", "ERROR"):
            print(json.dumps(status, indent=1)[:800])
            sys.exit(1)

    result = _request(response_url)
    video = result.get("video") or {}
    url = video.get("url")
    if not url:
        print("no video url in response:")
        print(json.dumps(result, indent=1)[:800])
        sys.exit(1)

    out_path = os.path.join(os.path.dirname(__file__), f"{out_base}.mp4")
    print(f"downloading {url}")
    urllib.request.urlretrieve(url, out_path)
    print(f"saved {out_path} ({os.path.getsize(out_path):,} bytes)")


if __name__ == "__main__":
    main()
