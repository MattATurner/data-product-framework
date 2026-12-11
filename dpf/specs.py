"""DPF specification markdown parser.

Understands the DPF spec format (`## Purpose`, `## Requirements`, `### Requirement:`,
`#### Scenario:` with `- **WHEN**` / `- **THEN**` bullets) plus DPF metadata lines, which keep
identifiers out of headings so requirement titles stay clean and stable across diffs:

    ### Requirement: Order line grain
    **Decision:** D-3 · **Satisfies:** R-2, R-3 · **Model:** fct_order_line · **Grain:** order_id, order_line_no
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

KNOWN_META_KEYS = frozenset({
    "id", "status", "brd", "tdd", "version", "owner", "steward", "domain", "product",
    "decision", "satisfies", "verifies", "model", "grain", "layer", "methodology", "adr",
    "source", "priority", "due",
})
META_LINE = re.compile(r"^\s*\*\*[A-Za-z][A-Za-z ]*:\*\*")
META_PAIR = re.compile(r"\*\*([A-Za-z][A-Za-z ]*):\*\*\s*(.*?)\s*(?=\s[·|]\s\*\*|$)")
NORMATIVE = re.compile(r"\b(SHALL|MUST)\b")
STEP = re.compile(r"^\s*-\s+\*\*(GIVEN|WHEN|THEN|AND|BECAUSE)\*\*\s+(.*)$")
MD_IMAGE = re.compile(
    r"!\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*(?:<([^>]+)>|([^\s)]+))(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
)
MD_REF_IMAGE = re.compile(r"!\[(?:[^\[\]]|\[[^\]]*\])*\]\[([^\]]+)\]")
MD_REF_DEF = re.compile(r"^\s*\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))", re.M)
HTML_IMG = re.compile(r"<img\b[^>]*\bsrc\s*=\s*(?:\"([^\"]+)\"|'([^']+)')", re.I)
MD_ASSET_LINK = re.compile(
    r"(?<!!)\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*(?:<([^>]+)>|([^\s)]+))(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
)
FENCED_BACKTICK = re.compile(r"```.*?```", re.S)
FENCED_TILDE = re.compile(r"~~~.*?~~~", re.S)
INLINE_CODE = re.compile(r"(`+)([^`]|(?!(?<!`)\1(?!`))`)*?\1")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
FENCE_OPEN = re.compile(r"^\s*(`{3,}|~{3,})")
REQ_SECTION_RE = re.compile(
    r"^(?:Requirements|(?:Appendix\s+[A-Z]\s*[—:–-]\s*)?(?:Normative\s+)?(?:Technical\s+)?Requirements)$",
    re.I,
)


def is_requirements_section(name: str | None) -> bool:
    """True only for normative Requirements sections (never Non-Requirements or Out-of-Scope Requirements)."""
    if not name:
        return False
    low = name.strip().lower()
    if "non-requirements" in low or "out-of-scope" in low:
        return False
    if REQ_SECTION_RE.match(name.strip()):
        return True
    return low == "requirements" or low.endswith(" normative requirements")


def _strip_non_prose(text: str) -> str:
    """Strip HTML comments, backtick/tilde fenced blocks, and inline code spans."""
    s = HTML_COMMENT.sub("", text)
    s = FENCED_BACKTICK.sub("", s)
    s = FENCED_TILDE.sub("", s)
    s = INLINE_CODE.sub("", s)
    return s


def _normalise_local_target(raw: str) -> str | None:
    target = (raw or "").strip()
    if not target or target.startswith(("http://", "https://", "data:", "mailto:", "#")):
        return None
    target = target.split("#", 1)[0].split("?", 1)[0].strip()
    if not target:
        return None
    return urllib.parse.unquote(target)


def parse_meta(line: str) -> dict[str, str]:
    out = {}
    for k, v in META_PAIR.findall(line.strip()):
        out[k.strip().lower().replace(" ", "_")] = v.strip()
    return out


def is_meta_line(line: str) -> bool:
    """True only when a bold-keyed line consists solely of recognized DPF metadata keys (never normative prose)."""
    if not META_LINE.match(line):
        return False
    parsed = parse_meta(line)
    if not parsed:
        return False
    return set(parsed).issubset(KNOWN_META_KEYS)


def split_ids(value: str | None) -> list[str]:
    if not value:
        return []
    return [v.strip() for v in re.split(r"[,\s]+", value) if v.strip()]


@dataclass
class Scenario:
    name: str
    meta: dict = field(default_factory=dict)
    lines: list[str] = field(default_factory=list)
    line_no: int = 0

    @property
    def steps(self) -> list[tuple[str, str]]:
        return [(m.group(1), m.group(2)) for m in (STEP.match(l) for l in self.lines) if m]

    @property
    def keywords(self) -> set[str]:
        return {k for k, _ in self.steps}


@dataclass
class Requirement:
    name: str
    meta: dict = field(default_factory=dict)
    body_lines: list[str] = field(default_factory=list)
    scenarios: list[Scenario] = field(default_factory=list)
    line_no: int = 0

    @property
    def body(self) -> str:
        return "\n".join(self.body_lines).strip()

    @property
    def normative(self) -> bool:
        return bool(NORMATIVE.search(self.body))

    def ids(self, key: str) -> list[str]:
        return split_ids(self.meta.get(key))


@dataclass
class Spec:
    path: Path | None
    title: str = ""
    purpose: str = ""
    purpose_meta: dict = field(default_factory=dict)
    requirements: list[Requirement] = field(default_factory=list)
    sections: dict[str, str] = field(default_factory=dict)
    raw: str = ""

    @property
    def has_purpose(self) -> bool:
        return "Purpose" in self.sections

    @property
    def has_requirements(self) -> bool:
        return any(is_requirements_section(k) for k in self.sections)

    @property
    def image_links(self) -> list[str]:
        """Relative local image paths referenced via Markdown/HTML outside code fences, inline code, and comments."""
        stripped = _strip_non_prose(self.raw)
        refs = {
            m.group(1).strip().lower(): (m.group(2) or m.group(3) or "")
            for m in MD_REF_DEF.finditer(stripped)
        }
        out: list[str] = []
        for g1, g2 in MD_IMAGE.findall(stripped):
            norm = _normalise_local_target(g1 or g2)
            if norm:
                out.append(norm)
        for ref_id in MD_REF_IMAGE.findall(stripped):
            norm = _normalise_local_target(refs.get(ref_id.strip().lower(), ""))
            if norm:
                out.append(norm)
        for g1, g2 in HTML_IMG.findall(stripped):
            norm = _normalise_local_target(g1 or g2)
            if norm:
                out.append(norm)
        return out

    @property
    def asset_links(self) -> list[str]:
        """Relative local companion asset links (`assets/...`) referenced in Markdown outside code/comments."""
        stripped = _strip_non_prose(self.raw)
        out: list[str] = []
        for g1, g2 in MD_ASSET_LINK.findall(stripped):
            norm = _normalise_local_target(g1 or g2)
            if norm and (norm.startswith("assets/") or "/assets/" in norm):
                out.append(norm)
        return out

    def requirement(self, req_id: str, key: str = "id") -> Requirement | None:
        for r in self.requirements:
            if r.meta.get(key) == req_id:
                return r
        return None


def parse_spec(text: str, path: Path | None = None) -> Spec:
    spec = Spec(path=path, raw=text)
    section = None
    section_lines: dict[str, list[str]] = {}
    req: Requirement | None = None
    scen: Scenario | None = None
    in_fence: str | None = None

    for n, line in enumerate(text.splitlines(), 1):
        fm = FENCE_OPEN.match(line)
        if fm:
            marker = fm.group(1)
            if in_fence is None:
                in_fence = marker[0] * len(marker)
            elif marker[0] == in_fence[0] and len(marker) >= len(in_fence):
                in_fence = None
            if section is not None:
                section_lines[section].append(line)
            if is_requirements_section(section) and req is not None:
                (scen.lines if scen is not None else req.body_lines).append(line)
            continue

        if in_fence is not None:
            if section is not None:
                section_lines[section].append(line)
            if is_requirements_section(section) and req is not None:
                (scen.lines if scen is not None else req.body_lines).append(line)
            continue

        if line.startswith("# ") and not spec.title:
            spec.title = line[2:].strip()
            continue
        if line.startswith("## "):
            section = line[3:].strip()
            section_lines.setdefault(section, [])
            req, scen = None, None
            continue
        if section is not None:
            section_lines[section].append(line)

        if is_requirements_section(section):
            if line.startswith("### Requirement:"):
                req = Requirement(name=line.split(":", 1)[1].strip(), line_no=n)
                spec.requirements.append(req)
                scen = None
                continue
            if line.startswith("#### Scenario:") and req is not None:
                scen = Scenario(name=line.split(":", 1)[1].strip(), line_no=n)
                req.scenarios.append(scen)
                continue
            if req is None:
                continue
            if is_meta_line(line):
                meta = parse_meta(line)
                (scen.meta if scen else req.meta).update(meta)
                continue
            if scen is not None:
                scen.lines.append(line)
            else:
                req.body_lines.append(line)
        elif section == "Purpose" and is_meta_line(line):
            spec.purpose_meta.update(parse_meta(line))

    spec.sections = {k: "\n".join(v).strip() for k, v in section_lines.items()}
    purpose = [l for l in section_lines.get("Purpose", []) if not is_meta_line(l)]
    spec.purpose = "\n".join(purpose).strip()
    return spec
