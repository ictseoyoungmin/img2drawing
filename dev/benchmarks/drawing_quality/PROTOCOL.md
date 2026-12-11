# Matched drawing review

Run this developer-only Python module from the repository root with the audited
runtime installed. Use the [v1.7.0 plan](../../planning/vnext/V17_DRAWING_EVALUATION.md)
for the four briefs and limits. The harness never generates marks or chooses a
preferred image. Keep real inputs, receipts, keys and results outside Git.

## Curator

1. Call `seal_case(case_id, reference, prompt=..., primary=..., relations=...,
   crops=..., calibration=False)`. Use A–D, a reviewed public-facing question,
   unique relation names and 2–3 integer canvas rectangles. Registration fits
   the subject with centered margins. Mark open controls as calibration.
2. Use `assign(case, builds, environment)` once per pair. The builds mapping
   holds `baseline` and `candidate`, each with `wheel` and `skill` SHA-256 strings.
   Record the common model, effort, runtime and hardware as nonempty strings.
   Keep Python, library versions and tool constraints in the runtime description.
   Save each returned record once as private JSON. File hashes detect drift and
   do not authenticate an untrusted curator.
3. Dispatch separate workers in the private key's `order`. Send the same prompt,
   medium policy, limits and reference to each. Give each a unique work root.
   Record the packet-opening and stop times. Require explicit registration and
   the persisted supersample for the final full inspection.
4. Record both attempts with `freeze_run`. Count all checkpoint
   `executed_action_ids`, including discarded branches. If external retries
   or budgets cannot be audited, set `audited=False`. Keep rejected attempts
   with their error log. Do not resubmit a replacement image.
5. Call `make_packet(case, key, reference, runs, new_folder)`. Save the returned
   receipt privately. Send only the new folder's contents to reviewers. Inspect
   for accidental identifying text including author-supplied question wording.
   The side mapping is independent of dispatch order.

## Reviewer and decision

Review `whole-*.png` first, then `crop-*.png` and `full-*.png`. Do not show
votes to another reviewer. Record each response with `lock_review` and a new,
write-once JSON file. A critical issue flagged by only one reviewer requires a
third blind read. After locking, `decode` consumes the private receipt and the
two or three reviews, with the adjudicator last.

```python
from dev.benchmarks.drawing_quality import protocol as qa

# One invocation per frozen attempt, using independently recorded evidence.
run = qa.freeze_run(
    case, key, arm, worker=worker_id, png=png, checkpoint=checkpoint,
    started=opened_at, ended=stopped_at, actions=committed, cursor=cursor,
    audited=audit_complete, finished=current_finish, observations=observations,
    inspections=inspections, limits=known_limits, stop="complete",
)
# Public metadata comes from packet.json. Evidence covers every relation.
review = qa.lock_review(
    public, reviewer_id, primary="left", overall="tie", first_read=first_read,
    evidence=relation_notes, critical={"right": disputed_relation_names},
)
verdict = qa.decode(case, key, receipt, reviews)
summary = qa.decision(verdicts, mechanics=separate_checks_passed)
```

`decision` requires four distinct held-out subjects and eight workers with the
same pinned builds and environment. Pass `mechanics=True` only after the separate
replay, visibility, installation and compatibility checks. The harness verifies
profile, current finish, observed counts and final inspected PNG, and conservatively
checks material presence in the retained drawing. It cannot attest to unseen
subjects, visible role of every mark, model isolation, clock accuracy or which
wheel ran on the worker's machine. Record those separately.

## Reproduce a replay audit

Run with the matching installed wheel for each arm. Give each invocation a fresh
private export directory. Reopening verifies inspection evidence, so retain the
inspection manifests and original raw drawings alongside the checkpoint.

```python
from dev.benchmarks.drawing_quality.replay import audit_replay, check_audits

audit = audit_replay(case, key, run, export_directory)
# After collecting one sealed audit from each arm:
check_audits(receipt, [first_audit, second_audit])
```

This sequential reference implementation requests a bounded 24-position sample
(or all available positions if fewer), re-renders each position and measures
the final decoded GIF error. Keep decoded and distinct frame counts separate.
A palette can hide a faint change. Exact per-position hashes come from canonical
pixels. The fast pencil path can omit per-frame state digests. The final drawing
must still match the inspected PNG. Keep cross-installation and prior-session
checks separate. These audits do not establish artistic preference.
