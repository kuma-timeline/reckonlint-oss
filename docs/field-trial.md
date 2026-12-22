# Try this on one real update

Choose a publication or test suite where someone already checks updates. Start with two lawfully retained versions and one statement whose population, expected answer and exceptions the reviewer can explain. Keep application data in a private directory. The tool has no telemetry.

1. Before running either workflow, have an independent reviewer fix the two input digests, intended rules and reference decisions. Include true changes, clean controls, incomplete data and one exception that changes the interpretation of a stable value. Reconcile disagreements. Keep the reference hidden from the participants.
2. Run the existing workflow and the assisted one against the same evidence and questions. Use independent reviewers, or rotate reviewers and order across tasks. Avoid scoring a repeated answer recalled from the prior trial. Record prior exposure, assignment, interruptions and any exclusions.
3. Include the cost of mapping keys, labeling populations, checking permissions, authoring rules and correcting extraction. Measure initial setup separately and include it in the total. Record how often a person had to reopen a source. On the next edition, record actual additional setup. Keep first-run and recurring results separate.
4. An independent reviewer checks every answer, including clean and unknown decisions, against the exact edition, location, formula, exceptions and limits. Treat an unattempted answer as unknown with unsupported evidence. Preserve a separate record of timeouts and unresolved disagreements.
5. If a model is authorized, hold model version, reasoning settings, task, sources and quality criteria fixed. Include follow-up evidence, tools, retries and prompt overhead. Prefer observed usage to estimates. Use `null` when counts are unavailable. Keep model-assisted and human-only trials separate.

## Two-update adoption log

For a lighter first pilot, choose one maintained article with a current number, a dated quotation and a clean control. Have someone unfamiliar with the tool try the [one-command exercise](../README.md#try-two-updates-with-one-command), then register a real claim on their own authorized export. Time reading, installation, mapping, approval and edits separately. Note any place they needed help. A scripted run cannot substitute for this observation.

For each of two real updates, record the source versions, expected target lines, actual flags, misses, clean decisions, holds and the time to get back to a reviewed result. Include time spent on metadata approval and false alarms. Keep failed attempts. Ask whether the maintainer chose to run it again and why. Count a second use only after it happened. If a smaller dedicated check works better, record that too.

Keep records local. Share only redacted information with permission. Public references to a real integration, a later rerun and any accepted fixes are more useful than raw downloads. A trial or an unmerged proposal alone does not establish adoption.

## Local ledger

Supply one JSON object per line, with exactly the following keys. Use opaque local identifiers. Do not commit this file. A fabricated shape illustrating the fields is below. The placeholders intentionally cannot be scored.

```json
{
  "pair": "local-task-id",
  "gold": {"c1": {"action": "review", "critical": true}},
  "baseline": {
    "setup_ms": null, "review_ms": null, "opened_sources": null,
    "tool_calls": null, "input_tokens": null,
    "decisions": {"c1": {"action": null, "support_ok": null, "condition_ok": null}}
  },
  "assisted": {
    "setup_ms": null, "review_ms": null, "opened_sources": null,
    "tool_calls": null, "input_tokens": null,
    "decisions": {"c1": {"action": null, "support_ok": null, "condition_ok": null}}
  }
}
```

- Use `unchanged` for a supported, comparable answer. Use `review` for changed scope, membership or answer, mismatch with a published assertion, withdrawal or supersession. Use `unknown` for inaccessible or insufficient evidence. These are reviewer actions, a coarser classification than the seven machine states.
- Require all claim IDs in both arms. Set `support_ok` to true only if the evidence supports the answer, including a valid explanation for deferring judgment. For a critical item record `condition_ok` as a Boolean indicating whether every essential condition and exception was retained. Otherwise it must be null.
- Costs are nonnegative integers. Review time must be positive. Count repeated opens in `opened_sources`. Enter tool calls and tokens for both arms or neither. Mixed measurement coverage produces a null aggregate and a count of measured pairs. Use a unique `pair` per task.

```sh
python3 -B benchmarks/field_trial.py /path/to/private/trial.jsonl
```

The [scorer](../benchmarks/field_trial.py) returns aggregate counts only. Divide correct actions and fully supported decisions by all decisions, false cleans by reference decisions requiring attention, and conditions kept by critical conditions. Report an undefined rate for an empty denominator. Compare total milliseconds as well as review time. Never hide a new false clean, lost exception or excluded task behind faster averages. The software cannot verify the provenance of manually entered measurements.

If disclosure is authorized, an anonymized aggregate, the versions, the evaluation protocol and a small independently reproducible failure are useful. Omit raw inputs, logs, personal data, confidential identifiers and restricted links. No results from people or model sessions are bundled with this project.
