"""Script-free, offline HTML reports. Local inspection, not a publication route."""

from __future__ import annotations

import html
import os
from itertools import islice
from pathlib import Path
from urllib.parse import quote

from .contract import META, dump, formula, parse, require, selectors
from .project import done_job, summary
from .query import priority_changes
from .storage import journal

LABELS = {
    "unchanged": ("Unchanged", "変更なし"),
    "result_changed": ("Result changed", "結果変更"),
    "set_membership_changed": ("Population changed", "母集団変更"),
    "scope_or_definition_changed": ("Scope changed", "条件変更"),
    "review_required": ("Review required", "要確認"),
    "source_unavailable": ("Unavailable", "原典取得不能"),
    "incomplete_or_unknown": ("Unverified", "未確認"),
}


def esc(v):
    return html.escape(str(v), quote=True)


def value(x, ja, *, amount=False):
    if x is None:
        return "未確認" if ja else "Unknown"
    if isinstance(x, dict) and "rank" in x:
        rank = x["rank"]
        label = f"{rank:,}位" if ja else f"Rank {rank:,}"
        if x["ties"] > 1:
            label += f" ({x['ties']:,}件が同率)" if ja else f" (tie × {x['ties']})"
        return label
    if amount and isinstance(x, str):
        digits = x.removeprefix("-")
        if 4 <= len(digits) <= 100 and digits.isascii() and digits.isdigit() and digits[0] != "0":
            return f"{int(x):,}"
    return esc(dump(x) if isinstance(x, bool) else x)


def explain(row, ja):
    def t(a, b):
        return b if ja else a

    state = row["state"]
    reasons = row["reasons"]
    op = row["rule"]["op"]
    if any(x.endswith(":withdrawn") for x in reasons):
        return t(
            "Source withdrawn. Keep this record for local audit only.",
            "原典が撤回されました。履歴の確認に限って使用してください。",
        )
    if state == "source_unavailable":
        return t(
            "Retrieval failed. The missing edition supplies no evidence about deletion.",
            "取得に失敗しました。削除を示す根拠はありません。",
        )
    if state == "incomplete_or_unknown":
        return t(
            "Check coverage, keys and required values before drawing a conclusion.",
            "対象範囲、行の識別子、必須項目を確認するまで結論は保留です。",
        )
    if state == "review_required":
        return t(
            "Check the declared expectation and edition status.",
            "登録した期待値と版の有効性を確認してください。",
        )
    if state == "scope_or_definition_changed":
        return t(
            "An assumption changed. Check whether the editions still mean the same thing.",
            "前提が変わりました。同じ意味の値として扱えるか確認してください。",
        )
    if state == "set_membership_changed":
        return t(
            "The result held, but the selected set changed.",
            "計算結果は同じです。対象となる行の組み合わせが変わりました。",
        )
    if state == "unchanged":
        if reasons:
            return t(
                "The selected inputs changed. The declared result still holds.",
                "入力に変更がありました。指定した計算結果は同じです。",
            )
        return t("The declared dependencies still agree.", "指定された依存関係を照合しました。")
    if op == "rank":
        x = row["before"]["groups"]["main"].get("target_value")
        y = row["after"]["groups"]["main"].get("target_value")
        if x == y:
            return t(
                "The cited value held. Changes among peers affected the ranking or tie.",
                "引用値は同じです。他の行の変化で順位または同率数が変わりました。",
            )
    if op == "absent":
        return t(
            "The selection crossed between empty and nonempty.", "該当する行の有無が変わりました。"
        )
    if op == "threshold":
        return t(
            "The observation crossed the declared threshold.",
            "指定した基準を満たすかどうかが変わりました。",
        )
    return t("The calculation produced a different result.", "再計算した結果が変わりました。")


def card(db, m, job, r, ja, expanded=False, item=None):
    def t(a, b):
        return b if ja else a

    c = r["rule"]
    state = r["state"]

    def info(label, text):
        return f'<div class="row"><small>{esc(label)}</small><div>{text}</div></div>'

    def change(a, b):
        mark = "after" if a != b else "equal"
        return f'<span>{a}</span> <span class="arrow">→</span> <span class="{mark}">{b}</span>'

    before = value(r["before"]["value"], ja, amount=c["op"] != "text")
    after = value(r["after"]["value"], ja, amount=c["op"] != "text")
    actionable = r["requires_review"]
    label = LABELS[state][int(ja)]
    line = ""
    if item:
        action = item["action"]
        actionable = action in ("hold", "review")
        label = {
            "keep": t("Keep", "維持"),
            "review": t("Review", "要確認"),
            "matches_update": t("Matches update", "改定値と一致"),
            "hold": t("On hold", "保留"),
        }[action]
        a, b = item["versions"]
        source = (
            t("As published on ", "発表日固定 ") + a if item["edition"] != "latest" else f"{a} → {b}"
        )
        line = f'<div class="placement">{esc(c["outputs"][0])} · {esc(source)}</div>'
        before = value(item["before"], ja)
        after = value(item["after"], ja)
    title = esc((c.get("title_ja") if ja else None) or c.get("title", c["id"]))
    out = [
        f"""<details class="details {"review" if actionable else "ok"}" {"open" if expanded else ""}>
    <summary><div class="summary-top"><div><div class="id">{esc(c["id"])} · {esc(c["op"])}</div>
    <h3>{title}</h3>{line}</div><div><span class="badge">{label}</span></div>
    <div class="compare">{change(before, after)}</div><div class="toggle">{t("Inspect evidence", "根拠を確認")}</div>
    </div></summary><div class="trace">"""
    ]
    examples, more = priority_changes(db, m, job, r, 3)
    why = explain(r, ja)
    if item:
        out.append(info(t("In the article", "本文の値"), esc(item["shown"])))
        out.append(info(t("Underlying change", "元データの判定"), LABELS[state][int(ja)]))
        if item["action"] == "matches_update":
            why = t(
                "The source changed. The marked literal already matches the new value.",
                "原典は変わりました。本文の値は改定後と一致しています。",
            )
        elif "after:expected_mismatch" in r["reasons"] and state in (
            "result_changed",
            "review_required",
        ):
            why = t(
                "Check the marked number against the selected release before editing.",
                "記事の指定箇所を選択した版と照合してください。",
            )
        elif item["action"] == "keep" and item["edition"] != "latest":
            why = t(
                "This quote matches the specified edition. Keep its original date.",
                "指定した時点の発表値と一致します。引用時点を保ってください。",
            )
        if "tied" in item:
            tied = item["tied"]
            expected = item["rank"]["tied"]
            out.append(
                info(
                    t("Tie count, including this row", "当該行を含む同順位の件数"),
                    esc(f"{tied['before'] or '?'} → {tied['after'] or '?'}"),
                )
            )
            if any(x.endswith(":population_size_mismatch") for x in item["reasons"]):
                why = t(
                    "The ranking table has the wrong row count. Check the export and coverage.",
                    "順位表の件数が登録と一致しません。出力範囲と欠落を確認してください。",
                )
            elif any(n is not None and n != expected for n in tied.values()):
                why = t(
                    "The number of tied entries needs review. A rank alone cannot resolve it.",
                    "同順位の件数を確認してください。順位の数字だけでは解決できません。",
                )
        if "rights_pending" in item["reasons"]:
            why = t(
                "Check rights before relying on these results.", "利用条件が確認されるまで保留です。"
            )
        source = c["select"]["source"]
        a, b = (m[side][source] for side in ("before", "after"))
        revisions = list(dict.fromkeys(v["revision"] for v in (a, b)))
        out.append(info(t("Release reference", "出典の版"), "<br>".join(esc(v) for v in revisions)))
        credit = b["rights"].get("attribution")
        if credit:
            out.append(info(t("Attribution", "出典表示"), esc(credit)))
    if c["op"] == "rank" and state == "result_changed":
        above = [x["key"] for x in examples if x.get("vs_target", [""])[-1] == "above"]
        if above and (
            not item
            or (
                item["action"] == "review"
                and all(n == item["rank"]["tied"] for n in item["tied"].values())
                and "main:members" not in item["reasons"]
            )
        ):
            subject = ("、" if ja else ", ").join(above)
            target = c["target"]
            why = t(
                f"The cited value held. {subject} moved above {target}.",
                f"引用値は同じです。{subject}が{target}を上回りました。",
            )
    out.append(f'<p class="why">{esc(why)}</p>')
    if c["op"] == "rank":
        a, b = (r[side]["groups"]["main"].get("target_value") for side in ("before", "after"))
        out.append(
            info(
                t("Cited value", "引用値") + " · " + c["target"],
                change(value(a, ja, amount=True), value(b, ja, amount=True)),
            )
        )
    for _, sel in selectors(c):
        sid = sel["source"]
        old, new = m["before"][sid], m["after"][sid]
        for field in sorted(old["scope"].keys() | new["scope"].keys()):
            if old["scope"].get(field) != new["scope"].get(field):
                out.append(
                    info(
                        sid + " · " + field,
                        change(esc(old["scope"].get(field, "—")), esc(new["scope"].get(field, "—"))),
                    )
                )
    for ex in examples:
        a = ex.get("before", {}).get("row", {})
        b = ex.get("after", {}).get("row", {})
        direction = {
            "outside": "対象外",
            "above": "上",
            "tied": "同率",
            "below": "下",
            "unknown": "不明",
        }
        action = {"added": "追加", "removed": "削除", "edited": "訂正", "ambiguous": "重複"}
        what = action.get(ex["kind"], ex["kind"]) if ja else ex["kind"]
        movement = (
            " · " + " → ".join(direction[k] if ja else k for k in ex["vs_target"])
            if "vs_target" in ex
            else ""
        )
        out.append(
            info(
                what + " · " + ex["key"],
                change(
                    value(a.get("value", "—"), ja, amount="vs_target" in ex),
                    value(b.get("value", "—"), ja, amount="vs_target" in ex),
                )
                + esc(movement),
            )
        )
        for field in META:
            if a and b and a.get(field) != b.get(field):
                out.append(info(field, change(esc(a.get(field, "—")), esc(b.get(field, "—")))))
    if more:
        out.append(
            '<p class="muted">'
            + t(
                "Selected changes shown. Trace contains every relevant edit.",
                "代表的な変更を表示しています。全件は trace で確認できます。",
            )
            + "</p>"
        )
    if c.get("outputs"):
        out.append(info(t("Linked outputs", "関連する成果物"), esc(" · ".join(c["outputs"]))))
    out.append(
        '<details class="audit"><summary>'
        + t("Inspect sources and rule", "出典と判定条件を開く")
        + '</summary><div class="auditbody">'
    )
    out.append(info(t("Signals", "検出理由"), esc(" · ".join(r["reasons"]) or "—")))
    out.append(info(t("Current formula", "現行の演算条件"), f"<code>{esc(dump(formula(c)))}</code>"))
    for ex in examples:
        for side in ("before", "after"):
            if side in ex:
                out.append(info(ex["key"] + " · " + side, esc(ex[side]["location"])))
    if "previous" in c:
        out.append(
            info(t("Prior formula", "旧版の演算条件"), f"<code>{esc(dump(c['previous']))}</code>")
        )
    for role, sel in selectors(c):
        sid = sel["source"]
        old, new = m["before"][sid], m["after"][sid]
        a, b = r["before"]["groups"][role], r["after"]["groups"][role]
        out.append(f'<div class="traces"><strong>{esc(sid)} · {esc(role)}</strong>')
        out.append(info(t("Edition", "版"), change(esc(old["version"]), esc(new["version"]))))
        out.append(
            info(
                t("Selected rows", "対象行数"),
                change(value(a.get("count"), ja), value(b.get("count"), ja)),
            )
        )
        for label, spec in [(t("Previous", "旧版"), old), (t("Current", "新版"), new)]:
            record = {
                k: v for k, v in spec.items() if k not in ("sha256", "size", "ds", "index", "columns")
            }
            out.append(info(label, f"<code>{esc(dump(record))}</code>"))
        out.append(info(t("Filter", "抽出条件"), f"<code>{esc(dump(sel))}</code>"))
        for s in (old, new):
            stamp = s.get("sha256", "—")
            out.append(
                f"<small>{esc(s['version'])} · {esc(s['captured_at'])} · {esc(s['state'])}<br>SHA-256 {esc(stamp)}</small><br>"
            )
        out.append("</div>")
    out.append(
        '<div class="note"><code>reckonlint trace '
        + esc(job)
        + " "
        + esc(c["id"])
        + " --changes --work &quot;$WORK&quot;</code></div></div></details></div></details>"
    )
    return "".join(out)


def render(work, job, path, *, lang="en", page_size=80, article=None):
    """Generate one or more self-contained pages. Refuse to overwrite existing files."""
    require(lang in ("ja", "en") and page_size > 0, "invalid page options")
    path = Path(path)
    require(path.suffix == ".html", "use an .html output")
    ja = lang == "ja"

    def t(a, b):
        return b if ja else a

    def page(i):
        return path if i == 0 else path.with_name(path.stem + f"-{i + 1}.html")

    def link(i, text):
        return f'<a href="{quote(page(i).name, safe="")}">{text}</a>'

    css = Path(__file__).with_name("screen.css").read_text(encoding="utf-8")
    with journal(work) as db:
        m = done_job(db, job)
        s = summary(db, job)
        n = s["checked"]
        pages = (n + page_size - 1) // page_size
        require(all(not page(i).exists() for i in range(pages)), "choose a new report filename")
        stats = [
            (n, t("Claims", "検証数")),
            (s["review"], t("Review", "要確認")),
            (s["unknown"], t("Unknown", "未確認")),
            (s["after_reused"], t("Reused", "再利用")),
        ]
        meter = s["review"]
        if article is not None:
            require(article["job"] == job and len(article["items"]) == n, "mismatched article report")
            meter = article["review"] + article["hold"]
            stats = [
                (n, t("Marked", "登録数")),
                (article["review"], t("Review", "要確認")),
                (article["hold"], t("On hold", "保留")),
                (article["keep"] + article["matches_update"], t("Match", "一致")),
            ]
        metrics = "".join(
            f'<div><b class="{("flag" if i == 1 else "")}">{v:,}</b><small>{k}</small></div>'
            for i, (v, k) in enumerate(stats)
        )
        rows = db.execute(
            """SELECT body FROM result WHERE job=? ORDER BY
           CASE json_extract(body,'$.state') WHEN 'unchanged' THEN 2 ELSE 1 END,
           CASE json_extract(body,'$.rule.op') WHEN 'rank' THEN 0 WHEN 'value' THEN 1 ELSE 2 END,
           abs(json_extract(body,'$.after.value.rank')-json_extract(body,'$.before.value.rank')) DESC,
           claim""",
            (job,),
        )
        if article is not None:
            rows.close()
            priority = {"hold": 0, "review": 1, "matches_update": 2, "keep": 3}
            order = sorted(
                article["items"], key=lambda k: (priority[article["items"][k]["action"]], k)
            )
            rows = (
                db.execute("SELECT body FROM result WHERE job=? AND claim=?", (job, key)).fetchone()
                for key in order
            )
        for i in range(pages):
            nav = (
                (link(i - 1, "← " + t("Previous", "前へ")) if i else "")
                + f" {i + 1} / {pages} "
                + (link(i + 1, t("Next", "次へ") + " →") if i + 1 < pages else "")
            )
            title = t("Which claims need review?", "見直しが必要な主張")
            lead = t(
                "A check of two recorded editions. Open any claim to inspect the evidence.",
                "2つの版を比較しました。各項目から根拠を確認できます。",
            )
            if article is not None:
                title = t("Which numbers need review?", "見直しが必要な数値")
                lead = t(
                    "Only marked numbers are checked. A fixed date preserves a historical quotation.",
                    "印を付けた数値を照合しました。日付を固定した引用は、その発表時点の原典と比べます。",
                )
                if article["gate"] == "changes":
                    lead += " " + t(
                        "Strict mode flags every underlying change.",
                        "厳格モードでは訂正後も改定を表示します。",
                    )
            if not s["current"]:
                lead = t(
                    "Historical snapshot. A refresh has superseded or blocked this job.",
                    "これは履歴です。更新または取得失敗により、現在の根拠としての使用を停止しています。",
                )
            with open(
                page(i), "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)
            ) as f:
                if os.name == "posix":
                    os.fchmod(f.fileno(), 0o600)
                f.write(f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
                <meta name="viewport" content="width=device-width, initial-scale=1">
                <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
                <title>ReckonLint · {esc(m["project"])}</title><style>{css}</style></head><body class="{"article" if article is not None else "audit-view"}">
                <header><div class="wrap"><nav><div class="brand"><span class="logo" aria-hidden="true"></span> ReckonLint</div>
                <code>{esc(m["project"])} / {esc(job[:10])}</code></nav><h1>{title}</h1>
                <p>{lead}</p><div class="stats">{metrics}</div>
                <div class="meter"><i style="width:{meter * 100 / n:.3f}%"></i></div></div></header>
                <main class="wrap"><div class="bar"><h2>{t("Change report", "変更レポート")}</h2>
                <label><input type="checkbox" id="changes"> {t("Needs attention", "要対応のみ") if article is not None else t("Review only", "要確認のみ")}</label></div>
                <p class="muted">{t("Local snapshot · Check the latest status before reuse. A flag is a prompt for review.", "保存版です。判断の前に最新の原典を確認してください。")}</p>""")
                if pages > 1:
                    f.write(f'<div class="line">{nav}</div>')
                for j, (body,) in enumerate(islice(rows, page_size)):
                    row = parse(body)
                    item = article["items"][row["id"]] if article is not None else None
                    f.write(card(db, m, job, row, ja, j == 0 and item is None, item))
                f.write(
                    f"<footer>{nav}<p>{t('Private report · Inspect the original before sharing or acting.', '私用レポート · 共有や判断の前に必ず原典を確認してください。')}</p><code>{esc(job)}</code></footer></main></body></html>"
                )
    return pages
