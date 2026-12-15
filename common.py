"""Shared helpers for the peer matching prototype.

One module, per the build instructions. Stage scripts import from here.
Configuration that every stage shares sits in the constants below.
"""
from __future__ import annotations

import ast
import io
import logging
import re
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

# --------------------------------------------------------------------------- config
ASOF = "2026Q3"            # latest quarter in RIS at build time
VARSET_ID = "v1"           # names every output folder; bump on any mapping change
SEED = 20261215

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config"
DOCS = ROOT / "docs"
DATA_RAW = ROOT / "data" / "raw" / "ris"          # CSV zips, never committed
DATA_LABELS = ROOT / "data" / "raw" / "labels"    # label sources, never committed
DATA_INTERIM = ROOT / "data" / "interim"
MAP_FILE = CONFIG / "business_model_map.csv"

RIS_CSV_URL = "https://www.fdic.gov/foia/ris/risdata/csv/"
RIS_SAS_URL = "https://www.fdic.gov/foia/ris/risdata/sas/"
RIS_ZIPS = ["ris1603-ris2312-csv.zip", "ris2403-ris2609-csv.zip"]   # 2016Q1-2026Q3
RIS_SAS_LABEL_ZIP = "ris2403-ris2609-sas.zip"                        # labels only
API_DICT_URL = "https://api.fdic.gov/banks/docs/risview_properties.yaml"
API_AFR_URL = "https://api.fdic.gov/banks/docs/All%20Financial%20Reports.xlsx"
API_FIN_URL = "https://api.fdic.gov/banks/financials"

RIS_FILES = ["FTS", "CDI", "RAT", "STRU"]      # MERG is not needed
FILE_PRIORITY = {f: i for i, f in enumerate(RIS_FILES)}
FORMS = ["031", "041", "051"]                  # form 002 (insured branches) is excluded
MAP_COLUMNS = ["line_id", "block", "family", "form", "valid_from", "valid_to",
               "formula", "rollup_to", "confidence", "note"]
BLOCK_TOTAL = {"asset": "ASSET", "funding": "ASSET", "revenue": "NIM + NONII"}
BLOCK_RESIDUAL = {"asset": "a_other", "funding": "f_other", "revenue": "r_other"}

# Size classes by total assets ($000). Starting value; five classes as in the review panel.
SIZE_EDGES = [0, 100_000, 1_000_000, 10_000_000, 100_000_000, np.inf]
SIZE_LABELS = ["<100M", "100M-1B", "1B-10B", "10B-100B", ">=100B"]

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("peer").info


def out_dir(stage: str) -> Path:
    """Output folder named by as-of date and variable-set ID."""
    p = ROOT / "outputs" / f"{ASOF}_{VARSET_ID}" / stage
    p.mkdir(parents=True, exist_ok=True)
    return p


# --------------------------------------------------------------------------- quarters
def tag_to_quarter(tag: str) -> str:
    """'2609' -> '2026Q3'. RIS tags are YYMM; this build only handles 2000+."""
    return f"20{tag[:2]}Q{int(tag[2:]) // 3}"


def quarter_to_tag(q: str) -> str:
    return f"{q[2:4]}{int(q[5]) * 3:02d}"


def quarter_index(q: str) -> int:
    return int(q[:4]) * 4 + int(q[5]) - 1


# --------------------------------------------------------------------------- download
def download(url: str, dest: Path, tries: int = 4) -> Path:
    """Download with resume and backoff. Skips a file that is already complete."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(tries):
        try:
            head = requests.head(url, allow_redirects=True, timeout=60)
            head.raise_for_status()
            size = int(head.headers.get("Content-Length", 0))
            have = dest.stat().st_size if dest.exists() else 0
            if size and have == size:
                return dest
            headers = {"Range": f"bytes={have}-"} if 0 < have < size else {}
            with requests.get(head.url, headers=headers, stream=True, timeout=300) as r:
                r.raise_for_status()
                with open(dest, "ab" if headers else "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
            if not size or dest.stat().st_size == size:
                log(f"downloaded {dest.name}: {dest.stat().st_size / 1e6:.0f} MB")
                return dest
        except requests.RequestException as e:
            log(f"download retry {attempt + 1} for {dest.name}: {e}")
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError(f"could not download {url}")


class _HttpFile(io.RawIOBase):
    """Seekable read-only view of a remote file through HTTP range requests."""

    def __init__(self, url: str):
        self._s = requests.Session()
        r = self._s.head(url, allow_redirects=True, timeout=60)
        r.raise_for_status()
        self._url, self._size, self._pos = r.url, int(r.headers["Content-Length"]), 0

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self._pos

    def seek(self, off, whence=0):
        self._pos = off if whence == 0 else (self._pos + off if whence == 1 else self._size + off)
        return self._pos

    def readinto(self, b):
        if self._pos >= self._size or len(b) == 0:
            return 0
        end = min(self._pos + len(b), self._size) - 1
        r = self._s.get(self._url, headers={"Range": f"bytes={self._pos}-{end}"}, timeout=300)
        r.raise_for_status()
        b[:len(r.content)] = r.content
        self._pos += len(r.content)
        return len(r.content)


def fetch_zip_members(url: str, wanted: list[str], dest: Path) -> list[Path]:
    """Pull a few members out of a remote zip without downloading the whole archive."""
    dest.mkdir(parents=True, exist_ok=True)
    paths = [dest / Path(m).name for m in wanted]
    if all(p.exists() for p in paths):
        return paths
    with zipfile.ZipFile(io.BufferedReader(_HttpFile(url), buffer_size=8 << 20)) as z:
        names = {n.lower(): n for n in z.namelist()}
        for m, p in zip(wanted, paths):
            if not p.exists():
                p.write_bytes(z.read(names[m.lower()]))
                log(f"fetched {m}: {p.stat().st_size / 1e6:.1f} MB")
    return paths


# --------------------------------------------------------------------------- RIS reading
def ris_members() -> pd.DataFrame:
    """One row per (quarter, file) with the zip and member that holds it."""
    rows = []
    for zname in RIS_ZIPS:
        with zipfile.ZipFile(DATA_RAW / zname) as z:
            for n in z.namelist():
                m = re.fullmatch(r"ris(\d{4})/([A-Z]+)(\d{4})\.CSV", n)
                if m and m.group(2) in RIS_FILES:
                    rows.append((tag_to_quarter(m.group(1)), m.group(2), zname, n))
    df = pd.DataFrame(rows, columns=["quarter", "file", "zip", "member"])
    return df.sort_values(["quarter", "file"], key=lambda s: s.map(FILE_PRIORITY) if s.name == "file" else s
                          ).reset_index(drop=True)


def read_header(zname: str, member: str) -> list[str]:
    with zipfile.ZipFile(DATA_RAW / zname) as z, z.open(member) as fh:
        return fh.readline().decode("latin-1").strip().split(",")


def read_member(zname: str, member: str, usecols: list[str] | None = None) -> pd.DataFrame:
    """Read one RIS CSV as strings. Nothing is coerced here."""
    with zipfile.ZipFile(DATA_RAW / zname) as z, z.open(member) as fh:
        return pd.read_csv(fh, dtype=str, encoding="latin-1", usecols=usecols,
                           keep_default_na=False, na_values=[""])


def to_num(s: pd.Series) -> pd.Series:
    """Parse RIS numbers ('405,034,000'). Blank stays missing; it is never turned into zero."""
    return pd.to_numeric(s.str.replace(",", "", regex=False), errors="coerce")


def size_class(assets: pd.Series) -> pd.Series:
    return pd.cut(assets, SIZE_EDGES, labels=SIZE_LABELS, right=False)


# --------------------------------------------------------------------------- formulas
_NAME = re.compile(r"\b[A-Z][A-Z0-9_]*\b")
_FUNCS = {"nz", "where"}
_BIN = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide}
_CMP = {ast.GtE: np.greater_equal, ast.Gt: np.greater, ast.LtE: np.less_equal, ast.Lt: np.less}


def formula_fields(formula: str) -> list[str]:
    """RIS variable names used in a formula."""
    if not isinstance(formula, str):
        return []
    return [n for n in dict.fromkeys(_NAME.findall(formula)) if n != "NA"]


def eval_formula(df: pd.DataFrame, formula: str, allow_nz: bool = False) -> pd.Series:
    """Evaluate arithmetic over RIS columns with strict missing-value handling.

    Missing propagates: if any input is blank the result is blank. Supported: + - * /,
    parentheses, numbers, comparisons, where(cond, a, b), NA, and nz(x) (blank -> 0).
    nz() is refused unless allow_nz is set; the mapping file may not use it, so a blank
    can never become a zero by accident. Structural zeros are written as form-specific rows.
    """
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id == "NA":
                return np.nan
            if node.id not in df.columns:
                raise KeyError(f"unknown field {node.id!r} in formula {formula!r}")
            return df[node.id].astype(float)
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            return _BIN[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _CMP:
            return _CMP[type(node.ops[0])](ev(node.left), ev(node.comparators[0]))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
            args = [ev(a) for a in node.args]
            if node.func.id == "nz":
                if not allow_nz:
                    raise ValueError(f"nz() is not allowed here: {formula!r}")
                return args[0].fillna(0.0) if isinstance(args[0], pd.Series) else args[0]
            cond, a, b = args
            out = pd.Series(np.where(cond, a, b), index=df.index, dtype=float)
            return out
        raise ValueError(f"unsupported expression in formula {formula!r}")

    res = ev(ast.parse(formula.strip(), mode="eval"))
    if not isinstance(res, pd.Series):
        res = pd.Series(float(res), index=df.index)
    return res.astype(float)


# --------------------------------------------------------------------------- mapping
def load_map(path: Path = MAP_FILE) -> pd.DataFrame:
    m = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in MAP_COLUMNS if c not in m.columns]
    if missing:
        raise ValueError(f"mapping file lacks columns {missing}")
    m["form"] = m["form"].str.zfill(3)
    return m[MAP_COLUMNS]


def map_rows_for(m: pd.DataFrame, form: str, quarter: str) -> pd.DataFrame:
    """Mapping rows that apply to one form and quarter (at most one per line)."""
    qi = quarter_index(quarter)
    lo = m["valid_from"].map(lambda q: quarter_index(q) if q else -1)
    hi = m["valid_to"].map(lambda q: quarter_index(q) if q else 10 ** 9)
    r = m[(m["form"] == form) & (lo <= qi) & (hi >= qi)]
    if r["line_id"].duplicated().any():
        dup = r.loc[r["line_id"].duplicated(), "line_id"].tolist()
        raise ValueError(f"overlapping mapping rows for form {form} {quarter}: {dup}")
    return r


def build_lines(panel: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    """Evaluate the mapping. Returns long rows: cert, quarter, line_id, block, family,
    amount, total, status.

    status is 'reported' (a value, non-zero), 'zero' (a reported zero), 'rolled_up'
    (cannot be built; the amount sits in rollup_to and is NOT set to zero) or 'residual'.
    A '*_unsplit' line holds its family total in `formula`; its amount is that total less
    the family lines that could be built. Each block's residual line is the block total
    less every other line.
    """
    out = []
    for (form, quarter), g in panel.groupby(["form", "quarter"], sort=True):
        rows = map_rows_for(m, form, quarter)
        if rows.empty:
            continue
        base = g[["cert", "quarter"]].reset_index(drop=True)
        gi = g.reset_index(drop=True)
        for block, total_formula in BLOCK_TOTAL.items():
            br = rows[rows["block"] == block]
            if block == "indicator" or br.empty:
                continue
            total = eval_formula(gi, total_formula)
            resid_id = BLOCK_RESIDUAL[block]
            built, unsplit_rows = {}, []
            for r in br.itertuples():
                if r.line_id == resid_id:
                    continue
                if r.line_id.endswith("_unsplit"):
                    unsplit_rows.append(r)
                    continue
                built[r.line_id] = (r, eval_formula(gi, r.formula) if r.formula
                                    else pd.Series(np.nan, index=gi.index))
            fam_built = {}
            for lid, (r, amt) in built.items():
                fam_built.setdefault(r.family, []).append(amt.fillna(0.0))
            for r in unsplit_rows:
                fam_total = eval_formula(gi, r.formula)
                parts = fam_built.get(r.family, [])
                built[r.line_id] = (r, fam_total - sum(parts) if parts else fam_total)
            used = sum(a.fillna(0.0) for _, a in built.values()) if built else 0.0
            frames = []
            for lid, (r, amt) in built.items():
                status = np.where(amt.isna(), "rolled_up", np.where(amt == 0, "zero", "reported"))
                frames.append(base.assign(line_id=lid, block=block, family=r.family,
                                          amount=amt.values, total=total.values, status=status))
            frames.append(base.assign(line_id=resid_id, block=block, family="Other" if block == "asset" else "",
                                      amount=(total - used).values, total=total.values, status="residual"))
            out.extend(frames)
        ir = rows[rows["block"] == "indicator"]
        for r in ir.itertuples():
            amt = eval_formula(gi, r.formula) if r.formula else pd.Series(np.nan, index=gi.index)
            amt = amt.replace([np.inf, -np.inf], np.nan)
            status = np.where(amt.isna(), "rolled_up", np.where(amt == 0, "zero", "reported"))
            out.append(base.assign(line_id=r.line_id, block="indicator", family="",
                                   amount=amt.values, total=np.nan, status=status))
    lines = pd.concat(out, ignore_index=True)
    lines["form"] = lines.merge(panel[["cert", "quarter", "form"]], on=["cert", "quarter"], how="left")["form"].values
    return lines
