"""Pure validation of the future REAL Celeste trial evidence; no IO or launch."""
from datetime import datetime
import hashlib
import json

APP = "ddbot-tribo-piatan"
MID = "683e2d0f301128"
IDS = [82688, 38268, 5882, 1733]
IMAGE = "sha256:3dc4e6836af963045b1db9d0e2e72c96bea9433049cb038d9771721d059544a2"
ENGINE = "44810f5ab656ef676e6d7cb6b2f101de85f5c3e786a137cf949efe1b8564e943"
TRIAL_MANIFEST = "71fe6ed4b3b6b09ec12f58f0a32b42da78d829befe65cd049d3fcdd0601baa23"
SOURCE = "9d1300e56950cd72b851dc71b2ced46246c47b81"
LEDGER = "/data/tribo-celeste-20261204/trial-1"


def require(ok):
    if not ok:
        raise ValueError("celeste_real_victory_evidence_pending_or_invalid")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def aware(value):
    require(type(value) is str and 0 < len(value) <= 64)
    require(datetime.fromisoformat(value).tzinfo is not None)


def parsed(raw, maximum=32768):
    require(type(raw) is bytes and 0 < len(raw) <= maximum)
    value = json.loads(raw)
    require(type(value) is dict)
    return value


def validate_evidence(outcome_raw, started_raw, review_raw):
    outcome, started, review = parsed(outcome_raw), parsed(started_raw, 4096), parsed(review_raw, 8192)
    require(set(outcome) == {"schema", "app", "machine_id", "mode", "game_ids", "synthetic",
        "victory_observed", "engine_sha256", "manifest_sha256", "states", "continuous_enabled",
        "operator_outcome_review_pending"})
    require(type(outcome["schema"]) is int and outcome["schema"] == 1)
    require(outcome["app"] == APP and outcome["machine_id"] == MID and outcome["mode"] == "one_party_trial")
    require(outcome["game_ids"] == IDS and outcome["synthetic"] is False and outcome["victory_observed"] is True)
    require(outcome["engine_sha256"] == ENGINE and outcome["manifest_sha256"] == TRIAL_MANIFEST)
    require(outcome["continuous_enabled"] is False and outcome["operator_outcome_review_pending"] is True)
    states = outcome["states"]
    require(type(states) is dict and set(states) == set(map(str, IDS)))
    for gid in IDS:
        row = states[str(gid)]
        require(type(row) is dict and row.get("id") == gid and type(row.get("id")) is int)
        for key, count in (("factory_count", 1), ("armed_stop_after", 1), ("completed_runs", 1), ("victories", 1), ("defeats", 0)):
            require(type(row.get(key)) is int and row[key] == count)
        require(row.get("armed") is True and row.get("released") is False and row.get("stopped") is True)
    require(set(started) == {"app", "source_revision", "game_ids", "requested_start_utc", "state"})
    require(started["app"] == APP and started["source_revision"] == SOURCE and started["game_ids"] == IDS and started["state"] == "claimed")
    aware(started["requested_start_utc"])
    require(set(review) == {"app", "machine_id", "game_ids", "engine_sha256", "trial_manifest_sha256",
        "trial_outcome_sha256", "trial_started_sha256", "outcome_reviewed", "allow_continuous_after_victory", "reviewed_at_utc"})
    require(review["app"] == APP and review["machine_id"] == MID and review["game_ids"] == IDS)
    require(review["engine_sha256"] == ENGINE and review["trial_manifest_sha256"] == TRIAL_MANIFEST)
    require(review["trial_outcome_sha256"] == sha(outcome_raw) and review["trial_started_sha256"] == sha(started_raw))
    require(review["outcome_reviewed"] is True and review["allow_continuous_after_victory"] is True)
    aware(review["reviewed_at_utc"])
    require(datetime.fromisoformat(review["reviewed_at_utc"]) >= datetime.fromisoformat(started["requested_start_utc"]))
    return outcome, started, review


def make_receipt(outcome_raw, started_raw, review_raw):
    outcome, started, review = validate_evidence(outcome_raw, started_raw, review_raw)
    return {"schema": 1, "app": APP, "machine_id": MID, "image_digest": IMAGE,
        "game_ids": list(IDS), "engine_sha256": ENGINE, "trial_manifest_sha256": TRIAL_MANIFEST,
        "trial_ledger": LEDGER, "trial_started_sha256": sha(started_raw), "trial_outcome_sha256": sha(outcome_raw),
        "operator_review_sha256": sha(review_raw), "synthetic": outcome["synthetic"],
        "completed_runs": {str(gid): outcome["states"][str(gid)]["completed_runs"] for gid in IDS},
        "victories": {str(gid): outcome["states"][str(gid)]["victories"] for gid in IDS},
        "defeats": {str(gid): outcome["states"][str(gid)]["defeats"] for gid in IDS},
        "outcome_json": outcome_raw.decode("utf-8"), "started_json": started_raw.decode("utf-8"),
        "operator_review_json": review_raw.decode("utf-8")}


def validate_receipt(receipt):
    require(type(receipt) is dict)
    for key in ("outcome_json", "started_json", "operator_review_json"):
        require(type(receipt.get(key)) is str)
    expected = make_receipt(receipt["outcome_json"].encode(), receipt["started_json"].encode(), receipt["operator_review_json"].encode())
    require(receipt == expected)
    return receipt
