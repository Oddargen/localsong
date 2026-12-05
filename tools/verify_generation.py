"""Prove that real local generation works, end to end.

This is not a mock: it downloads a published checkpoint through the normal model
manager, loads it with the production engine adapter, runs inference, saves the
audio through the normal library path and prints where the file landed.

    python tools/verify_generation.py --model musicgen-small --seconds 4
    python tools/verify_generation.py --model acestep-v15-turbo --seconds 30

Needs internet the first time (for the weights) and the matching runtime:
    python tools/install_backend.py --backend musicgen
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from localsong.main import create_app  # noqa: E402
from localsong.registry import get_spec  # noqa: E402


def poll(fn, done, timeout: float, label: str):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = fn()
        if done(last):
            return last
        time.sleep(2)
    raise SystemExit(f"{label} timed out. Last state: {last}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Real inference smoke test")
    parser.add_argument("--model", default="musicgen-small")
    parser.add_argument("--seconds", type=float, default=4.0)
    parser.add_argument("--prompt", default="warm lo-fi hip hop with vinyl crackle and mellow Rhodes")
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--yes", action="store_true", help="skip the download confirmation")
    args = parser.parse_args()

    spec = get_spec(args.model)
    print(f"Model: {spec.display_name} ({spec.approx_size_gb} GB, {spec.license})")

    app = create_app(start_workers=True)
    # Loopback base_url: the API rejects any other Host header, exactly as it
    # does for a real browser session.
    with TestClient(
        app,
        base_url="http://127.0.0.1:8420",
        headers={"X-LocalSong-Client": "desktop"},
    ) as client:
        listing = client.get("/api/models")
        listing.raise_for_status()
        models = {row["spec"]["id"]: row for row in listing.json()}
        record = models[spec.id]
        if not record["installed"]:
            if not args.yes:
                answer = input(f"Download ~{spec.approx_size_gb} GB from {spec.repo_id}? [y/N] ")
                if answer.strip().lower() not in {"y", "yes"}:
                    print("Cancelled. Nothing was downloaded.")
                    return 1
            print("Downloading weights (this is the only network step)...")
            client.post(
                "/api/models/download",
                json={"model_id": spec.id, "accept_size_gb": 999},
            )
            final = poll(
                lambda: client.get("/api/models/downloads").json(),
                lambda rows: rows
                and rows[0]["model_id"] == spec.id
                and rows[0]["status"] in {"completed", "failed", "cancelled"},
                args.timeout,
                "Download",
            )
            state = final[0] if isinstance(final, list) else final
            if state["status"] != "completed":
                print(f"Download failed: {state['status']} {state['error']}")
                return 1
            print(f"Downloaded {state['bytes_done'] / 1024**3:.2f} GB")

        caps = set(spec.capabilities)
        payload = {
            "mode": "instrumental" if "instrumental" in caps else "simple",
            "model_id": spec.id,
            "profile": "balanced",
            "title": "LocalSong verification",
            "prompt": args.prompt,
            "lyrics": "",
            "negative_prompt": "",
            "vocal_style": "",
            "vocal_gender": "",
            "genres": ["Lo-fi"] if "genre_control" in caps else [],
            "moods": ["Calm"] if "mood_control" in caps else [],
            "instruments": "Rhodes, vinyl noise" if "instrument_control" in caps else "",
            "language": "en" if "language" in caps else "",
            "duration": args.seconds if "duration_control" in caps else None,
            "instrumental": True,
            "advanced": {"batch_size": 1},
        }
        # Only send the controls this checkpoint actually implements; the API
        # rejects unsupported ones instead of quietly ignoring them.
        if "bpm" in caps:
            payload["bpm"] = 82
        if "key" in caps:
            payload["key_scale"] = "A minor"

        print(f"Generating {args.seconds:.0f}s of audio on this machine...")
        response = client.post("/api/generate", json=payload)
        if response.status_code >= 400:
            print(f"Request rejected: {response.status_code} {response.text}")
            return 1
        job_id = response.json()["id"]

        job = poll(
            lambda: client.get(f"/api/jobs/{job_id}").json(),
            lambda value: value["status"] in {"completed", "failed", "cancelled"},
            args.timeout,
            "Generation",
        )
        if job["status"] != "completed":
            print(f"Generation {job['status']}: {job['error']}")
            log = client.get(f"/api/jobs/{job_id}/log").json()["log"]
            print(log[-2000:])
            return 1

        track = client.get(f"/api/tracks/{job['track_id']}").json()
        audio = client.get(track["audio_url"])
        waveform = client.get(track["waveform_url"]).json()
        print("\nSUCCESS — real audio generated locally")
        print(f"  title      {track['title']}")
        print(f"  model      {track['model_id']} ({track['engine']})")
        print(f"  duration   {track['duration']:.2f}s @ {track['sample_rate']} Hz")
        print(f"  format     {track['audio_format'].upper()}, {track['file_size'] / 1024:.0f} KB")
        print(f"  seed       {track['seed']}")
        print(f"  stream     HTTP {audio.status_code}, {len(audio.content):,} bytes")
        print(f"  waveform   {len(waveform['peaks'])} buckets")
        print(f"  stored in  {app.state.layout.music}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
