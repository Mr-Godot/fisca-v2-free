"""PII masking and workspace privacy scanning.

All functions here are offline. Findings never carry raw secrets: every
snippet is masked before it leaves this module.
"""

from __future__ import annotations

import html
import os
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from fisca_free.safepath import UnsafePathError, safe_resolve_within

# Unicode dash and space variants are mapped to a plain "-" or " " in a
# length-preserving shadow copy of the text before matching, so masks can be
# spliced back into the original at the same offsets.
_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"
_SPACES = "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u200b\u202f\u3000"
_NORMALIZE = str.maketrans({**{c: "-" for c in _DASHES}, **{c: " " for c in _SPACES}, "_": " "})

# Separators seen between SIN / card digit groups after normalization: space,
# hyphen, dot, slash, bullets and middle dots.
_SEP = "[ \\-./\u2022\u00b7\u2219]"
_SIN_RE = re.compile(rf"(?<![\d.,$])(\d{{3}}){_SEP}{{1,4}}(\d{{3}}){_SEP}{{1,4}}(\d{{3}})(?![\d,]|\.\d)")
# Keyword, optional closing quote, optional "no."/"number"/"#", then a single
# separator run and an optional opening quote. Every quantifier is anchored by
# a literal, so matching stays linear (no nested or adjacent \s* groups).
_KEY_SEP = r"([\"']?(?:[ \t]+(?:no\.?|number|num[eé]ro|#))?(?:[ \t]*[:#=][ \t]*|[ \t]+)?[\"']?)"
_SIN_KEYWORD_RE = re.compile(
    r"(?i)\b(SIN|NAS|S\.I\.N\.?|social[ \t]+insurance[ \t]+(?:number|no\.?)|"
    r"num[eé]ro[ \t]+d['\u2019]assurance[ \t]+sociale)"
    + _KEY_SEP + r"(\d{9})(?!\d)"
)
_CARD_SEP = "[ \\-./]"
_CARD_STRICT_RE = re.compile(
    rf"(?:\d{{4}}({_CARD_SEP})\d{{4}}\1\d{{4}}\1\d{{4}}(?:\1\d{{1,3}})?"
    rf"|\d{{4}}({_CARD_SEP})\d{{6}}\2\d{{4,5}})"
)
_CARD_GROUPED_RE = re.compile(
    rf"(?<![\d])(?:"
    rf"\d{{4}}{_CARD_SEP}{{1,2}}\d{{4}}{_CARD_SEP}{{1,2}}\d{{4}}{_CARD_SEP}{{1,2}}\d{{4}}"
    rf"(?:{_CARD_SEP}{{1,2}}\d{{1,3}})?"  # 4-4-4-4(-3), any mix of separators
    rf"|\d{{4}}{_CARD_SEP}{{1,2}}\d{{6}}{_CARD_SEP}{{1,2}}\d{{4,5}}"  # Amex 4-6-5, Diners 4-6-4
    rf")(?![\d])"
)
_CARD_BARE_RE = re.compile(r"(?<![\d.])\d{13,19}(?![\d]|\.\d)")
_BANK_TRIPLE_RE = re.compile(r"(?<![\d])(\d{5})[ \-](\d{3})[ \-](\d{7,12})(?![\d])")
_BANK_KEYWORD_RE = re.compile(
    r"(?i)\b(account|acct|compte|folio|chequing|checking|savings)"
    + _KEY_SEP + r"(?!\d{4}-\d{2}-\d{2}(?!\d))(\d[\d \-]{5,15}\d)(?![\d])"
)
_PEM_BLOCK_RE = re.compile(
    r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----.*?"
    r"(?:-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|\Z)",
    re.S,
)

_PEM_REDACTED = "[private key block redacted]"

SECRET_RULES: dict[str, re.Pattern[str]] = {
    "private_key": re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    "aws_access_key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b"),
    "slack_token": re.compile(r"\bxox[abposr]-[A-Za-z0-9\-]{10,}\b"),
    "anthropic_key": re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    "openai_key": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}"),
    "stripe_key": re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{16,}\b"),
    "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),
    "generic_secret": re.compile(
        r"(?i)\b(?:api[_\-]?key|secret(?:[_\-]?key)?|access[_\-]?token|auth[_\-]?token|"
        r"client[_\-]?secret|password|passwd|private[_\-]?token)\b\s*[:=]\s*['\"]?"
        r"([A-Za-z0-9_\-./+=]{12,})"
    ),
}

SCAN_EXTENSIONS = {
    ".txt", ".csv", ".tsv", ".json", ".jsonl", ".md", ".markdown", ".log",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ".xml", ".html", ".ofx", ".qif",
}
XLSX_EXTENSIONS = {".xlsx", ".xlsm"}
# Known binary formats that the scanner cannot read: always reported as skipped.
BINARY_EXTENSIONS = {
    ".xls", ".ods", ".numbers", ".pdf", ".doc", ".docx", ".odt", ".pages", ".ppt", ".pptx", ".key",
    ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".tar", ".png", ".jpg", ".jpeg", ".gif",
    ".bmp", ".tif", ".tiff", ".webp", ".heic", ".mp3", ".mp4", ".mov", ".m4a", ".wav", ".sqlite",
    ".db", ".duckdb", ".pyc", ".so", ".dylib", ".dll", ".exe", ".bin", ".dmg", ".iso",
}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache"}
# Operating-system metadata files that never hold user data.
IGNORED_FILES = {".ds_store", "thumbs.db", "desktop.ini", "icon\r"}
MAX_FILE_BYTES = 20 * 1024 * 1024
_SNIFF_BYTES = 8192
_XLSX_MEMBER_RE = re.compile(r"^(?:xl/sharedStrings\.xml|xl/worksheets/[^/]+\.xml|docProps/[^/]+\.xml)$")
_XML_TAG_RE = re.compile(r"<[^>]*>")


def luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or len(digits) < 2:
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _digits(raw: str) -> str:
    return re.sub(r"\D", "", raw)


def _last4(raw: str) -> str:
    return "****" + _digits(raw)[-4:]


def _card_grouped_hit(text: str) -> bool:
    """A grouped card with one consistent separator, or any grouping that passes Luhn."""
    return bool(_CARD_STRICT_RE.fullmatch(text)) or luhn_valid(_digits(text))


def _mask_card_grouped(m: re.Match[str], orig: str) -> str | None:
    return _last4(m.group(0)) if _card_grouped_hit(m.group(0)) else None


def _mask_card_bare(m: re.Match[str], orig: str) -> str | None:
    return _last4(m.group(0)) if luhn_valid(m.group(0)) else None


def _mask_sin(m: re.Match[str], orig: str) -> str:
    return "***-***-" + m.group(3)


def _mask_sin_keyword(m: re.Match[str], orig: str) -> str:
    return orig[m.start(1):m.end(2)] + "***-***-" + m.group(3)[-3:]


def _mask_bank_triple(m: re.Match[str], orig: str) -> str:
    return "*****-***-" + _last4(m.group(3))


def _mask_bank_keyword(m: re.Match[str], orig: str) -> str:
    return orig[m.start(1):m.end(2)] + _last4(m.group(3))


def _normalized(text: str) -> str:
    return text.translate(_NORMALIZE)


def _sub(pattern: re.Pattern[str], repl, text: str) -> str:
    """Match on the normalized shadow of ``text``; splice replacements into the original."""
    shadow = _normalized(text)
    out: list[str] = []
    last = 0
    for m in pattern.finditer(shadow):
        replacement = repl(m, text)
        if replacement is None:
            continue
        out.append(text[last:m.start()])
        out.append(replacement)
        last = m.end()
    if not out:
        return text
    out.append(text[last:])
    return "".join(out)


def mask_sensitive_text(text: str) -> str:
    """Mask SINs, card numbers and bank account numbers in ``text``.

    Cards keep only their last four digits (``****1234``); SINs keep only
    their last three (``***-***-789``). Dates, phone numbers and normal
    dollar amounts are left untouched. Unicode dash and space variants are
    treated like ``-`` and a plain space.
    """
    if not text:
        return text
    out = _sub(_CARD_GROUPED_RE, _mask_card_grouped, text)
    out = _sub(_CARD_BARE_RE, _mask_card_bare, out)
    out = _sub(_BANK_TRIPLE_RE, _mask_bank_triple, out)
    out = _sub(_BANK_KEYWORD_RE, _mask_bank_keyword, out)
    out = _sub(_SIN_KEYWORD_RE, _mask_sin_keyword, out)
    out = _sub(_SIN_RE, _mask_sin, out)
    return out


def _mask_secret_value(value: str) -> str:
    return value[:4] + "****" if len(value) > 8 else "****"


def mask_secrets(text: str) -> str:
    out = _PEM_BLOCK_RE.sub(_PEM_REDACTED, text)
    for rule, pattern in SECRET_RULES.items():
        if rule == "generic_secret":
            out = pattern.sub(lambda m: m.group(0).replace(m.group(1), _mask_secret_value(m.group(1))), out)
        elif rule == "private_key":
            continue  # whole PEM blocks are redacted above
        else:
            out = pattern.sub(lambda m: _mask_secret_value(m.group(0)), out)
    return out


def _mask_terms(text: str, terms: Iterable[str]) -> str:
    out = text
    for term in terms:
        if term:
            out = re.sub(re.escape(term), lambda m: m.group(0)[0] + "***", out, flags=re.IGNORECASE)
    return out


def redact_all(text: str, denylist: Iterable[str] = ()) -> str:
    """Mask every category this module knows about. Safe for logs and errors."""
    return _mask_terms(mask_secrets(mask_sensitive_text(text)), list(denylist))


def contains_sensitive(text: str) -> bool:
    return mask_sensitive_text(text) != text


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    rule: str
    snippet: str


@dataclass(frozen=True)
class SkippedFile:
    file: str
    reason: str


@dataclass
class ScanResult:
    """Outcome of a privacy scan. ``complete`` is False when any file was skipped."""

    findings: list[Finding] = field(default_factory=list)
    skipped: list[SkippedFile] = field(default_factory=list)
    scanned: int = 0

    @property
    def complete(self) -> bool:
        return not self.skipped

    @property
    def clean(self) -> bool:
        return not self.findings and not self.skipped


def scan_text(text: str, denylist: Iterable[str] = (), file_label: str = "<text>") -> list[Finding]:
    terms = [t for t in denylist if t]
    findings: list[Finding] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        rules: list[str] = []
        norm = _normalized(line)
        if _SIN_RE.search(norm) or _SIN_KEYWORD_RE.search(norm):
            rules.append("sin")
        if (any(_card_grouped_hit(m.group(0)) for m in _CARD_GROUPED_RE.finditer(norm))
                or any(luhn_valid(m.group(0)) for m in _CARD_BARE_RE.finditer(norm))):
            rules.append("card_number")
        if _BANK_TRIPLE_RE.search(norm) or _BANK_KEYWORD_RE.search(norm):
            rules.append("bank_account")
        for rule, pattern in SECRET_RULES.items():
            if pattern.search(line):
                rules.append(rule)
        lowered = line.lower()
        if any(t.lower() in lowered for t in terms):
            rules.append("denylist")
        if not rules:
            continue
        snippet = redact_all(line.strip(), terms)
        if "private_key" in rules:
            snippet = "-----BEGIN ... PRIVATE KEY----- (contents not shown)"
        if len(snippet) > 160:
            snippet = snippet[:157] + "..."
        for rule in dict.fromkeys(rules):
            findings.append(Finding(file=file_label, line=lineno, rule=rule, snippet=snippet))
    return findings


def load_denylist(path: str | os.PathLike[str]) -> list[str]:
    terms: list[str] = []
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            term = raw.strip()
            if term and not term.startswith("#"):
                terms.append(term)
    return terms


class _Skip(Exception):
    """Internal: a file could not be scanned."""


def _decode_text(data: bytes, sniff: bool) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise _Skip("invalid UTF-16 text") from exc
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    if sniff and b"\x00" in data[:_SNIFF_BYTES]:
        raise _Skip("binary file (unsupported format)")
    return data.decode("utf-8", errors="replace")


def _xlsx_text(path: Path) -> list[tuple[str, str]]:
    """Return (member, text) pairs for the cell text and properties of a workbook.

    The total decompressed size is capped at ``MAX_FILE_BYTES`` (zip bomb
    guard). XML tags become line breaks so adjacent cells never merge into
    one number.
    """
    out: list[tuple[str, str]] = []
    budget = MAX_FILE_BYTES
    try:
        with zipfile.ZipFile(path) as zf:
            members = [i for i in zf.infolist() if _XLSX_MEMBER_RE.match(i.filename)]
            if sum(i.file_size for i in members) > MAX_FILE_BYTES:
                raise _Skip("workbook content larger than 20 MB")
            for info in members:
                with zf.open(info) as fh:
                    data = fh.read(budget + 1)
                budget -= len(data)
                if budget < 0:
                    raise _Skip("workbook content larger than 20 MB")
                xml = data.decode("utf-8", errors="replace")
                out.append((info.filename, html.unescape(_XML_TAG_RE.sub("\n", xml))))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError) as exc:
        raise _Skip("not a readable .xlsx workbook") from exc
    return out


def _scan_file(path: Path, label: str, terms: list[str], result: ScanResult) -> None:
    suffix = path.suffix.lower()
    if suffix in BINARY_EXTENSIONS:
        raise _Skip("binary file (unsupported format)")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise _Skip("larger than 20 MB")
    if suffix in XLSX_EXTENSIONS:
        for member, text in _xlsx_text(path):
            result.findings.extend(scan_text(text, terms, file_label=f"{label}:{member}"))
        result.scanned += 1
        return
    with path.open("rb") as fh:
        data = fh.read(MAX_FILE_BYTES + 1)
    text = _decode_text(data, sniff=suffix not in SCAN_EXTENSIONS)
    result.findings.extend(scan_text(text, terms, file_label=label))
    result.scanned += 1


def _scan_root(root: str | os.PathLike[str], terms: list[str], result: ScanResult, prefix: str) -> None:
    root_path = Path(root).expanduser().resolve()
    if not root_path.exists():
        raise FileNotFoundError("scan path does not exist")
    base = root_path.parent if root_path.is_file() else root_path

    def label_of(path: Path) -> str:
        rel = path.relative_to(base).as_posix()
        return f"{prefix}/{rel}" if prefix and not root_path.is_file() else (prefix or rel)

    if root_path.is_file():
        candidates: Iterable[Path] = [root_path]
    else:
        candidates = _walk(root_path, result, label_of)
    for path in candidates:
        label = label_of(path)
        try:
            resolved = safe_resolve_within(base, path)
        except UnsafePathError:
            result.skipped.append(SkippedFile(label, "symlink points outside the scanned folder"))
            continue
        try:
            _scan_file(resolved, label, terms, result)
        except _Skip as exc:
            result.skipped.append(SkippedFile(label, str(exc)))
        except OSError:
            result.skipped.append(SkippedFile(label, "unreadable file"))


def _walk(root: Path, result: ScanResult, label_of) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(dirpath)
        for d in sorted(dirnames):
            if d not in SKIP_DIRS and (here / d).is_symlink():
                result.skipped.append(SkippedFile(label_of(here / d), "symlinked folder not followed"))
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not (here / d).is_symlink())
        for name in sorted(filenames):
            if name.lower() in IGNORED_FILES:
                continue
            yield here / name


def scan_paths(paths: Iterable[str | os.PathLike[str]], denylist: Iterable[str] = ()) -> ScanResult:
    """Scan files and folders for PII and secrets.

    Text files (UTF-8, or UTF-16 with a BOM) and ``.xlsx`` cell text are
    scanned. Binary files, files over 20 MB, unreadable files and symlinks
    escaping a scanned folder are reported in ``skipped``; a scan with any
    skipped file is not complete. Findings never include raw values.
    """
    items = [os.fspath(p) for p in paths]
    terms = [t for t in denylist if t]
    result = ScanResult()
    for item in items:
        prefix = Path(item).as_posix().rstrip("/") if len(items) > 1 else ""
        _scan_root(item, terms, result, prefix)
    return result


def scan_directory(root: str | os.PathLike[str], denylist: Iterable[str] = ()) -> list[Finding]:
    """Scan ``root`` and return masked findings only.

    Prefer :func:`scan_paths`, which also reports skipped files.
    """
    return scan_paths([root], denylist).findings
