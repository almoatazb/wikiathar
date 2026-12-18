"""
arabic_contact_core.py
======================
Shared routines for extract_arabic_borrowings.py (Arabic as donor) and
extract_arabic_received.py (Arabic as recipient). Standard library only.

Contents
  1. Descriptive and inferential statistics (Gini, HHI, entropy, Wilson interval,
     rank correlations, seeded bootstrap)
  2. Discrete heavy-tail model comparison (power law, exponential, log-normal,
     power law with exponential cut-off; Clauset-Shalizi-Newman procedure)
  3. Genealogical classification helpers (family / branch levels)
  4. Streaming reader for 02a_category_to_pages.jsonl(.gz) that merges the chunks of one
     category and keeps page lists only for the categories asked for
  5. Parsing of Arabic-related relation categories
  6. Validation sample and its scoring
"""

import csv
import gzip
import hashlib
import json
import math
import random
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote


# ════════════════════════════════════════════════════════════════════
# 1. STATISTICS
# ════════════════════════════════════════════════════════════════════

def shannon_entropy(counts):
    """H = -sum p_i log2 p_i over the positive entries of counts (bits)."""
    total = sum(counts)
    if not total:
        return 0.0
    return -sum((c / total) * math.log2(c / total) for c in counts if c > 0)


def normalized_entropy(counts):
    """H / log2(n), n = number of entries in counts (zeros included); 0 when n <= 1."""
    n = len(counts)
    if n <= 1:
        return 0.0
    return shannon_entropy(counts) / math.log2(n)


def effective_number(counts):
    """2**H: the number of equally sized recipients that would give the same entropy."""
    return 2 ** shannon_entropy(counts) if sum(counts) else 0.0


def gini(counts):
    """Gini coefficient of a list of non-negative numbers (ascending-rank formula).
    Its maximum for n values is (n-1)/n; gini_normalised() rescales it to 1."""
    n = len(counts)
    if not n:
        return 0.0
    s = sorted(counts)
    total = sum(s)
    if not total:
        return 0.0
    return (2 * sum((i + 1) * v for i, v in enumerate(s))) / (n * total) - (n + 1) / n


def gini_normalised(counts):
    n = len(counts)
    return gini(counts) * n / (n - 1) if n > 1 else 0.0


def hhi(counts):
    """Herfindahl-Hirschman index on shares, range 1/n .. 1 (no interpretive threshold is applied)."""
    total = sum(counts)
    if not total:
        return 0.0
    return sum((c / total) ** 2 for c in counts)


def median(values):
    s = sorted(values)
    n = len(s)
    if not n:
        return None
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def mean(values):
    return sum(values) / len(values) if values else None


def sd_sample(values):
    n = len(values)
    if n < 2:
        return None
    m = sum(values) / n
    return math.sqrt(sum((x - m) ** 2 for x in values) / (n - 1))


def _norm_ppf(p):
    """Inverse standard normal CDF (Acklam's rational approximation, relative error < 1.2e-9)."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    pl, ph = 0.02425, 1 - 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > ph:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def norm_cdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2))


def wilson_interval(k, n, conf=0.95):
    """Wilson score interval for a proportion k/n. Returns (low, high) or (None, None) when n == 0."""
    if n <= 0:
        return None, None
    z = _norm_ppf(1 - (1 - conf) / 2)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def rank_values(values, descending=True):
    """Competition ranking ('1224'): equal values share the smallest rank. Returns ranks in input order."""
    order = sorted(range(len(values)), key=lambda i: values[i], reverse=descending)
    ranks = [0] * len(values)
    prev, prev_rank = None, 0
    for pos, i in enumerate(order, 1):
        if prev is not None and values[i] == prev:
            ranks[i] = prev_rank
        else:
            ranks[i] = pos
            prev, prev_rank = values[i], pos
    return ranks


def _average_ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(x, y):
    """Spearman rank correlation (average ranks for ties). None if undefined."""
    if len(x) != len(y) or len(x) < 3:
        return None
    rx, ry = _average_ranks(x), _average_ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    if not sxx or not syy:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / math.sqrt(sxx * syy)


def kendall_tau_b(x, y):
    """Kendall tau-b, O(n^2); intended for a few hundred items."""
    n = len(x)
    if n != len(y) or n < 3:
        return None
    conc = disc = tx = ty = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx, dy = x[i] - x[j], y[i] - y[j]
            if dx == 0 and dy == 0:
                continue
            if dx == 0:
                tx += 1
            elif dy == 0:
                ty += 1
            elif (dx > 0) == (dy > 0):
                conc += 1
            else:
                disc += 1
    den = math.sqrt((conc + disc + tx) * (conc + disc + ty))
    return (conc - disc) / den if den else None


def top_k_overlap(names_a, names_b, k):
    a, b = set(names_a[:k]), set(names_b[:k])
    return len(a & b)


def bootstrap_mean_ci(values, reps=2000, seed=20261123, conf=0.95):
    """Percentile bootstrap interval for the mean of values (languages resampled with replacement)."""
    n = len(values)
    if n < 2:
        return None, None
    rng = random.Random(seed)
    means = []
    for _ in range(reps):
        means.append(sum(values[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    lo = means[int((1 - conf) / 2 * reps)]
    hi = means[min(reps - 1, int((1 + conf) / 2 * reps))]
    return lo, hi


# ════════════════════════════════════════════════════════════════════
# 2. DISCRETE HEAVY-TAIL MODELS
# ════════════════════════════════════════════════════════════════════

_B2J = [1 / 6, -1 / 30, 1 / 42, -1 / 30, 5 / 66, -691 / 2730]   # Bernoulli numbers B2..B12


def hurwitz_zeta(s, q, n_direct=20):
    """zeta(s, q) = sum_{k>=0} (k+q)^-s for s > 1, q > 0: direct sum plus Euler-Maclaurin tail."""
    total = 0.0
    for k in range(n_direct):
        total += (k + q) ** (-s)
    a = n_direct + q
    total += a ** (1 - s) / (s - 1) + 0.5 * a ** (-s)
    fact, poch = 1.0, s
    term_pow = a ** (-s - 1)
    for j, b2j in enumerate(_B2J, 1):
        fact *= (2 * j - 1) * (2 * j)
        total += b2j / fact * poch * term_pow
        poch *= (s + 2 * j - 1) * (s + 2 * j)
        term_pow /= a * a
    return total


def _golden_max(f, lo, hi, tol=1e-7, max_iter=200):
    g = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(max_iter):
        if abs(b - a) < tol:
            break
        if fc > fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
    return (a + b) / 2


def _nelder_mead(f, x0, step, iters=400, tol=1e-9):
    """Minimise f over R^n (n = 2 here). Returns (x, fx)."""
    n = len(x0)
    pts = [list(x0)]
    for i in range(n):
        p = list(x0)
        p[i] += step[i]
        pts.append(p)
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = sorted(range(n + 1), key=lambda i: vals[i])
        pts = [pts[i] for i in order]
        vals = [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < tol:
            break
        cen = [sum(pts[i][k] for i in range(n)) / n for k in range(n)]
        refl = [cen[k] + (cen[k] - pts[-1][k]) for k in range(n)]
        fr = f(refl)
        if fr < vals[0]:
            exp = [cen[k] + 2 * (cen[k] - pts[-1][k]) for k in range(n)]
            fe = f(exp)
            if fe < fr:
                pts[-1], vals[-1] = exp, fe
            else:
                pts[-1], vals[-1] = refl, fr
        elif fr < vals[-2]:
            pts[-1], vals[-1] = refl, fr
        else:
            if fr < vals[-1]:
                pts[-1], vals[-1] = refl, fr
            con = [cen[k] + 0.5 * (pts[-1][k] - cen[k]) for k in range(n)]
            fc = f(con)
            if fc < vals[-1]:
                pts[-1], vals[-1] = con, fc
            else:
                for i in range(1, n + 1):
                    pts[i] = [pts[0][k] + 0.5 * (pts[i][k] - pts[0][k]) for k in range(n)]
                    vals[i] = f(pts[i])
    i = min(range(n + 1), key=lambda k: vals[k])
    return pts[i], vals[i]


class DiscreteTail:
    """Models for integer data x >= xmin. Each fit returns a dict with parameters and a log-pmf function."""

    @staticmethod
    def fit_powerlaw(xs, xmin):
        n = len(xs)
        slog = sum(math.log(x) for x in xs)

        def ll(alpha):
            return -alpha * slog - n * math.log(hurwitz_zeta(alpha, xmin))

        alpha = _golden_max(ll, 1.01, 8.0)
        z = hurwitz_zeta(alpha, xmin)
        return {'model': 'power_law', 'alpha': alpha, 'xmin': xmin,
                'logpmf': (lambda x, a=alpha, zz=z: -a * math.log(x) - math.log(zz)),
                'cdf': (lambda x, a=alpha, zz=z: 1 - hurwitz_zeta(a, x + 1) / zz),
                'loglik': ll(alpha), 'k': 1}

    @staticmethod
    def fit_exponential(xs, xmin):
        m = sum(xs) / len(xs) - xmin
        lam = math.log(1 + 1 / m) if m > 0 else 50.0
        lp = lambda x, l=lam: math.log(1 - math.exp(-l)) - l * (x - xmin)
        return {'model': 'exponential', 'lambda': lam, 'xmin': xmin, 'logpmf': lp,
                'cdf': (lambda x, l=lam: 1 - math.exp(-l * (x - xmin + 1))),
                'loglik': sum(lp(x) for x in xs), 'k': 1}

    @staticmethod
    def _lognormal_logz(mu, sigma, xmin, upper):
        z = 0.0
        for x in range(xmin, upper + 1):
            z += math.exp(-(math.log(x) - mu) ** 2 / (2 * sigma * sigma)) / x
        tail = sigma * math.sqrt(2 * math.pi) * (1 - norm_cdf((math.log(upper + 0.5) - mu) / sigma))
        return math.log(z + tail)

    @staticmethod
    def fit_lognormal(xs, xmin, upper=3000):
        logs = [math.log(x) for x in xs]
        mu0 = sum(logs) / len(logs)
        sd0 = max(0.3, math.sqrt(sum((v - mu0) ** 2 for v in logs) / len(logs)))
        slog = sum(logs)

        def nll(p):
            mu, sg = p[0], math.exp(p[1])
            if sg < 0.05 or sg > 20:
                return 1e18
            lz = DiscreteTail._lognormal_logz(mu, sg, xmin, upper)
            return sum(((v - mu) ** 2) / (2 * sg * sg) + v for v in logs) + len(xs) * lz

        best, fv = _nelder_mead(nll, [mu0, math.log(sd0)], [0.5, 0.2])
        mu, sg = best[0], math.exp(best[1])
        lz = DiscreteTail._lognormal_logz(mu, sg, xmin, upper)
        lp = lambda x, m=mu, s=sg, l=lz: -(math.log(x) - m) ** 2 / (2 * s * s) - math.log(x) - l
        return {'model': 'lognormal', 'mu': mu, 'sigma': sg, 'xmin': xmin, 'logpmf': lp, 'loglik': -fv + 0.0, 'k': 2}

    @staticmethod
    def fit_powerlaw_cutoff(xs, xmin, alpha0=None):
        upper = max(5000, 5 * max(xs))
        slog = sum(math.log(x) for x in xs)
        sx = sum(xs)

        def logz(a, lam):
            return math.log(sum(math.exp(-a * math.log(x) - lam * x) for x in range(xmin, upper + 1)))

        def nll(p):
            a, lam = p[0], math.exp(p[1])
            if a < -2 or a > 8 or lam > 5:
                return 1e18
            return a * slog + lam * sx + len(xs) * logz(a, lam)

        a0 = alpha0 if alpha0 else 1.5
        best, fv = _nelder_mead(nll, [a0, math.log(1e-3)], [0.3, 1.0], iters=300)
        a, lam = best[0], math.exp(best[1])
        lz = logz(a, lam)
        lp = lambda x, aa=a, ll_=lam, l=lz: -aa * math.log(x) - ll_ * x - l
        return {'model': 'power_law_cutoff', 'alpha': a, 'lambda': lam, 'xmin': xmin, 'logpmf': lp, 'loglik': -fv, 'k': 2}


def ks_distance(xs, cdf):
    """Maximum difference between the empirical and model CDF at the observed values."""
    srt = sorted(xs)
    n = len(srt)
    d = 0.0
    i = 0
    while i < n:
        j = i
        while j + 1 < n and srt[j + 1] == srt[i]:
            j += 1
        emp_hi = (j + 1) / n
        emp_lo = i / n
        m = cdf(srt[i])
        d = max(d, abs(emp_hi - m), abs(emp_lo - cdf(srt[i] - 1)) if srt[i] > 1 else abs(emp_lo))
        i = j + 1
    return d


def fit_powerlaw_xmin(data, min_tail=10, max_candidates=80):
    """Clauset et al. (2009): choose xmin minimising the KS distance; returns (fit, D, n_tail)."""
    values = sorted(set(v for v in data if v >= 1))
    best = None
    cands = [v for v in values if sum(1 for d in data if d >= v) >= min_tail]
    if len(cands) > max_candidates:
        step = len(cands) / max_candidates
        cands = [cands[int(i * step)] for i in range(max_candidates)]
    for xm in cands:
        tail = [d for d in data if d >= xm]
        fit = DiscreteTail.fit_powerlaw(tail, xm)
        D = ks_distance(tail, fit['cdf'])
        if best is None or D < best[1]:
            best = (fit, D, len(tail))
    return best


class _PowerLawSampler:
    """Draws from a discrete power law on x >= xmin: lookup table up to table_max, continuous approximation beyond."""

    def __init__(self, alpha, xmin, table_max=20000):
        self.alpha, self.xmin = alpha, xmin
        z = hurwitz_zeta(alpha, xmin)
        self.cdf, acc = [], 0.0
        for x in range(xmin, table_max + 1):
            acc += x ** (-alpha) / z
            self.cdf.append(acc)

    def draw(self, rng):
        u = rng.random()
        cdf = self.cdf
        if u <= cdf[-1]:
            lo, hi = 0, len(cdf) - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if cdf[mid] >= u:
                    hi = mid
                else:
                    lo = mid + 1
            return self.xmin + lo
        r = rng.random()
        return int((self.xmin - 0.5) * (1 - r) ** (-1 / (self.alpha - 1)) + 0.5)


def powerlaw_gof(data, fit, D, n_tail, reps=300, seed=20261123, progress=None):
    """Semi-parametric bootstrap p-value (Clauset et al. 2009, section 4.1). Returns (p, completed_reps)."""
    rng = random.Random(seed)
    xmin = fit['xmin']
    below = [d for d in data if d < xmin]
    n = len(data)
    p_tail = n_tail / n
    sampler = _PowerLawSampler(fit['alpha'], xmin)
    count = done = 0
    for r in range(reps):
        syn = []
        for _ in range(n):
            if rng.random() < p_tail or not below:
                syn.append(sampler.draw(rng))
            else:
                syn.append(below[rng.randrange(len(below))])
        res = fit_powerlaw_xmin(syn)
        if res is None:
            continue
        done += 1
        if res[1] >= D:
            count += 1
        if progress and (r + 1) % 50 == 0:
            progress(r + 1, reps)
    return (count / done) if done else None, done


def compare_models(tail, pl_fit):
    """Likelihood-ratio comparison of the fitted power law with alternatives on the same tail."""
    xmin = pl_fit['xmin']
    n = len(tail)
    out = {}
    alts = {'exponential': DiscreteTail.fit_exponential(tail, xmin),
            'lognormal': DiscreteTail.fit_lognormal(tail, xmin),
            'power_law_cutoff': DiscreteTail.fit_powerlaw_cutoff(tail, xmin, pl_fit['alpha'])}
    for name, alt in alts.items():
        d = [pl_fit['logpmf'](x) - alt['logpmf'](x) for x in tail]
        R = sum(d)
        mu = R / n
        var = sum((v - mu) ** 2 for v in d) / n
        entry = {'loglik_power_law': pl_fit['loglik'], 'loglik_alternative': alt['loglik'], 'log_likelihood_ratio_R': R,
                 'favours': 'power_law' if R > 0 else name}
        if name == 'power_law_cutoff':
            entry['p_value'] = math.erfc(math.sqrt(abs(R))) if R < 0 else 1.0       # nested: 2|R| ~ chi2(1)
            entry['test'] = 'likelihood-ratio test, nested models (chi-square, 1 df)'
            entry['note'] = 'p is for H0: no cut-off'
        else:
            z = R / math.sqrt(n * var) if var > 0 else 0.0
            entry['normalised_R'] = z
            entry['p_value'] = 2 * (1 - norm_cdf(abs(z)))
            entry['test'] = 'Vuong test, non-nested models'
        entry['parameters'] = {k: v for k, v in alt.items() if k in ('mu', 'sigma', 'lambda', 'alpha')}
        out[name] = entry
    return out


def distribution_fit_report(counts, reps=300, seed=20261123, progress=None):
    """Full report for a list of positive integer counts (one per recipient)."""
    data = [int(c) for c in counts if c >= 1]
    if len(data) < 30:
        return {'n': len(data), 'status': 'too few observations (need at least 30)'}
    res = fit_powerlaw_xmin(data)
    if res is None:
        return {'n': len(data), 'status': 'no admissible xmin'}
    fit, D, n_tail = res
    tail = [d for d in data if d >= fit['xmin']]
    p, done = powerlaw_gof(data, fit, D, n_tail, reps=reps, seed=seed, progress=progress)
    comp = compare_models(tail, fit)
    verdict = ('power law not rejected (p >= 0.10)' if p is not None and p >= 0.10 else 'power law rejected (p < 0.10)') if p is not None else 'goodness of fit not computed'
    return {'n': len(data), 'n_tail': n_tail, 'xmin': fit['xmin'], 'alpha': fit['alpha'], 'ks_distance': D,
            'gof_bootstrap_reps_completed': done, 'gof_p_value': p, 'gof_decision_rule': 'p < 0.10 rejects the power law (Clauset, Shalizi & Newman 2009)',
            'gof_verdict': verdict, 'comparisons_on_tail': comp,
            'caution': 'with a small tail the tests have low power; a non-rejection does not establish a power law',
            'seed': seed}


# ════════════════════════════════════════════════════════════════════
# 3. CLASSIFICATION HELPERS
# ════════════════════════════════════════════════════════════════════

NON_GENEALOGICAL = {'Constructed Language', 'Creole / Pidgin', 'Special', 'Unknown'}
_FAM_RE = re.compile(r'^(?P<fam>[^()]+?)(?:\s*\((?P<br>[^)]+)\))?\s*(?:\[inferred\])?$')


def split_family(label):
    """'Indo-European (Iranian)' -> ('Indo-European', 'Iranian', 'genealogical').
    'Turkic' -> ('Turkic', '', 'genealogical'). Constructed, creole, special -> non-genealogical.
    'Language Isolate (Basque)' -> ('Language Isolate', 'Basque', 'isolate')."""
    label = (label or 'Unknown').replace(' [inferred]', '').strip()
    m = _FAM_RE.match(label)
    fam, br = (m.group('fam').strip(), (m.group('br') or '').strip()) if m else (label, '')
    if label in NON_GENEALOGICAL or fam in NON_GENEALOGICAL:
        return fam, br, 'non-genealogical'
    if fam == 'Language Isolate':
        return fam, br, 'isolate'
    return fam, br, 'genealogical'


def is_arabic_variety(name):
    """True for 'Arabic' and for names ending in ' Arabic' or '-Arabic' (Egyptian Arabic, Judeo-Arabic ...).
    Maltese and other Arabic-descended languages are not flagged."""
    return name == 'Arabic' or name.endswith(' Arabic') or name.endswith('-Arabic')


def tier_of(pages):
    if pages >= 50:
        return 'A'
    if pages >= 20:
        return 'B'
    if pages >= 5:
        return 'C'
    return 'D'


# ════════════════════════════════════════════════════════════════════
# 4. STREAMING READER
# ════════════════════════════════════════════════════════════════════

def open_text(path):
    path = Path(path)
    if path.suffix == '.gz':
        return gzip.open(path, 'rt', encoding='utf-8')
    return open(path, encoding='utf-8')


def file_sha256(path, block=1 << 22):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(block), b''):
            h.update(b)
    return h.hexdigest()


_CAT_RE = re.compile(r'^\{\s*"category"\s*:\s*"((?:[^"\\]|\\.)*)"')


def iter_records(path, stats, want=None):
    """Raw records. stats is updated with records (all non-empty lines), parsed, bad_lines.
    want(category) -> bool lets the caller skip the JSON parse of lines it does not need; the category is read
    from the start of the line, and a line whose start has another shape is always parsed in full."""
    with open_text(path) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            stats['records'] = stats.get('records', 0) + 1
            if want is not None:
                m = _CAT_RE.match(line)
                if m:
                    raw = m.group(1)
                    cat = json.loads('"' + raw + '"') if '\\' in raw else raw
                    if not want(cat):
                        continue
            try:
                r = json.loads(line)
            except ValueError:
                stats['bad_lines'] = stats.get('bad_lines', 0) + 1
                continue
            stats['parsed'] = stats.get('parsed', 0) + 1
            yield r


def read_categories(path, keep_pages, stats, want=None):
    """Yield one dict per category with its chunks merged.
    keep_pages(category) -> bool decides whether the page list is retained (otherwise only counts).
    want(category) -> bool, optional, skips categories that are not needed at all.
    Keys: category, page_count_source, total_pages_in_wiki, subcategories, files, chunks, declared_chunks,
          listed (sum of page-list lengths), pages (list of page dicts, ids unique, only if kept),
          duplicate_ids (ids repeated across chunks), complete (all declared chunks seen).
    Chunks of one category need not be contiguous; stats['noncontiguous_chunks'] counts the exceptions."""
    active = {}
    last_cat = None
    for r in iter_records(path, stats, want):
        cat = r.get('category', '')
        ct = r.get('chunk_total', 1) or 1
        pages = r.get('pages') or []
        c = active.get(cat)
        if c is None:
            keep = keep_pages(cat)
            c = {'category': cat, 'page_count_source': r.get('page_count'), 'total_pages_in_wiki': r.get('total_pages_in_wiki'),
                 'subcategories': r.get('subcategories'), 'files': r.get('files'), 'chunks': 0, 'declared_chunks': ct,
                 'listed': 0, 'pages': [] if keep else None, 'duplicate_ids': 0, '_seen': set() if keep else None}
            if ct > 1:
                active[cat] = c
        elif last_cat != cat:
            stats['noncontiguous_chunks'] = stats.get('noncontiguous_chunks', 0) + 1
        last_cat = cat
        c['chunks'] += 1
        c['listed'] += len(pages)
        if c['pages'] is not None:
            seen = c['_seen']
            for p in pages:
                pid = p.get('id')
                if pid in seen:
                    c['duplicate_ids'] += 1
                    continue
                seen.add(pid)
                c['pages'].append(p)
        if c['chunks'] >= c['declared_chunks']:
            active.pop(cat, None)
            c['complete'] = True
            c.pop('_seen', None)
            yield c
    for c in active.values():
        c['complete'] = False
        c.pop('_seen', None)
        yield c


# ════════════════════════════════════════════════════════════════════
# 5. RELATION CATEGORY PARSING
# ════════════════════════════════════════════════════════════════════

_FROM_RE = re.compile(r'^(?P<head>.+) from (?P<src>[^ ].*)$')
_TERMS_RE = re.compile(r'^(?P<rec>.+?) (?P<rel>terms .+)$')


def is_arabic_related_candidate(cat):
    return ' from ' in cat and 'Arabic' in cat


def parse_relation(cat, lemma_names):
    """Parse '<Recipient> <relation phrase> from <Source>' categories.
    Recipient: text before ' terms ' or, for other phrases (learned borrowings, semantic loans ...), the longest
    language name that has a '<name> lemmas' category. Returns dict or None."""
    m = _FROM_RE.match(cat)
    if not m:
        return None
    head, src = m.group('head'), m.group('src')
    t = _TERMS_RE.match(head)
    if t:
        return {'recipient': t.group('rec'), 'relation': t.group('rel'), 'source': src}
    toks = head.split(' ')
    for k in range(len(toks) - 1, 0, -1):
        cand = ' '.join(toks[:k])
        if cand in lemma_names:
            return {'recipient': cand, 'relation': ' '.join(toks[k:]), 'source': src}
    return None


def relation_layer(rel):
    """Short stable layer id for a relation phrase."""
    return re.sub(r'[^a-z0-9]+', '_', rel.lower()).strip('_')


# ════════════════════════════════════════════════════════════════════
# 5b. SINGLE SCAN OF THE INPUT
# ════════════════════════════════════════════════════════════════════

def _want_category(cat):
    return cat.endswith(" lemmas") or cat.endswith(" non-lemma forms") or is_arabic_related_candidate(cat)


def _keep_pages(cat):
    return is_arabic_related_candidate(cat)


def scan_input(input_path):
    """One read of the input. Categories are merged across chunks. Page lists are kept for the Arabic-related
    relation categories only; for '<language> lemmas' and '<language> non-lemma forms' the counts are kept."""
    stats = {}
    cands, lem, nonlem = [], {}, {}
    for c in read_categories(input_path, _keep_pages, stats, want=_want_category):
        cat = c["category"]
        if c["pages"] is not None:
            cands.append(c)
        elif cat.endswith(" non-lemma forms"):
            nonlem[cat[:-len(" non-lemma forms")]] = c
        elif cat.endswith(" lemmas"):
            lem[cat[:-len(" lemmas")]] = c
    return {"stats": stats, "candidates": cands, "lemma": lem, "non_lemma": nonlem}


def derive_totals(scan, names):
    out = {}
    for n in names:
        l, m = scan["lemma"].get(n), scan["non_lemma"].get(n)
        if not (l or m):
            continue
        lv = (l["page_count_source"] or 0) if l else 0
        nv = (m["page_count_source"] or 0) if m else 0
        src = "lemmas+non_lemma" if (l and m) else ("lemmas_only" if l else "non_lemma_only")
        out[n] = {"lemmas": lv, "non_lemma": nv, "total": lv + nv, "source": src}
    return out


def membership_pass(input_path, ids_by_lang):
    """For each language, which of its Arabic-related page ids lie in '<language> lemmas' and in
    '<language> non-lemma forms'. Only those two category families are parsed."""
    target = {}
    for lang in ids_by_lang:
        target[lang + " lemmas"] = (lang, "lemma")
        target[lang + " non-lemma forms"] = (lang, "non_lemma")
    hits = {lang: {"lemma": set(), "non_lemma": set()} for lang in ids_by_lang}
    st = {}
    for r in iter_records(input_path, st, want=lambda c: c in target):
        lang, kind = target[r["category"]]
        ids = ids_by_lang[lang]
        for p in r.get("pages") or []:
            pid = p.get("id")
            if pid in ids:
                hits[lang][kind].add(pid)
    return hits


def parse_candidates(scan):
    """Classify the Arabic-related categories. Returns (outward, inward, unresolved)."""
    lemma_names = set(scan["lemma"])
    outward, inward, unresolved = [], [], []
    for c in scan["candidates"]:
        pr = parse_relation(c["category"], lemma_names)
        if pr is None:
            unresolved.append({**c, "reason": "category text does not parse as '<recipient> <relation> from <source>'"})
            continue
        rec = {**c, **pr, "layer": relation_layer(pr["relation"])}
        src_ar, rec_ar = is_arabic_variety(pr["source"]), is_arabic_variety(pr["recipient"])
        if src_ar and not rec_ar:
            outward.append(rec)
        elif rec_ar and not src_ar:
            inward.append(rec)
        elif src_ar and rec_ar:
            rec["reason"] = "recipient and source are both Arabic varieties"
            outward.append(rec)
        else:
            unresolved.append({**c, **pr, "reason": "'Arabic' occurs in the category but neither recipient nor source is an Arabic variety"})
    return outward, inward, unresolved


# ════════════════════════════════════════════════════════════════════
# 6. VALIDATION SAMPLE
# ════════════════════════════════════════════════════════════════════

def wiktionary_url(title, language):
    return 'https://en.wiktionary.org/wiki/' + quote(title.replace(' ', '_'), safe='') + '#' + quote(language.replace(' ', '_'), safe='')


def build_validation_sample(entries, total=600, min_per_stratum=3, seed=20261123):
    """entries: list of dicts with keys stratum, language, ... Returns list of sampled dicts with stratum_size, sampled_n, weight.
    Proportional allocation with a floor of min_per_stratum (or the whole stratum when smaller)."""
    by = defaultdict(list)
    for e in entries:
        by[e['stratum']].append(e)
    N = sum(len(v) for v in by.values())
    if not N:
        return []
    rng = random.Random(seed)
    alloc = {}
    for s, v in by.items():
        alloc[s] = min(len(v), max(min_per_stratum, round(total * len(v) / N)))
    out = []
    for s in sorted(by):
        v = sorted(by[s], key=lambda e: (e['language'], e['id']))
        pick = rng.sample(v, alloc[s])
        for e in pick:
            row = dict(e)
            row['stratum_size'] = len(v)
            row['sampled_n'] = alloc[s]
            row['weight'] = len(v) / alloc[s]
            out.append(row)
    out.sort(key=lambda r: (r['stratum'], r['language'], r['id']))
    return out


def score_validation_csv(path):
    """Read the annotated sample (column 'verdict': Y / N / U, optional 'stratum', 'weight', 'family') and return precision estimates."""
    rows = []
    with open(path, encoding='utf-8-sig', newline='') as fh:
        for r in csv.DictReader(fh):
            v = (r.get('verdict') or '').strip().upper()
            if v in ('Y', 'N', 'U'):
                rows.append((v, float(r.get('weight') or 1.0), r.get('family') or '', r.get('stratum') or ''))
    res = {'annotated': len(rows), 'Y': sum(1 for r in rows if r[0] == 'Y'), 'N': sum(1 for r in rows if r[0] == 'N'), 'U': sum(1 for r in rows if r[0] == 'U')}
    dec = [r for r in rows if r[0] in ('Y', 'N')]
    if not dec:
        return res

    def est(sub):
        sw = sum(w for _, w, _, _ in sub)
        sy = sum(w for v, w, _, _ in sub if v == 'Y')
        n = len(sub)
        k = sum(1 for v, _, _, _ in sub if v == 'Y')
        neff = (sw ** 2 / sum(w * w for _, w, _, _ in sub)) if sw else 0
        p_w = sy / sw if sw else None
        lo, hi = wilson_interval(p_w * neff, neff) if p_w is not None and neff else (None, None)
        lo_u, hi_u = wilson_interval(k, n)
        return {'decided': n, 'precision_unweighted': k / n, 'wilson95_unweighted': [lo_u, hi_u],
                'precision_weighted': p_w, 'wilson95_weighted_effective_n': [lo, hi], 'effective_n': neff}

    res['overall'] = est(dec)
    fams = defaultdict(list)
    for r in dec:
        fams[r[2]].append(r)
    res['by_family'] = {f: est(v) for f, v in sorted(fams.items())}
    res['note'] = 'U (uncertain) is excluded from precision; report its count. Precision here concerns the Arabic-origin label of the sampled pages only; recall requires an external reference list.'
    return res
