"""G0 — BRD completeness and approval (`dpf brd validate`).

The rubric (registry/brd-rubric.yaml) and the vocabulary list (registry/brd-vocabulary.yaml)
are data. Unanswered groups become questions for the business owner in the gap register
`generated/<product>/gaps.md`; nothing is written back into the specs.
"""

from __future__ import annotations

import re
from datetime import date

from dpf.core import Product, Report, write_text


def _get(d: dict, dotted: str):
    cur = d
    for part in dotted.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


NEEDS_DECISION = re.compile(r"\[NEEDS-DECISION\b", re.I)


def _filled(v) -> bool:
    if v is None:
        return False
    if isinstance(v, str):
        s = v.strip()
        return bool(s) and not NEEDS_DECISION.search(s)
    if isinstance(v, list):
        return len(v) > 0 and all(_filled(item) for item in v)
    if isinstance(v, dict):
        return len(v) > 0 and not any(NEEDS_DECISION.search(s) for s in _strings(v))
    return True


def _strings(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in _strings(v)]
    return []


def _term_hits(text: str, terms: list[str]) -> list[str]:
    hits = []
    for t in terms:
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(t)}(?![A-Za-z0-9_])", text, re.I):
            hits.append(t)
    return hits


def check_brd(p: Product, report: Report, write_gaps: bool = True) -> list[dict]:
    """Run G0 for one product. Returns the gap list (also written to gaps.md)."""
    report.head(f"G0 · BRD completeness — {p.id}", gate="G0")
    gaps: list[dict] = []
    if p.is_prototype:
        report.fail(f"{p.id} has status: prototype; use `dpf check {p.id} --gate proto` or promote with `dpf proto promote {p.id}` before G0")
        return gaps
    reg = p.registry
    rubric = reg.rubric
    brd = p.brd
    brd_path = p.brd_dir / "brd.yaml"
    spec_path = p.brd_dir / "spec.md"

    if not spec_path.exists():
        report.fail(f"BRD spec missing: {spec_path.relative_to(p.ws.root)}")
        return gaps
    if not brd_path.exists():
        report.fail(f"BRD answers missing: {brd_path.relative_to(p.ws.root)}")
        return gaps

    errs = p.ws.validate(brd, "brd.v1")
    report.check(not errs, "brd.yaml conforms to brd.v1",
                 f"brd.yaml does not conform to brd.v1: {'; '.join(errs[:5])}")

    spec = p.brd_spec
    meta = spec.purpose_meta
    report.check(meta.get("brd") == brd.get("brd_id"), f"spec and answers agree on id {brd.get('brd_id')}",
                 f"spec.md says BRD {meta.get('brd')!r}, brd.yaml says {brd.get('brd_id')!r}")
    report.check(meta.get("version") == brd.get("version"), f"spec and answers agree on version {brd.get('version')}",
                 f"spec.md version {meta.get('version')!r} differs from brd.yaml version {brd.get('version')!r}")
    if brd.get("product_id") != p.id:
        report.fail(f"brd.yaml product_id {brd.get('product_id')!r} is not {p.id!r}")

    # -- requirements and scenarios (group J)
    req_ids: list[str] = []
    deferred_ids: list[str] = []
    ax_ids: list[str] = []
    for r in spec.requirements:
        rid = r.meta.get("id")
        if not rid or not re.fullmatch(r"R-\d+", rid):
            report.fail(f"requirement '{r.name}' has no '**ID:** R-n' line")
            continue
        if rid in req_ids:
            report.fail(f"requirement id {rid} is used twice")
        req_ids.append(rid)
        st = r.meta.get("status", "active").lower()
        if st not in ("active", "deferred"):
            report.fail(f"{rid} has unknown status {r.meta.get('status')!r} (expected 'active' or 'deferred')")
        elif st == "deferred":
            deferred_ids.append(rid)
        if not r.normative:
            report.fail(f"{rid} '{r.name}' has no SHALL or MUST statement")
        scen = [s for s in r.scenarios if s.meta.get("id")]
        if not scen:
            report.fail(f"{rid} '{r.name}' has no business acceptance scenario (AX id)")
            gaps.append({"group": "J", "field": rid, "question": _group(rubric, "J").get("question", ""),
                         "context": r.name})
        for s in r.scenarios:
            sid = s.meta.get("id")
            if not sid or not re.fullmatch(r"AX-\d+", sid):
                report.fail(f"{rid}: scenario '{s.name}' has no valid '**ID:** AX-n' line"
                            + (f" (got {sid!r})" if sid else ""))
                continue
            if sid in ax_ids:
                report.fail(f"scenario id {sid} is used twice")
            ax_ids.append(sid)
            if not {"WHEN", "THEN"} <= s.keywords:
                report.fail(f"{sid} '{s.name}' needs WHEN and THEN steps")
    active_ids = [r for r in req_ids if r not in deferred_ids]
    if not active_ids:
        report.fail("BRD spec has no active requirements (add at least one active '### Requirement:' with '**ID:** R-n')")
    else:
        report.ok(f"{len(req_ids)} requirements, {len(ax_ids)} acceptance scenarios")
    if deferred_ids:
        report.info(f"deferred requirement(s) (excluded from G1–G4 until status is active): {', '.join(deferred_ids)}")

    # -- rubric groups A..K
    for group in rubric.get("groups", []) or []:
        missing = [f for f in group.get("fields", []) or [] if not _filled(_get(brd, f))]
        if group.get("check") == "scenario_per_requirement":
            continue
        if missing:
            report.fail(f"group {group['id']} ({group['title']}) unanswered: {', '.join(missing)}")
            gaps.append({"group": group["id"], "field": ", ".join(missing), "question": group.get("question", ""),
                         "context": group.get("title", "")})
        else:
            report.ok(f"group {group['id']} ({group['title']}) answered")

    # -- optional answers that the text suggests matter
    text = spec.raw.lower()
    for opt in rubric.get("optional", []) or []:
        if _filled(brd.get(opt["field"])):
            continue
        hints = [w for w in opt.get("hint_words", []) if re.search(rf"\b{re.escape(w)}", text)]
        if hints:
            report.warn(f"'{opt['field']}' is not answered but the BRD mentions {', '.join(hints)}")
            gaps.append({"group": "optional", "field": opt["field"], "question": opt.get("question", ""),
                         "context": f"mentions: {', '.join(hints)}"})

    # -- satisfies references
    known = set(req_ids)
    for path, refs in _satisfies(brd):
        bad = [x for x in refs if x not in known]
        if bad:
            report.fail(f"brd.yaml {path} cites unknown requirement(s) {', '.join(bad)}")

    # -- vocabulary
    vocab = reg.vocabulary
    corpus = "\n".join([spec.raw] + _strings({k: v for k, v in brd.items() if k != "changelog"}))
    for kind in ("modelling_terms", "technology_terms"):
        hits = _term_hits(corpus, vocab.get(kind, []) or [])
        label = "modelling vocabulary" if kind == "modelling_terms" else "technology choices"
        report.check(not hits, f"no {label} in the BRD",
                     f"BRD contains {label} that belongs in the TDD: {', '.join(hits)}")
    for pat in vocab.get("patterns", []) or []:
        found = sorted(set(m.group(0) for m in re.finditer(pat["regex"], corpus, re.I)))
        if found:
            report.fail(f"BRD {pat['message']} ({', '.join(found)})")

    # -- business domain & ownership (registry/domains.yaml)
    dom_name = (brd.get("domain") or "").strip()
    if reg.domains:
        dom_rec = reg.domain_for(dom_name)
        if dom_rec is None:
            report.warn(
                f"domain '{dom_name}' is not registered in registry/domains.yaml "
                "(register existing enterprise Knowledge Catalog Data Domains there)"
            )
        else:
            kc_id = dom_rec.get("knowledge_catalog_domain_id") or dom_rec["id"]
            report.ok(
                f"domain '{dom_name}' maps to Knowledge Catalog Data Domain '{kc_id}' "
                f"(domain owner: {dom_rec.get('owner') or 'unspecified'}, "
                f"product owner: {brd.get('business_owner')})"
            )

    # -- sources and glossary (registry consulted, never mutated)
    systems = reg.systems
    for s in brd.get("sources_believed", []) or []:
        if s.get("system") not in systems:
            report.warn(f"source '{s.get('system')}' is not in the source-system registry")
    labels = set()
    for t in reg.glossary_terms:
        labels.add(_norm(t.get("label") or t.get("term") or t.get("id")))
        labels.update(_norm(a) for a in t.get("aliases", []) or [])
    undefined = sorted({x for o in brd.get("required_outputs", []) or []
                        for x in (o.get("figures") or []) + (o.get("attributes") or [])
                        if _norm(x) not in labels})
    report.check(not undefined, "every figure and attribute is defined in the glossary",
                 f"not in the business glossary: {', '.join(undefined)}", warn=True)

    # -- unresolved [NEEDS-DECISION] placeholders
    nd_hits = [s for s in ([spec.raw] + _strings({k: v for k, v in brd.items() if k != "changelog"}))
               if NEEDS_DECISION.search(s)]
    if nd_hits:
        report.fail(f"BRD still contains {len(nd_hits)} unresolved [NEEDS-DECISION] marker(s); resolve before G0")

    # -- open questions and approval
    for q in brd.get("open_questions", []) or []:
        qid = q.get("id") or "open question"
        if not q.get("assumption"):
            report.fail(f"open question {qid} has no working assumption: {q.get('question')}")
            gaps.append({"group": "open", "field": qid, "question": q.get("question", ""),
                         "context": f"owner {q.get('owner', 'unassigned')}"})
        else:
            missing_meta = [k for k in ("owner", "due") if not _filled(q.get(k))]
            if missing_meta:
                report.fail(f"open question {qid} proceeds on an assumption but is missing {', '.join(missing_meta)} (ADR-009)")
            else:
                report.warn(f"open question {qid} proceeds on an assumption; the product stays provisional")
    report.check(brd.get("status") == "approved", "BRD is approved by the business owner",
                 f"BRD status is '{brd.get('status')}'; G0 needs 'approved'")
    _check_brd_signoff(p, report)

    if write_gaps:
        write_gap_register(p, gaps)
    return gaps


def _check_brd_signoff(p: Product, report: Report) -> None:
    """Verify digest-bound specs/brd/signoff.yaml (contract brd-signoff.v1, ADR-021)."""
    so = p.brd_signoff
    gates = p.registry.defaults.get("gates") or {}
    require_signed = bool(gates.get("g0_require_signed_brd", True))
    if so is None:
        if require_signed:
            report.fail(
                "BRD is not signed with a content digest: run `dpf brd signoff` to record G0 approval"
            )
        else:
            report.info("no digest-bound specs/brd/signoff.yaml present (run `dpf brd signoff` to bind G0 approval)")
        return

    errs = p.ws.validate(so, "brd-signoff.v1")
    report.check(not errs, "brd/signoff.yaml conforms to brd-signoff.v1",
                 f"brd/signoff.yaml invalid: {'; '.join(errs[:3])}")
    if so.get("product_id") != p.id:
        report.fail(f"brd/signoff.yaml product_id {so.get('product_id')!r} does not match '{p.id}'")
    expected_role = gates.get("g0_approver", "business_owner")
    if expected_role and so.get("role") != expected_role:
        report.fail(f"brd/signoff.yaml role is {so.get('role')!r}; platform policy requires '{expected_role}'")
    current_brd = f"{p.brd.get('brd_id')}@{p.brd.get('version')}"
    report.check(so.get("brd") == current_brd, f"BRD signature matches {current_brd}",
                 f"BRD signature is for {so.get('brd')}, current BRD is {current_brd}")
    digest = p.brd_digest()
    report.check(so.get("brd_digest") == digest, f"BRD signature matches current content digest ({digest[:19]}…)",
                 "BRD signature is invalid: spec.md or brd.yaml changed since G0 sign-off")

    signed_by_raw = (so.get("signed_by") or "").strip()
    domain = p.brd.get("domain") or p.manifest.get("domain") or "default"
    allowed = p.registry.authorized_principals(p.id, domain, so.get("role") or expected_role)
    if allowed and signed_by_raw.lower() not in allowed:
        report.fail(
            f"brd/signoff.yaml signer '{signed_by_raw}' is not bound to role '{so.get('role')}' "
            f"for domain '{domain}' in registry/roles.yaml"
        )

    sod = p.registry.separation_of_duties
    if sod.get("enforce", True) and "G0" in (sod.get("author_cannot_approve_gates") or ["G0", "G1", "G4"]):
        authored_by = (so.get("authored_by") or "").strip().lower()
        signed_by = signed_by_raw.lower()
        if allowed and not authored_by:
            report.fail(
                "brd/signoff.yaml omits authored_by while separation_of_duties is enforced; "
                "re-sign with --authored-by <author>"
            )
        elif authored_by and signed_by and authored_by == signed_by:
            report.fail(f"separation-of-duties violation at G0: '{so.get('signed_by')}' both authored and approved the BRD")


def write_brd_signoff(
    p: Product,
    by: str,
    role: str,
    when: str | None = None,
    note: str | None = None,
    links: list[str] | None = None,
    *,
    decision_id: str | None = None,
    auth_provider: str | None = None,
    workflow_execution_id: str | None = None,
    goldfish_digest: str | None = None,
    authored_by: str | None = None,
) -> dict:
    """Write digest-bound specs/brd/signoff.yaml (contract brd-signoff.v1)."""
    import yaml

    so: dict = {
        "product_id": p.id,
        "signed_by": by,
        "role": role,
        "date": when or date.today().isoformat(),
        "brd": f"{p.brd.get('brd_id')}@{p.brd.get('version')}",
        "brd_digest": p.brd_digest(),
    }
    if p.requirement_ids:
        so["covers_requirements"] = list(p.requirement_ids)
    if decision_id:
        so["decision_id"] = decision_id
    if auth_provider:
        so["auth_provider"] = auth_provider
    if workflow_execution_id:
        so["workflow_execution_id"] = workflow_execution_id
    if goldfish_digest:
        so["goldfish_digest"] = goldfish_digest
    if authored_by:
        so["authored_by"] = authored_by
    if note:
        so["note"] = note
    if links:
        so["links"] = list(links)
    header = (
        "# Business owner approval on BRD (contract brd-signoff.v1), written by `dpf brd signoff`.\n"
        "# Bound to brd_digest: editing spec.md or brd.yaml invalidates this approval until signed again.\n"
    )
    write_text(p.brd_dir / "signoff.yaml", header + yaml.safe_dump(so, sort_keys=False, allow_unicode=True))
    return so


def _group(rubric: dict, gid: str) -> dict:
    return next((g for g in rubric.get("groups", []) or [] if g.get("id") == gid), {})


def _satisfies(obj, path: str = "") -> list[tuple[str, list[str]]]:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "satisfies" and isinstance(v, list):
                out.append((path or "(root)", v))
            else:
                out += _satisfies(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _satisfies(v, f"{path}[{i}]")
    return out


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def write_gap_register(p: Product, gaps: list[dict]) -> None:
    lines = [f"# Gap register — {p.brd.get('brd_id', p.id)}", "",
             f"Generated by `dpf brd validate {p.id}` on {date.today().isoformat()}. Questions to put to the "
             "business owner. Answers go into the BRD (`brd.yaml` or `spec.md`) through a Git pull request; "
             "this file is regenerated, never edited.", ""]
    if not gaps:
        lines.append("No gaps. Every rubric group is answered and every requirement has an acceptance scenario.")
    else:
        lines += ["| Group | Field | Question | Context |", "|---|---|---|---|"]
        for g in gaps:
            lines.append(f"| {g['group']} | {g['field']} | {g['question']} | {g['context']} |")
    write_text(p.generated_dir / "gaps.md", "\n".join(lines) + "\n")
