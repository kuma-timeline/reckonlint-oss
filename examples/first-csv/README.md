# My score is unchanged. Can I still quote it?

In this fictional model comparison both files give A 92 points and B 88. Only line 4 changed. The original run protocol used the first attempt. The correction says A's score was the best of three. A statement that A scored at least 90 **on the first run** now needs review. So does a claim of first place under the same protocol. The literal value 92 and B's first-run score remain supported.

From the source checkout, run this in a fresh private workspace.

```sh
python3 -B -m reckonlint check examples/first-csv/plan.json --work .reckonlint-csv --html scores.html
```

Expect exit 1 and open `scores.html`. Copy the returned `job` value into `JOB`. The following commands list the three affected output locations, then show the changed clause in English, Japanese and Chinese.

```sh
python3 -B -m reckonlint impact "$JOB" --work .reckonlint-csv
python3 -B -m reckonlint trace "$JOB" cutoff --changes --work .reckonlint-csv
```

## Adapt it to one of your tables

1. Copy [the plan](plan.json), [old.csv](old.csv) and [new.csv](new.csv) outside the checkout. Use a new project ID and a fresh private workspace. Replace both source descriptions, capture times, version labels and data. Set rights to local-only while assessing your permissions. For example, use `{"reuse":"local","basis":"Authorized local review only"}` when that basis is true. Do not carry this example's grant of permission or completeness attestation into your project.
2. The `columns` object maps the original `item` and `observation` headers to `id` and `value`. Choose stable row keys. Keep the numeric measurements separate from the protocol notes. List every input row in the population that can affect the answer. Use `where` for the eligible population and `requires` for the notes that qualify it. Update the links when a new competitor brings a new protocol.
3. Replace each `expected` value with the claim you actually published, and `outputs` with its locations. Keep an unaffected assertion as a control. A correction that moves the protocol row to a different line must preserve its ID.
4. Compare the answer with a direct reading. In a fresh copy, remove the row starting with `protocol-A,` from the new file. With its two explicit links unresolved, the affected results are now `incomplete_or_unknown`. The other two are still unchanged. Try `python3 -B -m unittest tests.test_first_csv -v` for both variations.

This example detects a change to a declared condition. It does not interpret the sentence, infer unregistered links, translate text or prove that a run occurred. Review the [input contract](../../docs/contract.md) before using other sources.
