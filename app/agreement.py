"""app/agreement.py — method-comparison statistics for validating Plaque Toolkit measurements
against a reference (e.g. manual Fiji/ImageJ): Bland-Altman (bias + 95% limits of agreement),
ICC(A,1) absolute agreement, Pearson r, and a regression slope (proportional-bias check).

Pure Python for the maths (easy to test); matplotlib only for the optional figure."""
import math
import os
import re



def _load_legend_key():
    """The one legend-key helper (CT-R1 DA-F4), plaque_stats/legend_key.py. Loaded by file when
    running from source so importing this module does not register the ``plaque_stats``
    PACKAGE (the stand-alone tools and tests import the flat ``plaque_stats.py`` module by that
    name); the frozen app falls back to the package import."""
    import sys
    for name in ("plaque_stats.legend_key", "legend_key"):
        if name in sys.modules:
            return sys.modules[name]
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "plaque_stats", "legend_key.py")
    try:
        if os.path.exists(path):
            import importlib.util
            spec = importlib.util.spec_from_file_location("legend_key", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            sys.modules.setdefault("legend_key", mod)
            return mod
        from plaque_stats import legend_key
        return legend_key
    except Exception:                   # pragma: no cover - the figure still draws, without a key
        return None


_lk = _load_legend_key()


# --------------------------------------------------------------------------- paste parser
# CT-R1 DA-F7: the old parser pulled every digit out of every line with a regex, so a header
# "AREA_MM2" became the value 2 (shifting every pair: ICC 0.998 -> -0.751), a Fiji table whose
# row numbers start at 7 was read as the row numbers, ".62" was read as 62, "1,234.5" as 1, a
# word in the middle of the column was silently dropped (shifting the rest), and values typed
# on one line were rejected. It now reads the paste LINE BY LINE, cell by cell, says what it
# did in plain notes, and refuses (naming the line) rather than guess.
_NUM_RE = re.compile(r"^[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?$")
_THOUSANDS_RE = re.compile(r"^[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$")       # 1,234.5 / 1,234,567
_EU_THOUSANDS_RE = re.compile(r"^[-+]?\d{1,3}(?:\.\d{3})+,\d+$")         # 1.234,5
_DEC_COMMA_RE = re.compile(r"^[-+]?\d*,\d+$")                           # 1,27 / ,5


def _num(cell):
    """One cell -> float, or None when it is not a number."""
    c = str(cell).strip().strip("\"'").strip().replace("−", "-")
    if not c:
        return None
    if _NUM_RE.match(c):
        return float(c)
    if _DEC_COMMA_RE.match(c):                      # a lone comma is a decimal comma (1,27)
        return float(c.replace(",", "."))
    if "." in c and _THOUSANDS_RE.match(c) or (c.count(",") > 1 and _THOUSANDS_RE.match(c)):
        return float(c.replace(",", ""))            # 1,234.5 (unambiguous thousands)
    if _EU_THOUSANDS_RE.match(c):
        return float(c.replace(".", "").replace(",", "."))
    return None


def _marked(cell):
    """A cell that SAYS it is missing (NA, -, ...), as opposed to an empty one (L12 V-web-3)."""
    return bool(str(cell).strip()) and is_missing_text(cell)


def _cells(line):
    """Split one line into cells: tab, then semicolon, then comma-separated when the commas
    cannot be decimal commas (a '.' elsewhere, or ', '), else whitespace."""
    s = line.strip()
    for sep in ("\t", ";"):
        if sep in s:
            cells = [c.strip() for c in s.split(sep)]
            while cells and not cells[-1]:          # a trailing tab is not a cell
                cells.pop()
            return cells
    if "," in s and (", " in s or ("." in s and _num(s) is None)):
        return [c.strip() for c in s.split(",")]
    toks = s.split()
    if len(toks) == 1 and "," in s and _num(s) is None:
        return [c.strip() for c in s.split(",")]      # 1,2,3 -> three values
    return toks


def _count(k):
    return "%d value%s" % (k, "" if k == 1 else "s")


def _clip(s, n=40):
    s = str(s).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def parse_values(text):
    """Parse a pasted column (or a pasted table) of measurements.

    Returns ``(values, notes)``; ``notes`` are plain sentences saying what was skipped or
    chosen. Raises ``ValueError`` naming the line when a line in the middle is not a number
    or the rows have different numbers of cells (never a silent drop).

    * A cell reading NA, N/A, NaN, null or - is a MISSING VALUE too (``None``, position kept).
    * A first line that is not purely numbers is a header (digits inside a header such as
      ``AREA_MM2`` are not data) and is skipped.
    * A blank line INSIDE the column is a MISSING VALUE that keeps its position (``None`` in the
      returned list: the pair on that row is dropped and counted by the tab, CT-R3 F3); blank
      lines before the first and after the last value are ignored.
    * In a table, a first column of consecutive increasing integers (1, 2, 3 ... or 7, 8, 9 ...)
      is a row number; the measurement column next to it is used. With several measurement
      columns left, the one whose header names area/diameter wins, else the first one.
    * Decimal commas (``1,27``), ``.62`` = 0.62, ``1,234.5`` = 1234.5, and values typed on
      ONE line (tab / space / semicolon / comma separated) all read as a column.
    """
    notes = []
    lines = [(i + 1, l) for i, l in enumerate(str(text).splitlines())]
    is_blank = lambda l: not any(c for c in _cells(l))                 # noqa: E731
    while lines and is_blank(lines[0][1]):
        lines.pop(0)
    while lines and is_blank(lines[-1][1]):
        lines.pop()
    if not lines:
        return [], notes
    header = None
    first_no, first = lines[0]
    if any(_num(c) is None and not _marked(c) for c in _cells(first) if c):
        header = _cells(first)
        notes.append('Skipped the header line "%s".' % _clip(first))
        lines = lines[1:]
        while lines and is_blank(lines[0][1]):          # blank lines between the header and the data
            lines.pop(0)
    rows = []                                           # (line no, values) or (line no, None) = blank
    n_marked = n_marked_lines = 0
    for no, l in lines:
        if is_blank(l):
            rows.append((no, None))
            continue
        cells = _cells(l)
        if any(not c for c in cells):
            raise ValueError('Line %d ("%s") has an empty cell. Remove it or fill it in; '
                             'nothing was computed.' % (no, _clip(l)))
        vals = [None if _marked(c) else _num(c) for c in cells]
        n_marked += sum(_marked(c) for c in cells)
        wrong = [c for c, v in zip(cells, vals) if v is None and not _marked(c)]
        if wrong:
            bad = wrong[0]
            what = "" if bad.strip() == l.strip() else ' ("%s" is not a number)' % _clip(bad, 20)
            raise ValueError('Line %d ("%s") is not a number%s. Remove or fix that line; '
                             'nothing was computed.' % (no, _clip(l), what))
        if len(vals) == 1 and vals[0] is None:          # the whole line is "NA": a gap in place
            n_marked_lines += 1
            vals = None
        rows.append((no, vals))
    data = [r for r in rows if r[1] is not None]
    n_blank = len(rows) - len(data) - n_marked_lines
    if not data:
        return [], notes
    if n_blank:
        notes.append("%d blank line%s inside the column read as missing value%s (the position is kept)."
                     % (n_blank, "" if n_blank == 1 else "s", "" if n_blank == 1 else "s"))
    if n_marked:
        notes.append("%d cell%s reading NA, N/A, NaN, null or - read as missing value%s (the position "
                     "is kept)." % (n_marked, "" if n_marked == 1 else "s", "" if n_marked == 1 else "s"))
    if len(rows) == 1 and len(rows[0][1]) > 1:      # values typed on one line = a column
        notes.append("Read the %d values on line %d as one column." % (len(rows[0][1]), rows[0][0]))
        return list(rows[0][1]), notes
    ncols = len(data[0][1])
    for no, vals in data[1:]:
        if len(vals) != ncols:
            raise ValueError("Line %d has %s but line %d has %s. Every line must have the same "
                             "columns; nothing was computed."
                             % (no, _count(len(vals)), data[0][0], _count(ncols)))
    if ncols == 1:
        return [None if v is None else v[0] for _no, v in rows], notes
    cols = [[None if v is None else v[j] for _no, v in rows] for j in range(ncols)]
    c0 = [x for x in cols[0] if x is not None]
    is_index = (len(c0) >= 2 and all(float(x).is_integer() for x in c0)
                and all(b - a == 1 for a, b in zip(c0, c0[1:])))
    cand = list(range(1, ncols)) if is_index else list(range(ncols))
    names = None
    if header is not None:
        h = list(header)
        if len(h) == ncols - 1:                      # Fiji's row-number column has no name
            h = [""] + h
        if len(h) == ncols:
            names = h
    pick = cand[0]
    if names and len(cand) > 1:
        for j in cand:
            if re.search(r"area|diam", names[j], re.I):
                pick = j
                break
    if is_index:
        notes.append("The first column (%g, %g, %g …) is a row number, not a measurement."
                     % tuple(c0[:3]) if len(c0) >= 3 else
                     "The first column (%s) is a row number, not a measurement."
                     % ", ".join("%g" % x for x in c0))
    if len(cand) > 1 or is_index:
        nm = (' "%s"' % names[pick]) if names and names[pick] else ""
        notes.append("Used column %d%s of %d. To use another column, paste only that column."
                     % (pick + 1, nm, ncols))
    return cols[pick], notes


def parse_column(text):
    """Parse a pasted/typed column of values (see :func:`parse_values`); the values only."""
    return parse_values(text)[0]


def area_to_diam(areas):
    """Area (mm^2) -> area-equivalent diameter (mm): d = 2*sqrt(A/pi)."""
    return [2.0 * math.sqrt(max(a, 0.0) / math.pi) for a in areas]


# >>> SHARED AGREEMENT CORE >>>
# Everything between the two SHARED markers is IDENTICAL in app/agreement.py (desktop tab) and
# plaque_stats/agreement/agreement.py (CLI + web app); tests/test_ct_r1_agreement_validate.py
# compares the two copies text-for-text. Edit one, paste into the other.
# (The two packages are frozen separately, so one cannot import the other.)
AGREEMENT_VERSION = "1.1.0"   # the stand-alone agreement tool's own version (frozen / no toolkit)


def version_label():
    """'Plaque Toolkit 1.3.0 (agreement.py)' when the toolkit's _version.py can be found (CT-R2
    web (f): the report said 'agreement.py v1.1.0' beside a 'Plaque Toolkit 1.3.0' statistics
    report), else 'agreement.py v<AGREEMENT_VERSION>' for the stand-alone / frozen tool.

    L12 SEC-S8: no code is run to learn a version. The file is only READ, one or two folders up
    (the two places this module ships in a checkout), and only beside plaque_size_tool.py."""
    import os as _os
    import sys as _sys
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(2):
        d = _os.path.dirname(d)
        vp = _os.path.join(d, "_version.py")
        if _os.path.isfile(vp) and _os.path.isfile(_os.path.join(d, "plaque_size_tool.py")):
            try:
                with open(vp, encoding="utf-8") as fh:
                    m = re.search(r"""^__version__\s*=\s*["']([0-9A-Za-z.+-]+)["']""", fh.read(), re.M)
            except (OSError, UnicodeError):
                m = None
            if m:
                return "Plaque Toolkit %s (agreement.py)" % m.group(1)
    # the frozen desktop app has no such file: its own bundled module, already imported
    v = getattr(_sys.modules.get("_version"), "__version__", None) if getattr(_sys, "frozen", False) else None
    if v:
        return "Plaque Toolkit %s (agreement.py)" % v
    return "agreement.py v%s" % AGREEMENT_VERSION


def _mean(a):
    return sum(a) / len(a)


def _sd(a):
    if len(a) < 2:
        return 0.0
    m = _mean(a)
    return math.sqrt(sum((x - m) ** 2 for x in a) / (len(a) - 1))


# L12 V-web-3: R's and Excel's ways of writing "no value": such a cell is a blank cell
MISSING_TEXTS = ("", "na", "n/a", "nan", "null", "-")


def is_missing_text(cell):
    """True when a cell (the whole of it, any case) says there is no value."""
    return str(cell).strip().strip("\"'").strip().lower() in MISSING_TEXTS


def _finite(v):
    try:
        return v is not None and math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _plain(v, nd=3):
    """'%.{nd}f' that never prints '-0.000' (CT-R3 F7): a tiny negative number reads 0.000."""
    t = "%.*f" % (nd, v)
    return t[1:] if t.startswith("-") and not t.strip("-0.") else t


def _signed(v, nd=3):
    """'%+.{nd}f' that never prints '-0.000' (a zero reads +0.000); 'n/a' when not a number."""
    if not _finite(v):
        return "n/a"
    t = "%+.*f" % (nd, v)
    return "+" + t[1:] if not t.strip("+-0.") else t


def pearson(x, y):
    mx, my = _mean(x), _mean(y)
    num = sum((x[i] - mx) * (y[i] - my) for i in range(len(x)))
    dx = sum((v - mx) ** 2 for v in x)
    dy = sum((v - my) ** 2 for v in y)
    return num / math.sqrt(dx * dy) if dx > 0 and dy > 0 else float("nan")


def _icc_ms(ref, test):
    """Two-way ANOVA mean squares (MSR rows/plaques, MSC columns/methods, MSE residual)."""
    n, k = len(ref), 2
    allv = []
    for i in range(n):
        allv += [ref[i], test[i]]
    grand = _mean(allv)
    ssr = k * sum(((ref[i] + test[i]) / 2 - grand) ** 2 for i in range(n))
    ssc = n * ((_mean(ref) - grand) ** 2 + (_mean(test) - grand) ** 2)
    sse = sum((v - grand) ** 2 for v in allv) - ssr - ssc
    return ssr / (n - 1), ssc / (k - 1), sse / ((n - 1) * (k - 1))


def icc_a1(ref, test):
    """ICC(A,1): two-way random effects, absolute agreement, single measures."""
    n = len(ref)
    if n < 2:
        return float("nan")
    k = 2
    msr, msc, mse = _icc_ms(ref, test)
    denom = msr + (k - 1) * mse + (k / n) * (msc - mse)
    return (msr - mse) / denom if denom else float("nan")


ICC_CI_MIN_N = 5           # below this no interval is reported ("n too small for an interval")


def _f_upper_quantile(p, d1, d2):
    """x with P(F(d1, d2) > x) = p (p = 0.025 for the 0.975 quantile). SciPy's f.ppf, checked
    against f.sf: with a Satterthwaite df near 0 (a negative ICC estimate) the true quantile is
    beyond the range of a float (inf) or below the smallest one (0); SciPy 1.13 returned inf / 0
    there but SciPy 1.17 returns a finite wrong value, which gave an interval where there is none
    (CI 2026-11). When the check fails the quantile is found from f.sf directly."""
    from scipy import stats as _st
    x = float(_st.f.ppf(1.0 - p, d1, d2))
    if _finite(x) and x > 0 and abs(float(_st.f.sf(x, d1, d2)) - p) <= 1e-6 * p:
        return x
    big, tiny = 1e300, 1e-300
    if float(_st.f.sf(big, d1, d2)) > p:
        return float("inf")
    if float(_st.f.sf(tiny, d1, d2)) < p:
        return 0.0
    lo, hi = math.log(tiny), math.log(big)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if float(_st.f.sf(math.exp(mid), d1, d2)) > p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-13:
            break
    return math.exp(0.5 * (lo + hi))


def _icc_degenerate(ref, test):
    """'' or why the data have no F interval: no residual variance, or no spread between the
    plaques. Decided on the data, within rounding, so that float noise never yields an interval
    of zero width (L12 V-web-2)."""
    diff = [t - r for t, r in zip(test, ref)]
    if _constant_difference(diff, test, ref):
        return "the methods differ by a constant only, so there is no residual variance"
    if _same_means([(t + r) / 2 for t, r in zip(test, ref)], list(ref) + list(test)):
        return "every plaque has the same mean of the two methods, so the F interval is undefined"
    return ""


def icc_ci(tool, fiji, n_boot=None, seed=None):
    """95% CI of ICC(A,1) by the exact F interval of McGraw & Wong (1996), Table 7, case 2A
    (two-way, absolute agreement, single measure). CT-R1 SM-F15: replaces the percentile
    bootstrap, whose coverage was 0.83-0.90 at n = 5-10. ``n_boot``/``seed`` are accepted
    and ignored (old callers). Returns (nan, nan) below n = 5 or when undefined."""
    n, k = len(tool), 2
    if n < ICC_CI_MIN_N or n != len(fiji):
        return float("nan"), float("nan")
    ref, test = [float(v) for v in fiji], [float(v) for v in tool]
    msr, msc, mse = _icc_ms(ref, test)
    icc = icc_a1(ref, test)
    if not _finite(icc) or icc >= 1.0 or mse <= 0 or _icc_degenerate(ref, test):
        return float("nan"), float("nan")
    from scipy import stats as _st
    a = k * icc / (n * (1 - icc))
    b = 1 + k * icc * (n - 1) / (n * (1 - icc))
    vden = (a * msc) ** 2 / (k - 1) + (b * mse) ** 2 / ((n - 1) * (k - 1))
    if not vden:       # L12 SCI-S3: e.g. reference = tool reversed (both terms 0): no interval
        return float("nan"), float("nan")
    v = (a * msc + b * mse) ** 2 / vden
    fl = _f_upper_quantile(0.025, n - 1, v)
    fu = _f_upper_quantile(0.025, v, n - 1)
    lo = n * (msr - fl * mse) / (fl * (k * msc + (k * n - k - n) * mse) + n * msr)
    hi = n * (fu * msr - mse) / (k * msc + (k * n - k - n) * mse + n * fu * msr)
    if _finite(lo) and _finite(hi) and abs(hi - lo) <= 1e-15 * max(1.0, abs(lo)):
        return float("nan"), float("nan")        # L12 V-web-2: no width is no interval
    return float(lo), float(hi)


def icc_interval_reason(s):
    """'' when the ICC has a 95% interval, else why it has none (the one wording of the sentence,
    the tables and the command line)."""
    if _finite(s.get("icc_lo")) and _finite(s.get("icc_hi")):
        return ""
    if s["n"] < ICC_CI_MIN_N:
        return "needs %d pairs" % ICC_CI_MIN_N
    icc = s.get("icc")
    if not _finite(icc):
        return "the ICC itself could not be computed"
    if icc >= 1.0:
        return "agreement is perfect, so the interval has no width"
    why = _icc_degenerate(s["fiji"], s["tool"]) if "tool" in s and "fiji" in s else ""
    return why or "the interval cannot be computed when the methods differ by a very large offset"


def icc_no_interval_text(s):
    """'no interval could be estimated: ...', with the note on values outside -1 to 1."""
    out = "no interval could be estimated: %s" % icc_interval_reason(s)
    icc = s.get("icc")
    if _finite(icc) and (icc < -1 or icc > 1):
        out += "; ANOVA-based values can fall outside -1 to 1"
    return out


def _ba_slope(avg, diff):
    """(slope, p) of diff ~ avg (Bland-Altman proportional bias); p from the t-test on the
    slope (n - 2 df)."""
    n = len(avg)
    if n < 3:
        return float("nan"), float("nan")
    mx, my = _mean(avg), _mean(diff)
    sxx = sum((a - mx) ** 2 for a in avg)
    if _same_means(avg, list(avg) + list(diff)):
        return float("nan"), float("nan")
    slope = sum((a - mx) * (d - my) for a, d in zip(avg, diff)) / sxx
    intercept = my - slope * mx
    resid = [d - (intercept + slope * a) for a, d in zip(avg, diff)]
    se = math.sqrt(sum(r * r for r in resid) / (n - 2) / sxx)
    if not se or se != se:
        return slope, float("nan")
    from scipy import stats as _st
    return slope, float(2 * _st.t.sf(abs(slope / se), n - 2))


PRED_N = 20                # below this many pairs the report adds a prediction interval


def prediction_interval(bias, sd, n):
    """95% prediction interval for ONE new difference: bias +/- t(0.975, n-1) * SD * sqrt(1 + 1/n).
    CT-R1 SM-F16: below ~20 pairs the 95% limits of agreement (bias +/- 1.96 SD, Bland & Altman's
    definition, kept at every n) hold only 77-85 % of new differences, so the report ADDS this
    interval for n < 20. Returns (nan, nan) from 20 pairs on or when undefined."""
    if n >= PRED_N or n < 3 or not _finite(sd):
        return float("nan"), float("nan")
    from scipy import stats as _st
    h = float(_st.t.ppf(0.975, n - 1)) * sd * math.sqrt(1.0 + 1.0 / n)
    return bias - h, bias + h


def _loa_ci_halfwidth(sd, n, k=1.96):
    """Half-width of the 95% CI of each limit of agreement, Bland & Altman (1999) exact form:
    SE(limit) = SD * sqrt(1/n + 1.96^2 / (2(n-1))), times t(0.975, n-1)."""
    if n < 3 or not _finite(sd):
        return float("nan")
    from scipy import stats as _st
    return float(_st.t.ppf(0.975, n - 1)) * sd * math.sqrt(1.0 / n + k * k / (2.0 * (n - 1)))


def regress(x, y):
    """Least-squares y = slope*x + intercept."""
    mx, my = _mean(x), _mean(y)
    sxx = sum((v - mx) ** 2 for v in x)
    slope = (sum((x[i] - mx) * (y[i] - my) for i in range(len(x))) / sxx) if sxx else float("nan")
    return slope, my - slope * mx


REL_ZERO = 1e-9      # a spread this small beside the numbers it came from is float rounding


def _is_zero(x, data):
    """L12 V-web-1/2: True when ``x`` (a spread, range or width, in the units of ``data``) is zero
    up to float rounding. Judged against the size of the numbers only, with no absolute floor, so
    a small but real spread is never swallowed, whatever the unit."""
    return abs(x) <= REL_ZERO * max([abs(v) for v in data] or [0.0])


def limits_flat(s):
    """True when the 95% limits of agreement have no width (every difference the same): limits
    and bias are one line, and no point is outside it (L12 V-web-1)."""
    return bool(s.get("constant_difference")) or _is_zero(
        s["loa_hi"] - s["loa_lo"], list(s.get("tool", [])) + list(s.get("fiji", [])))


def _same_means(avg, data):
    """L12 V-web-2: every pair has the same mean of the two methods (exactly, or but for rounding):
    no spread of sizes, so no interval for the ICC and no Bland-Altman slope."""
    return _is_zero(max(avg) - min(avg), data)


def check_pairs(tool, fiji):
    """Plain-language refusal BEFORE any statistic is computed (CT-R1 SM-F17): too few pairs,
    unequal lengths, non-numbers, identical columns, or a column with no spread."""
    if len(tool) != len(fiji):
        raise ValueError("The two methods have different numbers of values (%d vs %d); each "
                         "plaque needs one value from each method." % (len(tool), len(fiji)))
    if len(tool) < 3:
        raise ValueError("Need at least 3 paired values (got %d)." % len(tool))
    for name, seq in (("tool", tool), ("reference", fiji)):
        for i, v in enumerate(seq, start=1):
            if not _finite(v):
                raise ValueError("Value %d of the %s column is not a number (%r)." % (i, name, v))
    if all(_is_zero(float(a) - float(b), [float(a), float(b)]) for a, b in zip(tool, fiji)):
        raise ValueError("The two columns are identical (every difference is 0), so there is "
                         "nothing to compare. Check that the two columns hold the two methods.")
    for name, seq in (("tool", tool), ("reference", fiji)):
        if _is_zero(max(seq) - min(seq), seq):
            raise ValueError("Every %s value is the same (%g), so r and the ICC cannot be "
                             "computed. Agreement needs plaques of different sizes." % (name, seq[0]))


def _constant_difference(diff, tool, fiji):
    """True when every tool - reference difference is the same up to float rounding (e.g. a
    fixed +0.1 offset): its spread is then 0, not 1e-17 noise that a t-test would call
    'significant' (CT-R1 SM-F17)."""
    return _is_zero(max(diff) - min(diff), list(tool) + list(fiji))


def pct_bias_defined(bias, tool, fiji):
    """CT-R3 F2: the percentage bias divides the bias by the mean of the two methods; when that
    mean is near zero (|mean| < 10 % of the spread of all the values) the percentage is
    meaningless, so it is left out EVERYWHERE (sentence, tables, CSV, screen): compute() returns
    NaN for it. The rule lives here so the command line, the desktop tab and the web app agree."""
    g = (_mean(tool) + _mean(fiji)) / 2.0
    spread = _sd(list(tool) + list(fiji))
    return g != 0 and abs(g) >= 0.1 * spread


PCT_NA = "n/a: mean near zero"


def pct_bias_text(s):
    """The percentage bias as a table shows it: '-1.8%' or 'n/a: mean near zero'."""
    return "%s%%" % _plain(s["pct_bias"], 1) if _finite(s.get("pct_bias")) else PCT_NA


def compute(tool, fiji):
    """`tool` = the method under test, `fiji` = the reference. Bias is tool - fiji.
    Returns a dict of agreement statistics; raises ValueError (plain message) on input that
    cannot be compared (see check_pairs)."""
    tool, fiji = [float(v) for v in tool], [float(v) for v in fiji]
    check_pairs(tool, fiji)
    n = len(tool)
    diff = [tool[i] - fiji[i] for i in range(n)]
    avg = [(tool[i] + fiji[i]) / 2 for i in range(n)]
    bias, sd = _mean(diff), _sd(diff)
    constant = _constant_difference(diff, tool, fiji)
    if constant:
        sd = 0.0
    grand = _mean(avg)
    slope, intercept = regress(fiji, tool)
    pred_lo, pred_hi = prediction_interval(bias, sd, n)
    ba_slope, ba_p = (0.0, float("nan")) if constant else _ba_slope(avg, diff)
    return {
        "n": n, "mean_tool": _mean(tool), "mean_fiji": _mean(fiji),
        "bias": bias, "sd": sd, "loa_lo": bias - 1.96 * sd, "loa_hi": bias + 1.96 * sd,
        "pred_lo": pred_lo, "pred_hi": pred_hi,
        "rmse": math.sqrt(_mean([d * d for d in diff])),
        "pct_bias": (bias / grand * 100.0) if pct_bias_defined(bias, tool, fiji) else float("nan"),
        "mae": _mean([abs(d) for d in diff]),
        "r": pearson(tool, fiji), "icc": icc_a1(fiji, tool),
        "slope": slope, "intercept": intercept, "diff": diff, "avg": avg,
        "tool": tool, "fiji": fiji, "constant_difference": constant,
        # Bland-Altman proportional bias: regress the difference on the mean of the two
        # methods; a non-zero slope means the bias changes with plaque size (PT-46).
        "ba_slope": ba_slope, "ba_slope_p": ba_p,
        # 95% CI of each limit of agreement (Bland & Altman 1999, exact form).
        "loa_ci_halfwidth": _loa_ci_halfwidth(sd, n),
    }


def ccc(x, y):
    """Lin's concordance correlation coefficient (accuracy AND precision)."""
    import numpy as _np
    x = _np.asarray(x, float); y = _np.asarray(y, float)
    mx, my = x.mean(), y.mean()
    vx, vy = x.var(), y.var()            # population variances (Lin 1989)
    cov = ((x - mx) * (y - my)).mean()
    denom = vx + vy + (mx - my) ** 2
    return float(2 * cov / denom) if denom else float("nan")


def extra_stats(tool, fiji, seed=None):
    """scipy-backed additions to compute(): R^2, Pearson p, paired t-test, CCC, ICC CI."""
    import warnings
    from scipy import stats as _st
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r, rp = _st.pearsonr(tool, fiji)
        t, tp = _st.ttest_rel(tool, fiji)
    diff = [float(a) - float(b) for a, b in zip(tool, fiji)]
    if _constant_difference(diff, tool, fiji):
        t, tp = float("nan"), float("nan")     # no spread: the paired t-test is not testable
    lo, hi = icc_ci(tool, fiji)
    return {"r2": float(r * r), "pearson_p": float(rp),
            "t_stat": float(t), "t_p": float(tp),
            "ccc": ccc(tool, fiji), "icc_lo": lo, "icc_hi": hi}


def full_stats(tool, fiji):
    """compute() + extra_stats(): everything the report sentence and the figure use."""
    s = compute(tool, fiji)
    s.update(extra_stats(s["tool"], s["fiji"]))
    return s


def _pfmt(p):
    if not _finite(p):
        return "not testable"
    return "< 0.001" if p < 0.001 else ("%.3f" % p)


def _pstr(p):
    """p-value WITH its operator, for inline use: 'p < 0.001' / 'p = 0.034' / 'p not testable'."""
    if not _finite(p):
        return "p not testable"
    return "p < 0.001" if p < 0.001 else "p = %.3f" % p


def icc_grade(icc):
    """Koo & Li (2016) reliability bands."""
    if icc != icc:
        return "n/a"
    return ("poor" if icc < 0.5 else "moderate" if icc < 0.75
            else "good" if icc < 0.90 else "excellent")


def icc_grade_interval(lo, hi):
    """Koo & Li (2016) grade of the 95% CI of ICC(A,1), as Koo & Li advise (CT-R2 N8: the point
    estimate was graded, "0.949 (95% CI 0.709-0.986) (excellent agreement)" at n = 15): one word
    when both limits fall in one band, "moderate to excellent" when they span bands, "" when
    there is no interval."""
    if not (_finite(lo) and _finite(hi)):
        return ""
    a, b = icc_grade(lo), icc_grade(hi)
    return a if a == b else "%s to %s" % (a, b)


# --- Honest wording bands (PT-4) ------------------------------------------- #
# The adjectives in the "paste-ready" sentence are derived from the statistics they describe
# (a committed artefact once read "closely agreed ... ICC(A,1) = -0.012 (poor agreement)").
# CT-R3 F6: the verb comes from the band of the LOWER LIMIT of the ICC interval, the same grade
# the sentence prints for the interval, so "agreed well ... poor to excellent" cannot occur.
_VERBS = {"excellent": "agreed closely with", "good": "agreed well with",
          "moderate": "agreed moderately with", "poor": "did not agree reliably with"}


def agreement_phrase(icc):
    """Verb phrase for an ICC(A,1) point estimate (Koo & Li 2016 band). Matches icc_grade()."""
    if icc != icc:
        return "could not be compared with"
    return _VERBS[icc_grade(icc)]


def verdict_phrase(s):
    """The verb of the sentence: the band of the LOWER limit of the 95% CI of the ICC (the
    interval is what the sentence grades); only when there is no interval (a perfect or
    constant-offset ICC, or a statistics dict without one) the point estimate's band."""
    icc = s.get("icc", float("nan"))
    if not _finite(icc):
        return "could not be compared with"
    lo, hi = s.get("icc_lo"), s.get("icc_hi")
    return _VERBS[icc_grade(lo) if _finite(lo) and _finite(hi) else icc_grade(icc)]


def correlation_phrase(r, p=float("nan")):
    """Describe the correlation by strength, direction and significance."""
    if r != r:
        return "not correlated (undefined)"
    if p == p and p >= 0.05:
        return "not significantly correlated"
    a = abs(r)
    if a < 0.30:
        strength = "essentially uncorrelated"
    elif a < 0.50:
        strength = "weakly correlated"
    elif a < 0.70:
        strength = "moderately correlated"
    elif a < 0.90:
        strength = "strongly correlated"
    else:
        strength = "very strongly correlated"
    if r < 0 and a >= 0.30:
        strength = "INVERSELY " + strength
    return strength


def icc_interval_note(s, unit="mm"):
    """A plain note when the exact ICC interval is wide because of a systematic offset
    (paired t-test p < 0.05 AND ICC - lower limit > 0.10); '' otherwise."""
    icc, lo, tp = s.get("icc"), s.get("icc_lo"), s.get("t_p")
    if not (_finite(icc) and _finite(lo) and _finite(tp)) or tp >= 0.05 or icc - lo <= 0.10:
        return ""
    return ("The ICC interval is wide because the two methods differ by a systematic offset "
            "(bias %s %s): with two methods that offset is estimated from a single contrast. "
            "Judge agreement from the bias and the limits of agreement." % (_signed(s["bias"]), unit))


SMALL_N = 10               # below this the sentence says the estimates rest on few pairs
VERDICT_MIN_N = 5          # below this no verdict at all: numbers only (CT-R2 N8)
LOW_POWER_N = 20           # below this "no evidence of a proportional bias" carries a power caveat
NARROW_RANGE = 1.5         # max/min of the pair means below this: the sizes span too little to see one
DEFAULT_WHAT = "diameters"  # what the sentence calls the values, in every front-end
NEGLIGIBLE_SPREAD = 0.0005  # limits of agreement narrower than this (3 decimals) are one number


def spread_negligible(s):
    """True when the differences have (almost) no spread: every difference the same, or the
    95% limits of agreement identical at the three decimals the report prints (CT-R3 F7)."""
    if s.get("constant_difference"):
        return True
    sd = s.get("sd")
    return _finite(sd) and 1.96 * sd < NEGLIGIBLE_SPREAD


def prediction_clause(bias, sd, n, unit):
    """' With only 12 pairs, a new difference is expected within -0.1 to +0.1 mm (95% prediction
    interval).' ('' from 20 pairs on). The ONE caveat for few pairs: the sentence and the Fiji
    comparison dialog both use it (CT-R3 F9)."""
    lo, hi = prediction_interval(bias, sd, n)
    if not (_finite(lo) and _finite(hi)):
        return ""
    return (" With only %d pairs, a new difference is expected within %s to %s %s "
            "(95%% prediction interval)." % (n, _signed(lo), _signed(hi), unit))


def _bias_qualifier(s, unit):
    """CT-R3 F7: a bias the reader must not miss: the 95% limits of agreement exclude zero (the
    typical difference is larger than the scatter around it) and it is significant, or the
    methods differ by a constant. '' when the bias is small or not significant."""
    bias = s.get("bias", float("nan"))
    if not _finite(bias) or abs(bias) < NEGLIGIBLE_SPREAD:
        return ""
    lo, hi = s.get("loa_lo"), s.get("loa_hi")
    if not (_finite(lo) and _finite(hi)) or not (lo > 0 or hi < 0):
        return ""
    tp = s.get("t_p", float("nan"))
    if not (s.get("constant_difference") or (_finite(tp) and tp < 0.05)):
        return ""
    if spread_negligible(s):
        return "a constant offset of %s %s" % (_signed(bias), unit)
    return "a systematic bias of %s %s (the limits of agreement exclude zero)" % (_signed(bias), unit)


def report_sentence(s, unit="mm", what=DEFAULT_WHAT, label_tool="Plaque Toolkit",
                    label_manual="Fiji / ImageJ"):
    """THE paste-ready sentence (desktop tab, CLI report and web app all call this one).

    Adjectives follow the statistics; a statistic missing from ``s`` leaves its clause out,
    and a p-value that is NaN reads "not testable" (never "significantly different ... p = nan").
    r and ICC are given to three decimals; below 10 pairs the wording is softened; below 5 pairs
    only descriptive numbers are given (bias, SD of the differences, their range)."""
    nan = float("nan")
    n = int(s["n"])
    icc, r = s.get("icc", nan), s.get("r", nan)
    what = str(what).strip() or "measurements"
    lead = what[:1].upper() + what[1:]
    if n < VERDICT_MIN_N:
        # CT-R2 N8: "cannot be used interchangeably" was printed from 3 pairs. CT-R3 F7: and no
        # Pearson p, ICC or slope either: with 3-4 pairs those are not estimates, only numbers.
        out = ("With only %d pairs (too few pairs for a verdict), %s measured with %s were compared "
               "with %s (n = %d): mean bias %s %s" % (n, what, label_tool, label_manual, n,
                                                       _signed(s["bias"]), unit))
        if _finite(s.get("sd")):
            out += ", SD of the differences %s %s" % (_plain(s["sd"]), unit)
        diff = s.get("diff")
        if diff:
            out += ", differences from %s to %s %s" % (_signed(min(diff)), _signed(max(diff)), unit)
        return out + (". Pearson r, the ICC and the proportional-bias test need at least %d pairs."
                      % VERDICT_MIN_N)
    phrase = verdict_phrase(s)
    if n < SMALL_N:
        phrase = phrase.replace("did not agree", "did not appear to agree") \
                       .replace("agreed", "appeared to agree")
        lead = "With only %d pairs (too few for precise estimates), %s" % (n, what)
    out = "%s measured with %s %s %s (n = %d)" % (lead, label_tool, phrase, label_manual, n)
    # CT-R3 F7: a significant proportional bias or a large systematic bias is part of the
    # opening, next to the verb, not a later clause the reader may skip
    bs, bp = s.get("ba_slope", nan), s.get("ba_slope_p", nan)
    quals = []
    if _finite(bs) and _finite(bp) and bp < 0.05:
        quals.append("a proportional bias (Bland-Altman slope %s, %s)" % (_signed(bs), _pstr(bp)))
    bq = _bias_qualifier(s, unit)
    if bq:
        quals.append(bq)
    if quals:
        out += "%s%s" % (", with " if phrase.startswith(("did not", "could not")) else ", but with ",
                         " and ".join(quals))
    # correlation
    if _finite(r):
        p = s.get("pearson_p")
        corr = "Pearson r = %s, R² = %s" % (_plain(r), _plain(s.get("r2", r * r)))
        if "pearson_p" in s:
            corr += ", " + _pstr(p)
        out += ": %s (%s)" % (correlation_phrase(r, p if p is not None else nan), corr)
    else:
        out += ": Pearson r could not be computed"
    # ICC (+ CI, graded on the CI) and CCC
    if _finite(icc):
        grade = icc_grade_interval(s.get("icc_lo"), s.get("icc_hi"))
        if grade:
            out += (", with an intraclass correlation coefficient ICC(A,1) = %s (95%% CI %s to %s): "
                    "%s agreement, graded on the interval (Koo & Li 2016)"
                    % (_plain(icc), _plain(s["icc_lo"]), _plain(s["icc_hi"]), grade))
            if s["icc_lo"] < -1 or s["icc_hi"] > 1:     # L12 SCI-S4: printed as computed, explained
                out += " (ANOVA-based limits can fall outside -1 to 1)"
        else:
            out += ", with an intraclass correlation coefficient ICC(A,1) = %s" % _plain(icc)
            if "icc_lo" in s and n >= ICC_CI_MIN_N:          # L12 V-web-2: say why
                out += " (%s)" % icc_no_interval_text(s)
        if _finite(s.get("ccc")):
            out += ", and Lin's concordance correlation CCC = %s" % _plain(s["ccc"])
    out += "."
    # Bland-Altman bias
    bits = []
    if _finite(s.get("pct_bias")):
        bits.append("%s%%" % _plain(s["pct_bias"], 1))
    if "t_p" in s:
        tp = s["t_p"]
        if _finite(tp):
            bits.append("%s, paired t-test %s" % ("significantly different from zero" if tp < 0.05
                                                  else "not significantly different from zero",
                                                  _pstr(tp)))
        else:
            bits.append("difference from zero not testable")
    negligible = spread_negligible(s)
    if negligible:
        # CT-R3 F7: no "limits +0.200 to +0.200 (each limit ±0.000)": one number, said once
        bits.append("every difference was the same" if s.get("constant_difference") else
                    "the differences varied by less than %.3f %s" % (NEGLIGIBLE_SPREAD * 2, unit))
        out += " Bland-Altman analysis showed that the two methods differ by a constant %s %s%s" \
               % (_signed(s["bias"]), unit, (" (%s)" % "; ".join(bits)) if bits else "")
    else:
        out += " Bland-Altman analysis showed a mean bias of %s %s%s" \
               % (_signed(s["bias"]), unit, (" (%s)" % "; ".join(bits)) if bits else "")
        loa = "with 95%% limits of agreement of %s to %s %s" % (_signed(s["loa_lo"]), _signed(s["loa_hi"]), unit)
        if _finite(s.get("loa_ci_halfwidth")):
            # CT-R2 N11: the interval of each limit covers ~0.92 at n <= 5: approximate below 10 pairs
            loa += " (each limit ±%s %s, %s95%% CI)" % (_plain(s["loa_ci_halfwidth"]), unit,
                                                        "approximate " if n < SMALL_N else "")
        out += " " + loa
    if _finite(s.get("slope")):
        # L12 UXA-19: three decimals, as on the chip, Panel A and the tables (was 0.98 here)
        out += ", and a regression slope of %s (1.0 = no proportional bias)" % _plain(s["slope"])
    out += "."
    if not negligible:
        out += prediction_clause(s.get("bias", nan), s.get("sd", nan), n, unit)
    if _finite(bs) and _finite(bp):
        if bp < 0.05:
            out += (" The difference depended on plaque size (Bland-Altman slope %s %s per %s, %s): "
                    "a proportional bias, so a single bias value does not describe the whole range."
                    % (_signed(bs), unit, unit, _pstr(bp)))
        else:
            # CT-R2 N8 / CT-R3 F7: a non-significant slope is no evidence of no bias: least of all
            # with few pairs (< 20) or when the sizes span a narrow range
            power = "; with %d pairs there is little power to detect one" % n if n < LOW_POWER_N else ""
            out += (" There is no evidence of a proportional bias (Bland-Altman slope %s, %s%s)."
                    % (_signed(bs), _pstr(bp), power))
            avg = s.get("avg")
            if avg and min(avg) > 0 and max(avg) / min(avg) < NARROW_RANGE:
                out += (" The sizes span a narrow range (%s to %s %s), so a proportional bias could "
                        "not be seen." % (_plain(min(avg)), _plain(max(avg)), unit))
    avg = s.get("avg")
    if avg and not _finite(bs) and not s.get("constant_difference") \
            and _same_means(avg, list(avg) + list(s.get("diff") or [])):
        out += (" A proportional bias could not be tested: every plaque has the same mean of the "
                "two methods.")
    if _finite(icc) and icc < 0.5:
        out += (" These two methods therefore cannot be used interchangeably for "
                "individual %s; a similar group MEAN does not imply agreement, and any "
                "per-plaque claim needs a method that does agree." % what)
    return out

# --------------------------------------------------------------------------- figure + legend key
# CT-R1 DA-F4/F18: ONE style table. The two panels, the legend key embedded on the figure and the
# stand-alone key are all drawn from it, so "within limits" has one colour in both panels and the
# key always shows exactly what is drawn. The figure is built (and saved) inside figure_rc(), a
# clean rc context with explicit sizes, so another plot changing plt.rcParams cannot alter it.
_TEAL, _AMB, _BLU, _OUT = "#0e7d5b", "#b45309", "#3f5b8c", "#d1495b"
FIG_STYLE = {
    "within": {"label": "within the limits of agreement", "kind": "marker", "marker": "o", "colour": _TEAL,
               "edge": "#ffffff", "s": 20, "alpha": 0.72, "lw": 0.4},
    # L12 UXA-11: a triangle as well as another colour (colour alone is lost to colour-blind readers)
    "outside": {"label": "outside the 95% limits of agreement", "kind": "marker", "marker": "^", "colour": _OUT,
                "edge": "#ffffff", "s": 34, "alpha": 0.95, "lw": 0.5},
    "identity": {"label": "line of identity (y = x)", "kind": "line", "colour": "#7f8c8d",
                 "ls": "--", "lw": 1.1},
    "fit": {"label": "least-squares fit", "kind": "line", "colour": _BLU, "ls": "-", "lw": 1.6},
    "zero": {"label": "zero difference", "kind": "line", "colour": "#c8d2ce", "ls": "-", "lw": 0.8},
    "bias": {"label": "mean bias", "kind": "line", "colour": _TEAL, "ls": "-", "lw": 1.7},
    "loa": {"label": "95% limits of agreement", "kind": "line", "colour": _AMB, "ls": "--", "lw": 1.3},
    # L12 V-web-1: limits of zero width are drawn as the one line they are
    "bias_loa": {"label": "mean bias = both 95% limits of agreement", "kind": "line", "colour": _TEAL,
                 "ls": "-", "lw": 1.7},
}
FIG_FONT = "DejaVu Sans"         # ships with matplotlib: the same font on every machine
FIG_RC = {"font.family": "sans-serif", "font.sans-serif": [FIG_FONT], "font.size": 9.0,
          "axes.titlesize": 10.0, "axes.labelsize": 9.0, "xtick.labelsize": 8.0,
          "ytick.labelsize": 8.0, "legend.fontsize": 8.0, "axes.linewidth": 0.8,
          "svg.fonttype": "none", "pdf.fonttype": 42, "ps.fonttype": 42}
KEY_FONTSIZE = 8.0


class figure_rc:
    """Context: matplotlib defaults + FIG_RC, whatever the caller's rcParams are."""

    def __enter__(self):
        import matplotlib
        self._ctx = matplotlib.rc_context()
        self._ctx.__enter__()
        matplotlib.rcdefaults()
        matplotlib.rcParams.update(FIG_RC)
        return self

    def __exit__(self, *exc):
        return self._ctx.__exit__(*exc)


def _fix_ticks(ax):
    """Tick labels are created lazily at draw time; pin their look so a later draw outside
    figure_rc() (e.g. the Qt canvas) cannot pick up someone else's rcParams."""
    kw = dict(labelsize=FIG_RC["xtick.labelsize"], length=3.5, width=0.8, pad=3.5,
              direction="out", color="black", labelcolor="black")
    try:
        ax.tick_params(labelfontfamily=FIG_FONT, **kw)
    except (TypeError, ValueError, AttributeError):    # matplotlib < 3.8
        ax.tick_params(**kw)


def _key_entry(name):
    st_ = FIG_STYLE[name]
    if st_["kind"] == "marker":
        return _lk.entry(st_["label"], st_["colour"], kind="marker", marker=st_["marker"], filled=True,
                         edge=st_["edge"], alpha=st_["alpha"], size=math.sqrt(st_["s"]) + 1.0)
    return _lk.entry(st_["label"], st_["colour"], kind="line", linestyle=st_["ls"],
                     linewidth=st_["lw"])


def key_entries(s, which="both"):
    """Names (FIG_STYLE keys) of every encoding drawn, in key order: points, then lines.
    ``which`` = 'both', 'scatter' (panel A) or 'bland' (panel B)."""
    _diff, _keep, n_out = _out_split(s)
    names = ["within"] + (["outside"] if n_out else [])
    if which in ("both", "scatter"):
        names += ["identity"] + (["fit"] if _finite(s.get("slope")) else [])
    if which in ("both", "bland"):
        names += ["zero"] + (["bias_loa"] if limits_flat(s) else ["bias", "loa"])
    return names


def figure_key(s, which="both"):
    """The legend key of the agreement figure (legend_key format), or None when the
    legend_key helper is not available."""
    if _lk is None:
        return None
    return _lk.make_key([_key_entry(n) for n in key_entries(s, which)], fontsize=KEY_FONTSIZE,
                        frameon=False, font_family=FIG_FONT)


def _out_split(s):
    """Flag which paired differences fall outside the 95% limits of agreement."""
    diff = s["diff"]
    flat = limits_flat(s)              # L12 V-web-1: float noise is not "outside" a zero width
    out = [not flat and (d < s["loa_lo"] or d > s["loa_hi"]) for d in diff]
    keep = lambda seq, flag: [seq[i] for i in range(len(seq)) if out[i] == flag]
    return diff, keep, sum(out)


def _scatter(ax, xs, ys, name):
    st_ = FIG_STYLE[name]
    return ax.scatter(xs, ys, s=st_["s"], marker=st_["marker"], color=st_["colour"], alpha=st_["alpha"],
                      edgecolor=st_["edge"], linewidth=st_["lw"], zorder=4 if name == "outside" else 3)


def _line_kw(name):
    st_ = FIG_STYLE[name]
    return dict(color=st_["colour"], ls=st_["ls"], lw=st_["lw"])


def _fmt3(v):
    return _plain(v) if _finite(v) else "n/a"


def _draw_scatter(ax1, s, unit, label_tool, label_manual, show_stats=True):
    """Panel A - method-comparison scatter with identity + least-squares lines."""
    import numpy as _np
    tool, fiji = s["tool"], s["fiji"]
    _diff, keep, n_out = _out_split(s)
    lo, hi = min(tool + fiji), max(tool + fiji)
    pad = (hi - lo) * 0.06 or 0.1
    lim = [lo - pad, hi + pad]
    ax1.plot(lim, lim, zorder=1, **_line_kw("identity"))
    if _finite(s.get("slope")):
        xl = _np.array(lim)
        ax1.plot(xl, s["slope"] * xl + s["intercept"], zorder=2, **_line_kw("fit"))
    _scatter(ax1, keep(fiji, False), keep(tool, False), "within")
    if n_out:
        _scatter(ax1, keep(fiji, True), keep(tool, True), "outside")
    ax1.set_xlim(lim); ax1.set_ylim(lim); ax1.set_aspect("equal", "box")
    _tk = [t for t in ax1.get_xticks() if lim[0] <= t <= lim[1]]
    if _tk:                                  # same tick values on both axes of an identity plot
        ax1.set_xticks(_tk); ax1.set_yticks(_tk); ax1.set_xlim(lim); ax1.set_ylim(lim)
    ax1.set_xlabel("%s (%s)" % (label_manual, unit))
    ax1.set_ylabel("%s (%s)" % (label_tool, unit))
    ax1.set_title("A  Method comparison", loc="left", fontsize=10, fontweight="bold")
    if show_stats:
        ax1.text(.035, .965,
                 "n = %d\nr = %s    R² = %s\nICC = %s    CCC = %s\ny = %s x %s"
                 % (s["n"], _fmt3(s["r"]), _fmt3(s.get("r2", s["r"] ** 2)), _fmt3(s["icc"]),
                    _fmt3(s.get("ccc", float("nan"))), _fmt3(s["slope"]), _signed(s["intercept"])),
                 transform=ax1.transAxes, va="top", ha="left", fontsize=8.5, family="monospace",
                 color="#103027", fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.45", fc="#ffffff", ec="#5f9484", lw=1.0, alpha=0.96))
    _fix_ticks(ax1)


def _draw_bland(ax2, s, unit, label_tool, label_manual):
    """Panel B - Bland-Altman difference plot; the bias and limits carry their values."""
    diff, keep, n_out = _out_split(s)
    ax2.axhline(0, **_line_kw("zero"))
    flat = limits_flat(s)
    if flat:
        ax2.axhline(s["bias"], **_line_kw("bias_loa"))
    else:
        ax2.axhline(s["bias"], **_line_kw("bias"))
        ax2.axhline(s["loa_hi"], **_line_kw("loa"))
        ax2.axhline(s["loa_lo"], **_line_kw("loa"))
    _scatter(ax2, keep(s["avg"], False), keep(diff, False), "within")
    if n_out:
        _scatter(ax2, keep(s["avg"], True), keep(diff, True), "outside")
    ax2.set_xlabel("Mean of the two methods (%s)" % unit)
    ax2.set_ylabel("%s - %s (%s)" % (label_tool, label_manual, unit))
    ax2.set_title("B  Bland-Altman", loc="left", fontsize=10, fontweight="bold")
    yspan = max(abs(s["loa_hi"]), abs(s["loa_lo"]), max(abs(d) for d in diff)) * 1.25 or 0.1
    ax2.set_ylim(-yspan, yspan)
    up, dn = "+1.96 SD", "-1.96 SD"
    tr = ax2.get_yaxis_transform()
    values = [(s["loa_hi"], "%s  %s" % (up, _signed(s["loa_hi"])), "bottom"),
              (s["bias"], "bias  %s" % _signed(s["bias"]), "bottom"),
              (s["loa_lo"], "%s  %s" % (dn, _signed(s["loa_lo"])), "top")]
    if flat:                           # one line, one label (three would print over each other)
        values = [(s["bias"], "bias = limits  %s" % _signed(s["bias"]), "bottom")]
        from matplotlib.transforms import offset_copy
        tr = offset_copy(tr, fig=ax2.figure, y=5, units="points")   # clear of the points on it
    for y, txt, va in values:
        ax2.text(0.985, y, txt, transform=tr, ha="right", va=va, fontsize=7.5, family="monospace",
                 color="#1f2430", zorder=5,
                 bbox=dict(boxstyle="square,pad=0.15", fc="#ffffff", ec="none", alpha=0.75))
    _fix_ticks(ax2)


def _finish(fig, s, which, show_key):
    key = figure_key(s, which)
    if key is not None:
        _lk.attach(fig, key)
        if show_key:
            ncol = 4 if which == "both" else 2
            try:                           # 'outside' placement needs matplotlib >= 3.7
                _lk.embed(fig, key, loc="outside lower center", ncol=ncol, columnspacing=1.4,
                          handlelength=2.2)
            except (ValueError, TypeError):
                _lk.embed(fig, key, loc="lower center", ncol=ncol, columnspacing=1.4,
                          handlelength=2.2)
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    if fig.canvas is None or type(fig.canvas).__name__ == "FigureCanvasBase":
        FigureCanvasAgg(fig)
    fig.canvas.draw()                      # resolve every lazy text/tick inside figure_rc()
    return fig


def make_figure(s, unit="mm", label_tool="Plaque Toolkit", label_manual="Fiji / ImageJ",
                title=None, show_key=True, show_stats=True):
    """Two-panel method-comparison + Bland-Altman figure. ``show_key`` places the legend key
    (the same entries as the stand-alone key, ``legend_key.from_figure(fig)``) below the panels."""
    from matplotlib.figure import Figure
    with figure_rc():
        fig = Figure(figsize=(9.6, 5.0), layout="constrained")
        if title:
            fig.suptitle(title, fontsize=12, fontweight="bold")
        ax1, ax2 = fig.subplots(1, 2)
        _draw_scatter(ax1, s, unit, label_tool, label_manual, show_stats=show_stats)
        _draw_bland(ax2, s, unit, label_tool, label_manual)
        return _finish(fig, s, "both", show_key)


def make_panel(s, which, unit="mm", label_tool="Plaque Toolkit", label_manual="Fiji / ImageJ",
               title=None, show_key=True, show_stats=True):
    """Single-panel figure - which = 'scatter' (Panel A) or 'bland' (Panel B); its own key."""
    from matplotlib.figure import Figure
    which = "scatter" if which == "scatter" else "bland"
    with figure_rc():
        fig = Figure(figsize=(5.0, 5.2), layout="constrained")
        if title:
            fig.suptitle(title, fontsize=12, fontweight="bold")
        ax = fig.subplots(1, 1)
        if which == "scatter":
            _draw_scatter(ax, s, unit, label_tool, label_manual, show_stats=show_stats)
        else:
            _draw_bland(ax, s, unit, label_tool, label_manual)
        return _finish(fig, s, which, show_key)


def save_figure(fig, path, dpi=300):
    """Save a figure made here (format from the extension) inside figure_rc(); text stays text
    in SVG/PDF/EPS."""
    import os as _os
    ext = _os.path.splitext(path)[1].lower()
    kw = {"dpi": dpi, "bbox_inches": "tight", "facecolor": "white"}
    if ext in (".tif", ".tiff"):
        kw["pil_kwargs"] = {"compression": "tiff_lzw"}
    with figure_rc():
        fig.savefig(path, **kw)
    return path


def save_key_files(fig, base, formats=("png",), dpi=300):
    """Write <base>_legend_key.<fmt> for each format + <base>_legend_text.txt for a figure
    made here. Returns the paths ([] when the legend_key helper is unavailable)."""
    key = _lk.from_figure(fig) if _lk is not None else None
    if not key:
        return []
    with figure_rc():
        return _lk.write_key_files(key, base, formats, dpi=dpi)
# <<< SHARED AGREEMENT CORE <<<


# --------------------------------------------------------------------------- app-only helpers
FIG_EXTS = (".png", ".svg", ".pdf", ".tif", ".tiff", ".eps")


def resolve_save_path(path, filter_ext, known=FIG_EXTS):
    """CT-R1 DA-F20: the extension the user TYPED wins over the dialog's filter, and a dotted
    name keeps its dots: ``pairs_0.5x`` + PNG filter -> ``pairs_0.5x.png`` (was ``pairs_0.png``),
    ``typed.pdf`` under the PNG filter stays ``typed.pdf``. ``filter_ext`` is the filter's
    extension (with the dot), used only when the name has no known extension."""
    if not path:
        return path
    ext = os.path.splitext(path)[1].lower()
    if ext in known:
        return path
    return path + (filter_ext or known[0])
