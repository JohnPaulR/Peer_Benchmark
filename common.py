"""Shared helpers for the peer matching prototype.

One module, per the build instructions. Stage scripts import from here.
Configuration that every stage shares sits in the constants below.
"""
from __future__ import annotations

import ast
import html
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
VARSET_ID = "v2"           # names every output folder; bump on any mapping change
SEED = 20261215

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config"
DOCS = ROOT / "docs"
DATA_RAW = ROOT / "data" / "raw" / "ris"          # CSV zips, never committed
DATA_LABELS = ROOT / "data" / "raw" / "labels"    # label sources, never committed
DATA_FFIEC = ROOT / "data" / "raw" / "ffiec"     # FFIEC bulk Call Report zips, never committed
DATA_INTERIM = ROOT / "data" / "interim"
MAP_FILE = CONFIG / "business_model_map.csv"
CLASS_FILE = CONFIG / "specialty_classes.csv"
PANEL_FILE = DATA_INTERIM / "ris_panel.parquet"

RIS_CSV_URL = "https://www.fdic.gov/foia/ris/risdata/csv/"
RIS_SAS_URL = "https://www.fdic.gov/foia/ris/risdata/sas/"
RIS_ZIPS = ["ris1603-ris2312-csv.zip", "ris2403-ris2609-csv.zip"]   # 2016Q1-2026Q3
RIS_SAS_LABEL_ZIP = "ris2403-ris2609-sas.zip"                        # labels only
API_DICT_URL = "https://api.fdic.gov/banks/docs/risview_properties.yaml"
API_AFR_URL = "https://api.fdic.gov/banks/docs/All%20Financial%20Reports.xlsx"
API_FIN_URL = "https://api.fdic.gov/banks/financials"
FFIEC_URL = "https://cdr.ffiec.gov/public/PWS/DownloadBulkData.aspx"
# Call Report items RIS does not carry, by schedule. RC-O item 10: banker's bank certification
# (K656), banker's bank deduction (K657) and deduction limit (K658).
FFIEC_ITEMS = {"RCO": ["K656", "K657", "K658"]}

RIS_FILES = ["FTS", "CDI", "RAT", "STRU"]      # MERG is not needed
FILE_PRIORITY = {f: i for i, f in enumerate(RIS_FILES)}
FORMS = ["031", "041", "051"]                  # form 002 (insured branches) is excluded
MAP_COLUMNS = ["line_id", "block", "family", "form", "valid_from", "valid_to",
               "formula", "rollup_to", "agg", "confidence", "note", "label", "scale"]
SCALES = ["", "log"]                           # how a variable is compared: as it is, or as log(1 + x)
COMPOSITION_BLOCKS = ["asset", "funding", "revenue"]
VALUE_BLOCKS = ["indicator", "flag"]           # single values, not shares of a total
# Line IDs with a fixed role. Their formulas (the denominators) live in the mapping file.
BLOCK_TOTAL_ID = {"asset": "a_total", "funding": "f_total", "revenue": "r_total"}
BLOCK_RESIDUAL = {"asset": "a_other", "funding": "f_other", "revenue": "r_other"}
# Averaging rules a mapping row may name in `agg`:
#   mean4     mean of the last four quarter-end values
#   ttm       trailing four quarters of year-to-date income, floored at zero, as shares
#   december  the value at the December quarter-end inside the four-quarter window
#   last      the value at the as-of quarter
AGG_RULES = {"mean4", "ttm", "december", "last"}
TEXT_FIELDS = {"CALLFORM", "SPECGRP", "MUTUAL", "SUBCHAPS", "BKCLASS", "TRUSTPWR", "ACTIVE", "NAMEFULL",
               "STALP", "CB", "TRACT", "TREXER", "TRPOWER", "DEPUNIF", "REPDTE"}

NET_INTEREST_LINE = "r_nii"                    # never a fee line
OTHER_FAMILY = "Other"                         # never a main family

# Matching parameters. Starting values from the build instructions; results are reported as they
# come out and no value is tuned to pass a threshold. Sensitivity runs pass a changed copy.
PARAMS = {
    "MAIN_COVERAGE": 0.60,      # combined asset share the main families must reach
    "MAIN_MAX": 3,              # most main families per bank
    "MAIN_MIN": 0.10,           # smallest asset share for a second or third main family
    "SPECIALIST_SHARE": 0.50,   # top-family share that makes a bank a specialist
    "LINE_DOMINANCE": 0.60,     # share of the top family that makes one line dominant
    "FEE_SHARE": 0.40,          # revenue share that makes a bank a fee-based specialist
    "GATE_RATIO": 0.50,         # candidate share required, as a multiple of the target's share
    "BAND_STEPS": [(0.5, 1.5), (0.33, 3.0), (0.2, 5.0), None],   # size bands, x target assets; None = no limit
    "MIN_PEERS": 10,            # a specialist widens its band while fewer qualify
}

# Break detection (coverage report): a jump between adjacent quarters in a line's industry share.
BREAK_REL = 0.15               # quarter-on-quarter change in industry share that flags a break
BREAK_Z = 5.0                  # ... and robust z-score of that change
BREAK_REPORTERS = 0.05         # change in share of banks reporting non-zero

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


def index_to_quarter(i: int) -> str:
    return f"{i // 4}Q{i % 4 + 1}"


def quarter_shift(q: str, n: int) -> str:
    return index_to_quarter(quarter_index(q) + n)


def quarter_end(q: str) -> str:
    """'2026Q3' -> '09/30/2026', the form FFIEC uses."""
    return {"1": "03/31", "2": "06/30", "3": "09/30", "4": "12/31"}[q[5]] + "/" + q[:4]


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
_CMP = {ast.GtE: np.greater_equal, ast.Gt: np.greater, ast.LtE: np.less_equal, ast.Lt: np.less,
        ast.Eq: np.equal}


def formula_fields(formula: str) -> list[str]:
    """RIS variable names used in a formula."""
    if not isinstance(formula, str):
        return []
    return [n for n in dict.fromkeys(_NAME.findall(formula)) if n != "NA"]


def eval_formula(df: pd.DataFrame, formula: str, allow_nz: bool = False) -> pd.Series:
    """Evaluate arithmetic over columns with strict missing-value handling.

    Missing propagates: if any input is blank the result is blank. Supported: + - * /,
    parentheses, numbers, comparisons (> >= < <= ==), & and |, where(cond, a, b), NA, and
    nz(x) (blank -> 0). A comparison on a blank is blank, not false. & and | follow
    three-valued logic (false & blank is false; true | blank is true). nz() is refused unless
    allow_nz is set; the mapping file may not use it, so a blank can never become a zero by
    accident. Structural zeros are written as form-specific rows.
    """
    def ser(x):
        return x if isinstance(x, pd.Series) else pd.Series(float(x), index=df.index)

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
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitAnd, ast.BitOr)):
            a, b = ser(ev(node.left)), ser(ev(node.right))
            unknown = a.isna() | b.isna()
            if isinstance(node.op, ast.BitAnd):
                decided = (a == 0) | (b == 0)                 # false wins over blank
                out = ((a != 0) & (b != 0)).astype(float).mask(decided, 0.0)
            else:
                decided = (a.notna() & (a != 0)) | (b.notna() & (b != 0))   # true wins over blank
                out = decided.astype(float)
            return out.mask(unknown & ~decided)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _CMP:
            a, b = ser(ev(node.left)), ser(ev(node.comparators[0]))
            return pd.Series(_CMP[type(node.ops[0])](a, b), index=df.index).astype(float).mask(a.isna() | b.isna())
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
            args = [ev(a) for a in node.args]
            if node.func.id == "nz":
                if not allow_nz:
                    raise ValueError(f"nz() is not allowed here: {formula!r}")
                return args[0].fillna(0.0) if isinstance(args[0], pd.Series) else args[0]
            cond, a, b = ser(args[0]), ser(args[1]), ser(args[2])
            return pd.Series(np.where(cond == 1, a, b), index=df.index, dtype=float).mask(cond.isna())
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
    totals = m["line_id"].isin(BLOCK_TOTAL_ID.values())
    bad = m[~totals & ~m["agg"].isin(AGG_RULES)]
    if len(bad):
        raise ValueError(f"mapping rows without a valid agg rule: {sorted(set(bad['line_id']))}")
    bad = m[~m["scale"].isin(SCALES)]
    if len(bad):
        raise ValueError(f"mapping rows with an unknown scale: {sorted(set(bad['line_id']))}")
    per_line = m.groupby("line_id")[["label", "scale"]].nunique()
    if (per_line > 1).any().any() or (m["label"] == "").any():
        raise ValueError("every line needs one label and one scale, the same on every form")
    return m[MAP_COLUMNS]


def line_labels(m: pd.DataFrame | None = None) -> pd.Series:
    """Report name of each line, from the mapping file."""
    m = load_map() if m is None else m
    return m.drop_duplicates("line_id").set_index("line_id")["label"]


def line_scales(m: pd.DataFrame | None = None) -> pd.Series:
    """Comparison scale of each line ('' or 'log'), from the mapping file."""
    m = load_map() if m is None else m
    return m.drop_duplicates("line_id").set_index("line_id")["scale"]


def on_scale(values: pd.Series, scale: str) -> pd.Series:
    """A variable on its comparison scale: unchanged, or log(1 + x) where the mapping says 'log'.
    Ratios that run to hundreds of times assets are compared this way. Blank stays blank."""
    if scale not in SCALES:
        raise ValueError(f"unknown scale {scale!r}")
    return np.log1p(values.clip(lower=0)) if scale == "log" else values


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
    """Evaluate the mapping at each quarter-end. Returns long rows: cert, quarter, line_id,
    block, family, agg, rollup_to, amount, total, status, form.

    status is 'reported' (a value, non-zero), 'zero' (a reported zero), 'rolled_up' (cannot be
    built; the amount sits in rollup_to and is NOT set to zero), 'residual', or 'missing' (an
    indicator or flag with no value). A '*_unsplit' line holds its family total in `formula`;
    its amount is that total less the family lines that could be built. Each block's total
    comes from its '*_total' row; its residual line is that total less every other line.
    Revenue amounts are year-to-date, as reported.
    """
    out = []
    for (form, quarter), g in panel.groupby(["form", "quarter"], sort=True):
        rows = map_rows_for(m, form, quarter)
        if rows.empty:
            continue
        gi = g.reset_index(drop=True)
        base = gi[["cert", "quarter"]]
        for block in COMPOSITION_BLOCKS:
            br = rows[rows["block"] == block]
            if br.empty:
                continue
            total_id, resid_id = BLOCK_TOTAL_ID[block], BLOCK_RESIDUAL[block]
            byid = {r.line_id: r for r in br.itertuples()}
            if total_id not in byid or resid_id not in byid:
                raise ValueError(f"form {form} {quarter}: block {block} needs rows {total_id} and {resid_id}")
            total = eval_formula(gi, byid[total_id].formula)
            built, unsplit_rows = {}, []
            for r in br.itertuples():
                if r.line_id in (total_id, resid_id):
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
            for lid, (r, amt) in built.items():
                status = np.where(amt.isna(), "rolled_up", np.where(amt == 0, "zero", "reported"))
                out.append(base.assign(line_id=lid, block=block, family=r.family, agg=r.agg, rollup_to=r.rollup_to,
                                       amount=amt.values, total=total.values, status=status))
            rr = byid[resid_id]
            out.append(base.assign(line_id=resid_id, block=block, family=rr.family, agg=rr.agg, rollup_to="",
                                   amount=(total - used).values, total=total.values, status="residual"))
        for r in rows[rows["block"].isin(VALUE_BLOCKS)].itertuples():
            amt = eval_formula(gi, r.formula) if r.formula else pd.Series(np.nan, index=gi.index)
            amt = amt.replace([np.inf, -np.inf], np.nan)
            status = np.where(amt.isna(), "missing", np.where(amt == 0, "zero", "reported"))
            out.append(base.assign(line_id=r.line_id, block=r.block, family="", agg=r.agg, rollup_to="",
                                   amount=amt.values, total=np.nan, status=status))
    lines = pd.concat(out, ignore_index=True)
    lines["form"] = lines.merge(panel[["cert", "quarter", "form"]], on=["cert", "quarter"], how="left")["form"].values
    return lines


# --------------------------------------------------------------------------- panel
def needed_fields() -> set[str]:
    """RIS fields every stage needs: Stage 0 candidates, identity inputs, the mapping file and
    the specialty-class rules. One set, so every stage shares one cached panel."""
    read = lambda name: pd.read_csv(CONFIG / name, dtype=str, keep_default_na=False)
    fields = set(read("stage0_candidates.csv")["field"]) | {"REPDTE"}
    ident = read("stage0_identities.csv")
    for col in ["lhs", "rhs"]:
        fields |= {f for s in ident[col] for f in formula_fields(s)}
    fields |= {f for s in load_map()["formula"] for f in formula_fields(s)}
    ffiec = {i for items in FFIEC_ITEMS.values() for i in items}
    for s in load_classes()["rule"]:
        fields |= {f.removesuffix("_TTM") for f in formula_fields(s)} - ffiec
    return fields


def get_ris():
    for z in RIS_ZIPS:
        download(RIS_CSV_URL + z, DATA_RAW / z)


def build_panel(members: pd.DataFrame, fields: set[str]) -> pd.DataFrame:
    """One row per bank and quarter with the fields asked for. Blank stays missing."""
    if PANEL_FILE.exists():
        p = pd.read_parquet(PANEL_FILE)
        if fields <= set(p.columns) and set(p["quarter"]) == set(members["quarter"]):
            log(f"panel: reused {PANEL_FILE.name}, {len(p)} rows")
            return p
    parts = []
    for q, g in members.groupby("quarter"):
        dfq, have = None, set()
        for r in g.sort_values("file", key=lambda s: s.map(FILE_PRIORITY)).itertuples():
            cols = [x for x in read_header(r.zip, r.member) if x in fields and x not in have]
            d = read_member(r.zip, r.member, usecols=["CERT"] + cols)
            d["cert"] = d.pop("CERT").astype(int)            # STRU pads CERT with zeros
            if d["cert"].duplicated().any():
                raise ValueError(f"duplicate CERT in {r.member}")
            have |= set(cols)
            dfq = d if dfq is None else dfq.merge(d, on="cert", how="left")
        dfq["quarter"] = q
        parts.append(dfq)
        log(f"panel {q}: {len(dfq)} rows")
    p = pd.concat(parts, ignore_index=True)
    absent = fields - set(p.columns)
    if absent:
        raise ValueError(f"fields not in RIS: {sorted(absent)}")
    unparsed, num = {}, {}
    for col in [x for x in p.columns if x not in TEXT_FIELDS | {"cert", "quarter"}]:
        num[col] = to_num(p[col])
        bad = int((num[col].isna() & p[col].notna()).sum())
        if bad:
            unparsed[col] = bad
    p = pd.concat([p[[x for x in p.columns if x not in num]], pd.DataFrame(num)], axis=1)
    if unparsed:
        raise ValueError(f"non-blank values that are not numbers: {unparsed}")
    p["form"] = p["CALLFORM"].str[-3:]
    DATA_INTERIM.mkdir(parents=True, exist_ok=True)
    p.to_parquet(PANEL_FILE, index=False)
    log(f"panel: wrote {len(p)} rows x {p.shape[1]} cols")
    return p


def universe(p: pd.DataFrame) -> pd.DataFrame:
    """Banks in scope: Call Report forms 031, 041 and 051 with positive assets. Form 002
    (insured branches of foreign banks) is excluded."""
    n0 = len(p)
    forms = p["form"].value_counts(dropna=False).to_dict()
    p = p[p["form"].isin(FORMS)]
    n1 = len(p)
    p = p[p["ASSET"] > 0].copy()
    log(f"universe: {n0} rows; forms {forms}; kept {n1} on forms {FORMS}; {len(p)} with assets > 0")
    if p.duplicated(["cert", "quarter"]).any():
        raise ValueError("panel is not unique on cert x quarter")
    p["year"] = p["quarter"].str[:4]
    p["cal_q"] = p["quarter"].str[-2:]
    p["size_class"] = size_class(p["ASSET"])
    return p


def quarterly_flows(d: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Year-to-date amounts -> quarterly flows, bank by bank.

    `d` has cert, quarter and the year-to-date columns. Q1 is its own flow. Any other quarter is
    this quarter less the previous one, and is blank when the bank's previous quarter is absent.
    Returns the frame sorted by cert and quarter with the columns replaced by flows.
    """
    d = d.sort_values(["cert", "quarter"]).reset_index(drop=True)
    qi = d["quarter"].map(quarter_index)
    consecutive = (d["cert"] == d["cert"].shift(1)) & (qi - qi.shift(1) == 1)
    is_q1 = d["quarter"].str.endswith("Q1")
    ytd = d[cols].to_numpy(dtype=float)
    prev = np.vstack([np.full((1, len(cols)), np.nan), ytd[:-1]])
    flow = np.where(consecutive.to_numpy()[:, None], ytd - prev, np.nan)
    d[cols] = np.where(is_q1.to_numpy()[:, None], ytd, flow)
    return d


# --------------------------------------------------------------------------- FFIEC bulk
def fetch_ffiec_bulk(quarter: str, tries: int = 4) -> Path:
    """Download one quarter of the FFIEC bulk Call Report data (all schedules, tab-delimited).

    The site has no direct file link; the download is a form post.
    """
    dest = DATA_FFIEC / f"ffiec_call_{quarter}.zip"
    if dest.exists() and zipfile.is_zipfile(dest):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    pre = "ctl00$MainContentHolder$"
    hidden = lambda h: {k: html.unescape(v) for k, v in
                        re.findall(r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"', h)}
    for attempt in range(tries):
        try:
            s = requests.Session()
            s.headers["User-Agent"] = "Mozilla/5.0"
            page = s.get(FFIEC_URL, timeout=60)
            page.raise_for_status()
            form = hidden(page.text) | {"__EVENTTARGET": pre + "ListBox1", pre + "ListBox1": "ReportingSeriesSinglePeriod",
                                        pre + "FormatType": "TSVRadioButton"}
            page = s.post(FFIEC_URL, data=form, timeout=60)
            page.raise_for_status()
            dates = dict((label.strip(), value) for value, label in
                         re.findall(r'<option[^>]*value="(\d+)"[^>]*>(\d\d/\d\d/\d{4})', page.text))
            if quarter_end(quarter) not in dates:
                raise RuntimeError(f"FFIEC bulk data has no period {quarter_end(quarter)}")
            form = hidden(page.text) | {pre + "ListBox1": "ReportingSeriesSinglePeriod",
                                        pre + "DatesDropDownList": dates[quarter_end(quarter)],
                                        pre + "FormatType": "TSVRadioButton", pre + "TabStrip1$Download_0": "Download"}
            r = s.post(FFIEC_URL, data=form, timeout=600)
            r.raise_for_status()
            if not zipfile.is_zipfile(io.BytesIO(r.content)):
                raise requests.RequestException("response is not a zip file")
            dest.write_bytes(r.content)
            log(f"downloaded {dest.name}: {len(r.content) / 1e6:.1f} MB")
            return dest
        except requests.RequestException as e:
            log(f"FFIEC download retry {attempt + 1} for {quarter}: {e}")
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError(f"could not download FFIEC bulk data for {quarter}")


def read_ffiec(quarter: str, schedule: str, items: list[str]) -> pd.DataFrame:
    """Call Report items for one quarter, keyed on FDIC certificate.

    Each item is read from its consolidated (RCFD) column where filed, else its domestic (RCON)
    column. true/false answers become 1/0. A bank that left the item blank stays blank.
    """
    def tsv(z, name, **kw):
        d = pd.read_csv(z.open(name), sep="\t", dtype=str, encoding="latin-1", quoting=3, **kw)
        return d.rename(columns=lambda x: x.strip('"'))

    with zipfile.ZipFile(fetch_ffiec_bulk(quarter)) as z:
        names = z.namelist()
        por = tsv(z, next(n for n in names if "Bulk POR" in n))
        out = pd.DataFrame({"IDRSSD": por["IDRSSD"], "cert": pd.to_numeric(por["FDIC Certificate Number"]),
                            "ffiec_name": por["Financial Institution Name"]})
        found = {}
        for n in [n for n in names if f"Schedule {schedule} " in n]:
            d = tsv(z, n, skiprows=[1])           # the second row holds item descriptions
            for item in items:
                for prefix in ["RCFD", "RCON"]:
                    if prefix + item in d.columns:
                        found.setdefault(item, {})[prefix] = d.set_index("IDRSSD")[prefix + item]
    for item in items:
        if item not in found:
            raise KeyError(f"item {item} is not on Schedule {schedule} for {quarter}")
        cols = [found[item][p].reindex(out["IDRSSD"]).reset_index(drop=True) for p in ["RCFD", "RCON"] if p in found[item]]
        v = cols[0] if len(cols) == 1 else cols[0].where(cols[0].notna(), cols[1])
        v = v.replace({"true": "1", "false": "0", "CONF": np.nan})     # CONF = confidential, not published
        num = pd.to_numeric(v, errors="coerce")
        if (num.isna() & v.notna()).any():
            raise ValueError(f"{item} {quarter}: values that are neither numbers nor true/false")
        out[item] = num
    out = out.dropna(subset=["cert"]).astype({"cert": int})
    if out["cert"].duplicated().any():
        raise ValueError(f"FFIEC {quarter}: duplicate certificate numbers")
    log(f"ffiec {quarter} schedule {schedule}: {len(out)} filers")
    return out


# --------------------------------------------------------------------------- specialty classes
def load_classes(path: Path = CLASS_FILE) -> pd.DataFrame:
    """Existing specialty classes. Labels for checking the logic; never an input to matching.
    `expected_main` names the asset families (separated by |) or the revenue line a bank of the
    class should show as its main line; blank when the class implies none."""
    k = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in ["class_id", "rule", "expected_main", "source", "note"] if c not in k.columns]
    if missing or k["class_id"].duplicated().any():
        raise ValueError(f"specialty class file: missing columns {missing} or duplicate class_id")
    return k


# --------------------------------------------------------------------------- breaks
def robust_z(x: pd.Series) -> pd.Series:
    mad = (x - x.median()).abs().median()
    return (x - x.median()) / (1.4826 * mad) if mad > 0 else pd.Series(np.nan, index=x.index)


def ytd_to_quarterly(s: pd.Series) -> pd.Series:
    """Industry year-to-date totals by quarter -> quarterly flows (Q1 is its own flow)."""
    prev = s.shift(1)
    return pd.Series(np.where(s.index.str.endswith("Q1"), s, s - prev), index=s.index)


def industry_series(amounts: pd.DataFrame, denom: pd.Series, ytd_names: set) -> pd.DataFrame:
    """Industry share and reporter share by quarter. `amounts` is long: name, quarter, amount.

    Income items are year-to-date, so they are turned into quarterly flows first, and their
    reporter share (which builds up through the year) is left out of the break test.
    """
    rows = []
    for name, g in amounts.groupby("name"):
        agg = g.groupby("quarter")["amount"].sum(min_count=1).sort_index()
        rep = (g["amount"].fillna(0) != 0).groupby(g["quarter"]).mean().reindex(agg.index)
        if name in ytd_names:
            agg, rep = ytd_to_quarterly(agg), rep * np.nan
        rows.append(pd.DataFrame({"name": name, "quarter": agg.index, "agg_share": (agg / denom.reindex(agg.index)).values,
                                  "reporter_share": rep.values}))
    return pd.concat(rows, ignore_index=True)


def check_breaks(series: pd.DataFrame, notes: dict | None = None) -> pd.DataFrame:
    """Jumps between adjacent quarters in a line's industry share or reporter count.

    `series` has columns name, quarter, agg_share, reporter_share.
    """
    notes, rows = notes or {}, []
    for name, g in series.groupby("name"):
        g = g.sort_values("quarter")
        rel = np.log(g["agg_share"].where(g["agg_share"] > 0)).diff()
        z = robust_z(rel.dropna()).reindex(g.index)
        drep = g["reporter_share"].diff()
        flag = ((rel.abs() > BREAK_REL) & (z.abs() > BREAK_Z)) | (drep.abs() > BREAK_REPORTERS)
        for i in g.index[flag.fillna(False)]:
            rows.append({"name": name, "quarter": g.at[i, "quarter"], "change_in_industry_share": np.expm1(rel[i]),
                         "robust_z": z[i], "change_in_reporter_share": drep[i], "note": notes.get(name, "")})
    return pd.DataFrame(rows, columns=["name", "quarter", "change_in_industry_share", "robust_z",
                                       "change_in_reporter_share", "note"])


# --------------------------------------------------------------------------- reports
def md_table(df: pd.DataFrame, floatfmt="{:.3f}") -> str:
    if df.empty:
        return "_none_\n"
    d = df.copy()
    for col in d.columns:
        if pd.api.types.is_float_dtype(d[col]):
            d[col] = d[col].map(lambda v: "" if pd.isna(v) else floatfmt.format(v))
    d = d.astype(str).replace({"nan": "", "<NA>": ""})
    lines = ["| " + " | ".join(d.columns) + " |", "|" + "---|" * len(d.columns)]
    lines += ["| " + " | ".join(row) + " |" for row in d.values]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- profiles
def build_profiles(lines: pd.DataFrame, quarters: list[str], window: int = 4) -> pd.DataFrame:
    """Average quarter-end lines into one profile per bank and profile quarter.

    `lines` comes from build_lines and must cover each profile quarter, the `window` - 1
    quarters before it and, for revenue, one quarter more. A bank gets a profile for a quarter
    when it files in that quarter. Each line is averaged by its `agg` rule (see AGG_RULES).

    Returns one row per bank, quarter and line: cert, quarter, line_id, block, family, agg, form,
    value, amount, total, status, n_quarters, floored. `value` is the share of the block total
    for a composition line and the indicator's own value otherwise. For 'ttm' lines `amount` and
    `total` are trailing-four-quarter sums before flooring; otherwise they are the as-of
    quarter's. status adds 'short_history' (fewer than `window` quarterly flows, so no revenue
    mix) to the statuses of build_lines. A line that cannot be built keeps a blank value.

    A composition line counts as built only if it can be built in every quarter the bank has in
    the window. Otherwise it is rolled up for the whole window, and what it held in the quarters
    where it was built moves to its rollup_to line, so the shares of a block still sum to 1.

    Every composition line is floored at zero before shares are taken (JP, Stage 1 gate): asset
    and funding lines at each quarter-end, revenue lines on the trailing-four-quarter amount.
    Shares are of the floored block total, so each lies between 0 and 1. `floored` marks a line
    that was negative in any quarter used.
    """
    keys = ["cert", "line_id"]
    cols = ["cert", "quarter", "line_id", "block", "family", "agg", "form", "value", "amount", "total",
            "status", "n_quarters", "floored"]
    L = lines.copy()
    L["value"] = np.where(L["block"].isin(VALUE_BLOCKS), L["amount"], L["amount"] / L["total"])
    point = L["block"].isin(COMPOSITION_BLOCKS) & (L["agg"] == "mean4")
    floor = L.loc[point, "amount"].clip(lower=0)
    den = floor.groupby([L.loc[point, "cert"], L.loc[point, "quarter"], L.loc[point, "block"]]).transform("sum")
    L.loc[point, "value"] = (floor / den).where(den > 0)
    L["neg"] = point & (L["amount"] < 0)

    R = L[L["agg"] == "ttm"].sort_values(keys + ["quarter"]).reset_index(drop=True)
    if len(R):
        if not R["block"].isin(COMPOSITION_BLOCKS).all():
            raise ValueError("agg rule 'ttm' applies to composition lines only")
        qi = R["quarter"].map(quarter_index)
        same = (R["cert"] == R["cert"].shift()) & (R["line_id"] == R["line_id"].shift()) & (qi - qi.shift() == 1)
        q1 = R["quarter"].str.endswith("Q1")
        for col in ["amount", "total"]:
            R["flow_" + col] = np.where(q1, R[col], np.where(same, R[col] - R[col].shift(), np.nan))

    out = []
    for t in quarters:
        win = [quarter_shift(t, -k) for k in range(window)]
        asof = L[L["quarter"] == t]
        banks = asof["cert"].unique()
        W = L[L["quarter"].isin(win) & L["cert"].isin(banks)]

        # mean of the quarter-end values in the window
        M = W[W["agg"] == "mean4"].copy()
        partial = M[M["status"] == "rolled_up"].drop_duplicates(keys)[keys].assign(partial=True)
        if len(partial):
            M = M.merge(partial, on=keys, how="left")
            moved = M[M["partial"].notna() & M["value"].notna()]
            add = moved.groupby(["cert", "rollup_to", "quarter"])["value"].sum()
            M.loc[M["partial"].notna(), "value"] = np.nan
            target = pd.MultiIndex.from_frame(M[["cert", "line_id", "quarter"]])
            M["value"] = M["value"] + add.reindex(target).fillna(0.0).values
        d = asof[asof["agg"] == "mean4"].drop(columns="value").merge(
            M.groupby(keys).agg(mean=("value", "mean"), n=("value", "count"), floored=("neg", "any")).reset_index(),
            on=keys, how="left")
        if len(partial):
            d = d.merge(partial, on=keys, how="left")
            d.loc[d["partial"].notna(), "status"] = "rolled_up"
        unbuilt = d["status"].isin(["rolled_up", "missing"])
        d["value"] = d["mean"].mask(unbuilt)
        d["n_quarters"] = d["n"].mask(unbuilt, 0)
        d["status"] = np.where(unbuilt | (d["status"] == "residual"), d["status"],
                               np.where(d["value"] == 0, "zero", "reported"))
        out.append(d[cols])

        # the December value inside the window
        dec = next(q for q in win if q.endswith("Q4"))
        d = asof[asof["agg"] == "december"].drop(columns="value").merge(
            L.loc[(L["quarter"] == dec) & (L["agg"] == "december"), keys + ["value"]], on=keys, how="left")
        d["n_quarters"] = d["value"].notna().astype(int)
        d["status"] = np.where(d["value"].isna(), "missing", np.where(d["value"] == 0, "zero", "reported"))
        out.append(d.assign(floored=False)[cols])

        # the as-of value
        d = asof[asof["agg"] == "last"].copy()
        d["n_quarters"] = d["value"].notna().astype(int)
        out.append(d.assign(floored=False)[cols])

        # trailing four quarters, floored at zero, as shares of the floored total
        d = asof[asof["agg"] == "ttm"].drop(columns=["amount", "total", "value"])
        if len(d):
            rw = R[R["quarter"].isin(win) & R["cert"].isin(banks)]
            s = rw.groupby(keys)[["flow_amount", "flow_total"]].sum(min_count=window)
            n = rw.groupby(keys)["flow_total"].count().rename("n_quarters")
            d = d.merge(s.join(n).reset_index(), on=keys, how="left").rename(
                columns={"flow_amount": "amount", "flow_total": "total"})
            resid = d["line_id"] == d["block"].map(BLOCK_RESIDUAL)
            built = d[~resid].groupby(["cert", "block"])["amount"].sum()
            idx = pd.MultiIndex.from_frame(d.loc[resid, ["cert", "block"]])
            d.loc[resid, "amount"] = d.loc[resid, "total"].values - built.reindex(idx).fillna(0.0).values
            short = d["total"].isna()
            d.loc[short, "amount"] = np.nan
            floor = d["amount"].clip(lower=0)
            den = floor.groupby([d["cert"], d["block"]]).transform("sum")
            d["value"] = (floor / den).where(den > 0)
            d["floored"] = d["amount"] < 0
            d["status"] = np.where(short, "short_history", np.where(d["amount"].isna(), "rolled_up", np.where(
                resid, "residual", np.where(d["amount"] == 0, "zero", "reported"))))
            out.append(d[cols])
    prof = pd.concat(out, ignore_index=True)
    prof["n_quarters"] = prof["n_quarters"].fillna(0).astype(int)
    return prof.sort_values(["quarter", "cert", "line_id"]).reset_index(drop=True)


# --------------------------------------------------------------------------- main lines (Rules 1-3)
def family_shares(profiles: pd.DataFrame, params: dict = PARAMS) -> pd.DataFrame:
    """Rule 1. One row per bank, quarter and asset family (Other left out): share, rank, whether
    it is a main family, and whether the bank reports line detail inside it.

    Families are taken largest first. The top family always counts. The next is added while the
    main families cover less than MAIN_COVERAGE, fewer than MAIN_MAX are held, and the next
    holds at least MAIN_MIN. A bank with nothing outside Other has no main family. A family has
    line detail when none of its lines is rolled up into its unsplit line.
    """
    a = profiles[(profiles["block"] == "asset") & (profiles["family"] != OTHER_FAMILY)]
    a = a.assign(rolled=a["status"] == "rolled_up")
    f = a.groupby(["cert", "quarter", "family"]).agg(share=("value", "sum"), rolled=("rolled", "any")).reset_index()
    f["line_detail"] = ~f.pop("rolled")
    f = f.sort_values(["cert", "quarter", "share", "family"], ascending=[True, True, False, True]).reset_index(drop=True)
    g = f.groupby(["cert", "quarter"])
    f["rank"] = g.cumcount() + 1
    before = g["share"].cumsum() - f["share"]              # coverage of the families ranked above
    ok = (f["rank"] == 1) | ((before < params["MAIN_COVERAGE"]) & (f["share"] >= params["MAIN_MIN"])
                             & (f["rank"] <= params["MAIN_MAX"]))
    # a family is main only if every family ranked above it is main
    f["is_main"] = ok.astype(int).groupby([f["cert"], f["quarter"]]).cumprod().astype(bool) & (f["share"] > 0)
    return f


def revenue_mix_ok(profiles: pd.DataFrame) -> pd.Series:
    """Whether each bank's revenue mix means anything, by bank and quarter.

    It does when at least one revenue line has a value and net revenue over the four quarters
    (net interest income plus noninterest income, the sum of the unfloored line amounts) is
    above zero. When net interest income is so negative that net revenue is not, flooring it at
    zero leaves the fee lines as all of revenue, which describes nothing about the bank.
    """
    rev = profiles[profiles["block"] == "revenue"]
    g = rev.groupby(["cert", "quarter"])
    return ((g["value"].count() > 0) & (g["amount"].sum(min_count=1) > 0)).rename("has_revenue_mix")


def main_lines(profiles: pd.DataFrame, params: dict = PARAMS) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rules 1 and 2. Returns (main, families).

    `main` has one row per bank and quarter: main families and coverage, top family, specialist
    flag, dominant line, fee-based flag and its revenue line, and `group` ('fee_based',
    'specialist' or 'diversified'; fee-based wins when a bank is both). `families` is the table
    from family_shares.

    Specialist: top family at least SPECIALIST_SHARE of assets. Dominant line: one line at least
    LINE_DOMINANCE of that family, looked for only where the family has line detail; an unsplit
    line is never dominant. Fee-based: one revenue line other than net interest income and the
    residual holds at least FEE_SHARE of revenue. Without a revenue mix that means anything (no
    revenue lines, or net revenue of zero or less: see revenue_mix_ok) the flag is unknown.
    """
    key = ["cert", "quarter"]
    fam = family_shares(profiles, params)
    mains = fam[fam["is_main"]]
    main = profiles[key].drop_duplicates().sort_values(key).reset_index(drop=True)
    agg = mains.groupby(key).agg(n_main=("family", "size"), main_families=("family", "|".join),
                                 main_coverage=("share", "sum")).reset_index()
    main = main.merge(agg, on=key, how="left")
    main["n_main"] = main["n_main"].fillna(0).astype(int)
    main["main_families"] = main["main_families"].fillna("")
    main["main_coverage"] = main["main_coverage"].fillna(0.0)
    top = fam[(fam["rank"] == 1) & (fam["share"] > 0)].rename(columns={
        "family": "top_family", "share": "top_share", "line_detail": "top_line_detail"})
    main = main.merge(top[key + ["top_family", "top_share", "top_line_detail"]], on=key, how="left")
    main["top_family"] = main["top_family"].fillna("")
    main["top_share"] = main["top_share"].fillna(0.0)
    main["specialist"] = main["top_share"] >= params["SPECIALIST_SHARE"]

    # dominant line of the top family
    lines = profiles[(profiles["block"] == "asset") & ~profiles["line_id"].str.endswith("_unsplit")
                     & profiles["value"].notna()]
    lines = lines.merge(main[key + ["top_family", "top_share", "specialist", "top_line_detail"]], on=key)
    lines = lines[(lines["family"] == lines["top_family"]) & lines["specialist"] & lines["top_line_detail"].astype(bool)]
    best = lines.sort_values(key + ["value", "line_id"], ascending=[True, True, False, True]).drop_duplicates(key)
    best = best[best["value"] >= params["LINE_DOMINANCE"] * best["top_share"]]
    main = main.merge(best[key + ["line_id", "value"]].rename(columns={
        "line_id": "dominant_line", "value": "dominant_share"}), on=key, how="left")
    main["dominant_line"] = main["dominant_line"].fillna("")

    # fee-based: the largest revenue line other than net interest income and the residual
    rev = profiles[profiles["block"] == "revenue"]
    has_mix = revenue_mix_ok(profiles).reset_index()
    fee = rev[~rev["line_id"].isin([NET_INTEREST_LINE, BLOCK_RESIDUAL["revenue"]]) & rev["value"].notna()]
    fee = fee.sort_values(key + ["value", "line_id"], ascending=[True, True, False, True]).drop_duplicates(key)
    main = main.merge(has_mix, on=key, how="left").merge(
        fee[key + ["line_id", "value"]].rename(columns={"line_id": "top_fee_line", "value": "top_fee_share"}),
        on=key, how="left")
    main["has_revenue_mix"] = main["has_revenue_mix"].fillna(False).astype(bool)
    is_fee = (main["top_fee_share"] >= params["FEE_SHARE"]).astype("boolean").mask(~main["has_revenue_mix"])
    main["fee_based"] = is_fee
    main["fee_line"] = main["top_fee_line"].where(is_fee.fillna(False), "").fillna("")
    main["fee_share"] = main["top_fee_share"].where(is_fee.fillna(False))
    main["group"] = np.where(is_fee.fillna(False), "fee_based", np.where(main["specialist"], "specialist", "diversified"))
    return main.drop(columns=["top_line_detail"]), fam


def gate_requirements(main: pd.DataFrame, families: pd.DataFrame, params: dict = PARAMS) -> pd.DataFrame:
    """Rule 3 as a table: what a candidate must hold to be a peer of each target.

    One row per target, quarter and requirement: level ('family', 'line' or 'revenue'), key (the
    family name or line ID), target_share and required_share = GATE_RATIO x target_share.
    A fee-based specialist is gated on its main revenue line and nothing else. Any other bank is
    gated on each main family, and a specialist with a dominant line on that line as well.
    """
    key = ["cert", "quarter"]
    fee = main[main["group"] == "fee_based"]
    rest = main[main["group"] != "fee_based"]
    parts = [
        fee[key].assign(level="revenue", key=fee["fee_line"].values, target_share=fee["fee_share"].values),
        families[families["is_main"]].merge(rest[key], on=key)[key + ["family", "share"]].rename(
            columns={"family": "key", "share": "target_share"}).assign(level="family"),
        rest.loc[rest["dominant_line"] != "", key].assign(
            level="line", key=rest.loc[rest["dominant_line"] != "", "dominant_line"].values,
            target_share=rest.loc[rest["dominant_line"] != "", "dominant_share"].values),
    ]
    req = pd.concat(parts, ignore_index=True)[key + ["level", "key", "target_share"]]
    req["required_share"] = params["GATE_RATIO"] * req["target_share"]
    return req.sort_values(key + ["level", "key"]).reset_index(drop=True)


def gate_features(profiles: pd.DataFrame, families: pd.DataFrame, quarter: str) -> pd.DataFrame:
    """What each bank holds, for testing a gate: one row per bank, one column per asset family
    and per asset or revenue line. A line that is rolled up stays blank, and so do all revenue
    lines of a bank whose revenue mix means nothing (revenue_mix_ok)."""
    p = profiles[(profiles["quarter"] == quarter) & profiles["block"].isin(["asset", "revenue"])]
    ok = revenue_mix_ok(p).rename("ok").reset_index()
    p = p.merge(ok, on=["cert", "quarter"], how="left")
    p["value"] = p["value"].where((p["block"] != "revenue") | p["ok"].fillna(False).astype(bool))
    lines = p.pivot(index="cert", columns="line_id", values="value")
    fams = families[families["quarter"] == quarter].pivot(index="cert", columns="family", values="share")
    return fams.join(lines, how="outer").sort_index()


def gate_matrix(req: pd.DataFrame, features: pd.DataFrame, quarter: str) -> pd.DataFrame:
    """Which candidates pass each target's gate in one quarter.

    Returns a boolean frame, targets in rows and candidates in columns, both in the order of
    `features`. A candidate passes when it holds at least the required share in every
    requirement of the target. A blank (rolled up or missing) never passes a requirement.
    A target with no requirement (no main family and no fee line) has nothing to be matched on,
    so no other bank passes its gate.
    """
    r = req[req["quarter"] == quarter]
    certs = features.index.to_numpy()
    pos = pd.Series(np.arange(len(certs)), index=certs)
    ok = np.ones((len(certs), len(certs)), dtype=bool)
    no_gate = ~np.isin(certs, r["cert"].unique())
    ok[no_gate] = False
    ok[np.flatnonzero(no_gate), np.flatnonzero(no_gate)] = True     # a bank is still its own peer
    for k, g in r.groupby("key"):
        if k not in features.columns:
            raise KeyError(f"gate requirement on {k!r}, which no bank holds")
        held = features[k].to_numpy(dtype=float)
        rows = pos.reindex(g["cert"]).to_numpy()
        need = g["required_share"].to_numpy()[:, None]
        ok[rows] &= np.nan_to_num(held, nan=-np.inf)[None, :] >= need - 1e-12
    return pd.DataFrame(ok, index=certs, columns=certs)
