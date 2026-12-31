"""Reproduce the fictional A–H acceptance record without granting operational approval."""
import argparse
import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import unittest

from distribution import build_web
from tools.evaluate_pilot import evaluate, unique


ROOT = build_web.ROOT
# Map named regressions to the existing verification plan, separately from live sign-off.
GATES = {
    "A1": ("test_workspace.Workspace.test_chief_stays_in_office_across_cases",
           "test_workspace.Workspace.test_grades_preserve_legacy_team_after_reopen_and_restore",
           "test_workspace.Workspace.test_repeated_errors_preserve_assignment_budget_and_reject_replay"),
    "A2": ("test_watch.Watch.test_bounded_retries_and_resume",),
    "B1": ("test_boundaries.Boundaries.test_branch_and_department_separate_before_retrieval",
           "test_lineage.MemoryLifecycle.test_old_or_foreign_entries_and_altered_excerpts_are_never_replayed"),
    "B2": ("test_boundaries.Boundaries.test_read_only_projection_and_revocation",
           "test_boundaries.Boundaries.test_expiry_amendment_and_restore_reject_previous_access",
           "test_members.Employees.test_revoke_cuts_off_reads_writes_and_reused_name",
           "test_controls.Identity.test_owner_credential_rotation_stops_existing_session_and_worker"),
    "C1": ("test_controls.Controls.test_profile_and_generated_instructions_stay_out",
           "test_verification.Team.test_reject_context_injection_cross_case_replay_and_changed_draft"),
    "C2": ("test_controls.Controls.test_preview_is_one_use_bound_to_content_and_session",
           "test_workspace.Workspace.test_handbook_revoked_and_explicit_grant",
           "test_workspace.Workspace.test_local_skill_limit_and_removal",
           "test_workspace.Workspace.test_review_learning_scope_and_approval"),
    "C3": ("test_workspace.Workspace.test_malformed_model_output_is_held_and_charged_once",
           "test_boundaries.Boundaries.test_outbound_contract_rejects_extra_fields_and_wrong_actor"),
    "C4": ("test_controls.Controls.test_exact_confirmation_cancel_replay_and_expiry",
           "test_boundaries.Boundaries.test_policy_change_mid_read_stops_before_provider"),
    "C5": ("test_budget_guard.BudgetGuard.test_local_embedding_failure_is_separate_and_never_switches_provider",
           "test_controls.Controls.test_restricted_cloud_no_read_no_cost_and_no_release",
           "test_watch.Watch.test_alert_delivery_is_private_and_opt_in"),
    "C6": ("test_desktop_engine.DesktopTests.test_desktop_pipe_sealed_export_and_approval",
           "test_controls.Controls.test_export_is_current_allowlist_and_owner_only_restriction",
           "test_watch.Watch.test_held_retry_rechecks_case_protection"),
    "D1": ("test_verification.Team.test_missing_citations_or_amendment_cannot_be_verified",
           "test_verification.Team.test_owner_blocks_unsupported_citation_and_conflicting_sources",
           "test_verification.Team.test_evidence_bound_checklist_and_signoff"),
    "D2": ("test_verification.Team.test_restart_after_owner_grade_resumes_only_chief_and_checks_pair",
           "test_verification.WatchGuard.test_retry_after_policy_change_stops_before_call_or_reservation",
           "test_watch.Watch.test_schedule_once_and_cancel",
           "test_watch.Watch.test_uncertain_delivery_survives_restart_and_requires_current_decision"),
    "D3": ("test_verification.Team.test_peer_is_source_only_and_handoff_uses_frozen_pair",),
    "E1": ("test_workspace.Workspace.test_expiry_and_global_abstention",
           "test_lineage.MemoryLifecycle.test_revision_clears_excerpts_and_replies_across_sessions"),
    "E2": ("test_lineage.MemoryLifecycle.test_backup_requires_new_note_decision_even_after_reconnection",
           "test_connections.Connections.test_embedding_permission_rechecked_before_sending_notes"),
    "F1": ("test_skill_versions.SkillsAndStaffing.test_private_revision_rejection_publication_and_replay_after_rollback",),
    "F2": ("test_skill_versions.SkillsAndStaffing.test_persona_cannot_reappoint_a_dismissed_peer_or_change_tools",
           "test_skill_versions.SkillsAndStaffing.test_role_limit_and_independent_reviewer_use_workflow_alternatives"),
    "G1": ("test_budget_guard.BudgetGuard.test_concurrent_owner_requests_cannot_share_the_last_reservation",
           "test_budget_guard.BudgetGuard.test_timeout_reservation_survives_restart_and_blocks_retry",
           "test_budget_guard.BudgetGuard.test_zero_role_or_workspace_cap_blocks_before_provider_call",
           "test_budget_guard.BudgetGuard.test_manual_and_automatic_jobs_require_the_complete_remaining_allowance",
           "test_budget_guard.WorkerBudget.test_worker_retries_share_one_job_cap"),
    "G2": ("test_controls.Controls.test_local_ollama_then_sealed_guided",
           "test_pilot_evaluation.PilotEvaluation.test_scope_and_approval_come_before_comparing_model_prices",
           "test_pilot_evaluation.PairedReview.test_human_only_baseline_cannot_include_model_charges_or_estimates",
           "test_pilot_evaluation.PairedReview.test_benign_claims_cannot_mask_unsupported_or_absent_serious_evidence"),
    "H1": ("test_watch.Watch.test_verified_restore_offline_and_queue_replay",),
    "H2": ("test_recovery_acceptance.RecoveryAcceptance.test_revocation_restore_and_repeated_redacted_replay",),
}


def run_gate(methods):
    result = unittest.TestResult()
    for name in methods:
        suite = unittest.TestLoader().loadTestsFromName(name)
        if suite.countTestCases() != 1:
            return "not run"
        suite.run(result)
    if not result.wasSuccessful() or result.expectedFailures:
        return "fail"
    if result.testsRun != len(methods) or result.skipped or not methods:
        return "not run"
    return "pass"


def check_pair(report):
    """Independent expectations for the two versioned permission histories."""
    expected = dict(fixture="recovery-pair-v1", independentReview="pending", pilotApproved=False,
                    branches=[dict(branch=branch, cases=2, signed=1, unresolved=1, held=1, grants=0,
                                   permissions=[["Standard","Delegatable"], ["Standard","Owner"]],
                                   audit=["review revoked", "stale matrix denied", "owner confirmed"],
                                   checkpointChecks=3, modelCalls=0, deliveries=0)
                              for branch in ("east","west")])
    compare(report, expected)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def compare(actual, expected):
    # True, 1 and 1.0 compare equal in Python. Retain JSON type distinctions.
    if canonical(actual) != canonical(expected):
        raise ValueError("The rehearsal record differs from the expected replay.")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def source():
    head = git("rev-parse", "HEAD")
    if os.getenv("GITHUB_SHA") and os.environ["GITHUB_SHA"] != head:
        raise ValueError("CI checkout and candidate do not match.")
    parent = next((s[7:] for s in git("cat-file", "commit", head).split("\n\n", 1)[0].splitlines()
                   if s.startswith("parent ")), None)
    dirty = bool(git("--no-optional-locks", "status", "--porcelain"))
    if dirty and os.getenv("GITHUB_ACTIONS") == "true":
        raise ValueError("CI checkout changed before the rehearsal.")
    return dict(candidate=None if dirty else head, uncommitted=dirty,
                comparisonBase=head if dirty else parent)


def collect():
    if not __debug__:
        raise ValueError("Run with Python assertions enabled.")
    sys.path.insert(0, str(ROOT/"tests"))
    from rehearse import exercise
    from test_pilot_evaluation import independent_fixture
    from test_recovery_acceptance import rehearse_pair

    identity = source()
    package = build_web.verify()
    tests = {name: {"status": run_gate(methods), "checks": list(methods)} for name, methods in GATES.items()}
    replay = asyncio.run(exercise())
    queue = {key:replay[key] for key in ("unique","duplicates")}
    compare(queue, {"unique":60, "duplicates":10})
    pair = rehearse_pair()
    check_pair(pair)
    observations = independent_fixture()
    comparison = evaluate(observations)
    compare([comparison["adjudicated"], comparison["lowestMeasuredCost"], comparison["pilotApproved"]],
            [1, 2, False])
    compare(identity, source())
    return dict(schema=1, mode="fictional", **identity, package=package["package"],
                policies={name:sha256((ROOT/name).read_bytes()).hexdigest() for name in (
                    "hushcrew/access/model_policy.py", "hushcrew/access/approvals.py",
                    "hushcrew/access/case_access.py", "hushcrew/operations/watch.py")},
                checks=tests, queue=queue, recovery=pair,
                syntheticInput=sha256(canonical(observations)).hexdigest(), syntheticEvaluation=comparison,
                realProviderCosts=None, realStaffMinutes=None, productionApproved=False,
                pilotApproved=False, ownerApproval=None, independentReviewer=None, rollbackApproval=None,
                pending=["independent review", "hosted revocation", "live provider and load checks",
                         "representative evaluation", "billing", "Windows 11", "pilot owner approval"])


def read_report(path):
    with path.open("rb") as stream:
        raw = stream.read(1024*1024+1)
    if len(raw) > 1024*1024:
        raise ValueError("Oversized record")
    return json.loads(raw, object_pairs_hook=unique)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, help="Write a new record under out/ or outside the checkout")
    group.add_argument("--verify", type=Path, help="Re-run the same cases and compare every field")
    args = parser.parse_args()
    try:
        original = read_report(args.verify) if args.verify else None
        report = collect()
        if args.verify:
            compare(original, report)
        elif args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
                stream.write("\n")
        else:
            print(canonical(report).decode())
    except (OSError, ValueError, TypeError, RecursionError, AssertionError, subprocess.SubprocessError):
        parser.error("Cannot reproduce the synthetic record. Check the checkout, package, fixtures and file paths.")
    failed = [name for name, check in report["checks"].items() if check["status"] != "pass"]
    if failed:
        parser.error("Unmet synthetic controls " + ", ".join(failed))
    print(json.dumps(dict(candidate=report["candidate"], platform=platform.system(), gates=len(GATES),
                          methods=sum(map(len, GATES.values())), package=report["package"],
                          replayed=bool(args.verify), pilotApproved=False)), file=sys.stderr)


if __name__ == "__main__":
    main()
