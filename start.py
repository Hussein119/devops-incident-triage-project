"""Run evals when needed, then start the API."""

from __future__ import annotations

from app.settings import ROOT, config

import argparse
import os
import shutil
import subprocess

import uvicorn

from evals.state import fingerprint, load_state, needs_run, save_state


def ensure_client() -> None:
    index = ROOT / "client" / "dist" / "index.html"
    if index.exists():
        return
    npm = shutil.which("npm")
    if not npm:
        print("React client is not built. Install Node and run: cd client && npm install && npm run build")
        return
    print("Building the React client...")
    subprocess.check_call([npm, "install"], cwd=ROOT / "client")
    subprocess.check_call([npm, "run", "build"], cwd=ROOT / "client")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Run evals even if nothing changed")
    parser.add_argument("--skip-evals", action="store_true", help="Start the server without evals")
    args = parser.parse_args()
    os.chdir(ROOT)
    ensure_client()

    if not args.skip_evals:
        should_run, reason = needs_run(force=args.force)
        print(reason)
        state = load_state()
        if state and not should_run:
            print("Last eval result:", "passed" if state.get("passed") else "failed", state.get("scores"))
            if state.get("finished") and not state.get("passed"):
                print("Warning: the last eval run failed. The app will still start.")
        if should_run:
            from evals.run_evals import main as run_evals

            try:
                summary = run_evals()
            except Exception as exc:  # noqa: BLE001
                print(f"Warning: evals did not finish: {type(exc).__name__}: {exc}")
                summary = {"skipped": False, "passed": False, "provider": None, "scores": None}
                save_state({**summary, "skipped": False}, fingerprint())
                # Mark unfinished by rewriting finished=false
                current = load_state() or {}
                current["finished"] = False
                from evals.state import STATE_PATH
                import json

                STATE_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")
            else:
                if not summary.get("skipped"):
                    save_state(summary, fingerprint())
                    if not summary.get("passed"):
                        print("Warning: evals failed. The app will still start.")
    else:
        print("Skipping evals.")

    uvicorn.run("app.main:app", host=config.server.host, port=config.server.port, reload=False)


if __name__ == "__main__":
    main()
