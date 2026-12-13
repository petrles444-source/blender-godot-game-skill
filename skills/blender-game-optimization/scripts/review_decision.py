"""Record an explicit decision about one rendered static LOD. Never installs the asset."""
import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate(folder, record):
    screen = record.get("screen", [])
    view_ids = [item.get("view") for item in screen]
    review_px = record.get("review_px")
    if (record.get("status") != "AWAITING_HUMAN" or sorted(view_ids) != list(range(8))
            or not isinstance(review_px, int) or review_px <= 0):
        raise ValueError("Missing complete human review")
    tolerance = max(2, round(review_px * 0.05))
    for item in screen:
        measured = [item.get("control_px"), item.get("trial_px")]
        if any(not isinstance(value, int) or value < review_px - tolerance for value in measured):
            raise ValueError("Review image does not cover the declared projected size")
    for path, key in [(Path(record["source"]), "sha256"), (folder/"trial.glb", "trial_sha256"),
                      (folder/"review.png", "sheet_sha256")]:
        if sha(path) != record[key]:
            raise ValueError(f"Changed input or preview: {path}. Repeat comparison")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("decision", choices=("accept", "reject", "check"))
    parser.add_argument("--scope", help="Intended scene, camera and LOD")
    parser.add_argument("--quote", help="User's actual reply for this comparison only")
    parser.add_argument("--max-px", type=int)
    args = parser.parse_args()
    folder = args.folder
    report_path = folder/"report.json"
    record = json.loads(report_path.read_text(encoding="utf8"))
    validate(folder, record)
    log = folder/"decision.json"
    if args.decision == "check":
        result = json.loads(log.read_text(encoding="utf8"))
        if result.get("report_sha256") != sha(report_path):
            parser.error("Report changed")
        if (result.get("source_sha256") != record["sha256"]
                or result.get("trial_sha256") != record["trial_sha256"]
                or not 0 < result["max_px"] <= record["review_px"]
                or not result.get("quote", "").strip() or not result.get("scope", "").strip()):
            parser.error("Decision inconsistent with review")
        if args.scope is not None and args.scope != result["scope"]:
            parser.error("Outside reviewed scope")
        print(result["decision"], result["scope"], "limit_px", result["max_px"])
        if result["decision"] != "accept":
            raise SystemExit(1)
        if args.max_px is not None and not 0 < args.max_px <= result["max_px"]:
            parser.error("Outside reviewed size")
        return
    if not (args.quote or "").strip() or not (args.scope or "").strip():
        parser.error("Record the explicit reply and context")
    maximum = record["review_px"] if args.max_px is None else args.max_px
    if not 0 < maximum <= record["review_px"]:
        parser.error("Cannot widen the size range")
    result = {"decision": args.decision, "scope": args.scope, "quote": args.quote,
              "max_px": maximum, "source_sha256": record["sha256"],
              "trial_sha256": record["trial_sha256"], "report_sha256": sha(report_path)}
    with log.open("x", encoding="utf8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
    print("Recorded only", log)


if __name__ == "__main__":
    main()
