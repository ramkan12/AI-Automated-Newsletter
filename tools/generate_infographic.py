#!/usr/bin/env python3
"""
Generate an AI infographic image via Kie.ai Nanobanana Pro (Google Gemini 3 Image).
Polls until the job completes and writes a PNG file + a base64 sidecar (.b64).
"""
import os
import sys
import time
import base64
import requests
from dotenv import load_dotenv

load_dotenv()

KIE_API_BASE = "https://api.kie.ai/api/v1"
POLL_INTERVAL = 5    # seconds between status checks
MAX_POLLS = 72       # 6 minutes max


def generate_infographic(
    prompt: str,
    output_path: str,
    aspect_ratio: str = "16:9",
    resolution: str = "1K",
) -> str:
    """
    Generate an infographic image and save it to output_path.
    Also writes a base64 sidecar at output_path + '.b64'.
    Returns the output_path on success.
    """
    api_key = os.environ["KIE_API_KEY"]
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    # Submit generation task
    create_resp = requests.post(
        f"{KIE_API_BASE}/jobs/createTask",
        headers=headers,
        json={
            "model": "nano-banana-pro",
            "input": {
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "resolution": resolution,
                "output_format": "png",
            },
        },
        timeout=30,
    )
    create_resp.raise_for_status()
    create_data = create_resp.json()

    data_block = create_data.get("data") or {}
    job_id = (
        data_block.get("taskId")
        or data_block.get("recordId")
        or create_data.get("jobId")
        or create_data.get("job_id")
        or create_data.get("id")
    )
    if not job_id:
        raise RuntimeError(f"No job ID in Kie.ai response: {create_data}")

    print(f"  Job submitted: {job_id}", file=sys.stderr)

    # Poll via recordInfo endpoint
    for attempt in range(MAX_POLLS):
        time.sleep(POLL_INTERVAL)

        status_resp = requests.get(
            f"{KIE_API_BASE}/jobs/recordInfo",
            headers=headers,
            params={"taskId": job_id},
            timeout=30,
        )
        status_resp.raise_for_status()
        resp = status_resp.json()
        data = resp.get("data") or {}
        state = (data.get("state") or "").lower()

        if state == "success":
            png_bytes = _extract_png(data, job_id)
            _write_output(png_bytes, output_path)
            return output_path

        if state in ("failed", "error", "cancelled"):
            raise RuntimeError(f"Kie.ai job {job_id} failed: {data.get('failMsg', resp)}")

        if attempt % 6 == 0:
            elapsed = attempt * POLL_INTERVAL
            print(f"  Waiting... {elapsed}s elapsed (state: {state!r})", file=sys.stderr)

    raise TimeoutError(f"Kie.ai job {job_id} timed out after {MAX_POLLS * POLL_INTERVAL}s")


def _extract_png(data: dict, job_id: str) -> bytes:
    """Extract PNG bytes from a completed Kie.ai recordInfo response.
    resultJson is a JSON string: {"resultUrls": ["https://..."]}
    """
    import json as _json

    result_json_str = data.get("resultJson", "")
    if result_json_str:
        result = _json.loads(result_json_str)
        urls = result.get("resultUrls", [])
        if urls:
            r = requests.get(urls[0], timeout=60)
            r.raise_for_status()
            return r.content

    raise RuntimeError(f"Cannot extract image from job {job_id}: resultJson={result_json_str!r}")


def _write_output(png_bytes: bytes, output_path: str) -> None:
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(png_bytes)
    # Write base64 sidecar for easy embedding
    with open(output_path + ".b64", "w") as f:
        f.write(base64.b64encode(png_bytes).decode())
    print(f"  Saved: {output_path} ({len(png_bytes):,} bytes)", file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python generate_infographic.py '<prompt>' '<output.png>' [aspect_ratio]")
        print("  aspect_ratio options: 1:1  16:9  3:2  4:3  9:16")
        sys.exit(1)

    prompt = sys.argv[1]
    out = sys.argv[2]
    aspect = sys.argv[3] if len(sys.argv) > 3 else "16:9"

    print(f"Generating: {prompt[:70]}...", file=sys.stderr)
    generate_infographic(prompt, out, aspect)
    print(f"Done → {out}")
