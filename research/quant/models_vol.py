"""Volatility model implementations used by vol_study.py (no third-party GARCH/HMM libraries)."""
import numpy as np
from scipy import optimize, stats
from scipy.special import gammaln


# ---------- GARCH / GJR-GARCH by maximum likelihood ----------
def _gjr_filter(p, r, gjr):
    w, a, b = p[0], p[1], p[2]
    g = p[3] if gjr else 0.0
    n = len(r); h = np.empty(n); h[0] = r.var()
    for t in range(1, n):
        e = r[t - 1]
        h[t] = w + (a + (g if e < 0 else 0.0)) * e * e + b * h[t - 1]
    return h


def _unpack(x, gjr, t_dist):
    # positivity and stationarity through transforms
    w = np.exp(x[0]); a = 1 / (1 + np.exp(-x[1])) * 0.5; b = 1 / (1 + np.exp(-x[2]))
    g = (1 / (1 + np.exp(-x[3])) * 0.5) if gjr else 0.0
    nu = 2.05 + np.exp(x[-1]) if t_dist else None
    return w, a, b, g, nu


def garch_nll(x, r, gjr=False, t_dist=False):
    w, a, b, g, nu = _unpack(x, gjr, t_dist)
    if a + b + g / 2 >= 0.9995:
        return 1e10
    h = _gjr_filter((w, a, b, g), r, True)
    if t_dist:
        z2 = r * r / h
        ll = gammaln((nu + 1) / 2) - gammaln(nu / 2) - 0.5 * np.log((nu - 2) * np.pi * h) \
            - (nu + 1) / 2 * np.log1p(z2 / (nu - 2))
    else:
        ll = -0.5 * (np.log(2 * np.pi * h) + r * r / h)
    return -float(ll.sum())


def garch_fit(r, gjr=False, t_dist=False, x0=None, method="BFGS", maxiter=500):
    k = 3 + (1 if gjr else 0) + (1 if t_dist else 0)
    if x0 is None:
        x0 = np.array([np.log(r.var() * 0.05), -1.5, 1.5] + ([-1.5] if gjr else []) + ([np.log(6.0)] if t_dist else []))
    res = optimize.minimize(garch_nll, x0[:k], args=(r, gjr, t_dist), method=method,
                            options={"maxiter": maxiter} if method != "BFGS" else {"maxiter": maxiter, "gtol": 1e-4})
    return res


def garch_next_var(x, r, gjr=False, t_dist=False):
    w, a, b, g, nu = _unpack(x, gjr, t_dist)
    h = _gjr_filter((w, a, b, g), r, True)
    e = r[-1]
    return w + (a + (g if e < 0 else 0.0)) * e * e + b * h[-1]


# ---------- Merton jump diffusion by maximum likelihood ----------
def merton_nll(x, r, dt=1.0):
    mu, ls, ll, mj, ld = x
    s2 = np.exp(2 * ls); lam = np.exp(ll); d2 = np.exp(2 * ld)
    if lam > 2:
        return 1e10
    k = np.arange(0, 11)
    pk = stats.poisson.pmf(k, lam * dt)
    m = mu * dt + k[None, :] * mj
    v = s2 * dt + k[None, :] * d2
    dens = (pk[None, :] * np.exp(-(r[:, None] - m) ** 2 / (2 * v)) / np.sqrt(2 * np.pi * v)).sum(1)
    return -float(np.log(dens + 1e-300).sum())


def merton_fit(r):
    x0 = np.array([r.mean(), np.log(r.std() * 0.8), np.log(0.05), -0.01 * np.sign(r.std()) * r.std() * 3, np.log(r.std() * 2)])
    res = optimize.minimize(merton_nll, x0, args=(r,), method="Nelder-Mead", options={"maxiter": 3000, "xatol": 1e-6, "fatol": 1e-6})
    mu, ls, ll, mj, ld = res.x
    var = np.exp(2 * ls) + np.exp(ll) * (mj ** 2 + np.exp(2 * ld))
    return var, res


# ---------- Kalman local level ----------
def kalman_local_level(y, q, r):
    n = len(y); x = y[0]; P = 1.0; ll = 0.0; xs = np.empty(n)
    for t in range(n):
        P = P + q
        S = P + r; K = P / S; v = y[t] - x
        ll += -0.5 * (np.log(2 * np.pi * S) + v * v / S)
        x = x + K * v; P = (1 - K) * P; xs[t] = x
    return xs, P, ll


def kalman_fit(y):
    f = lambda z: -kalman_local_level(y, np.exp(z[0]), np.exp(z[1]))[2]
    res = optimize.minimize(f, np.log([0.05, 0.3]), method="BFGS")
    return np.exp(res.x), res


# ---------- 2-state Gaussian HMM by Baum-Welch ----------
def hmm_fit(r, iters=100, seed=0):
    r = np.asarray(r, float); n = len(r)
    mu = np.array([r.mean(), r.mean()]); sd = np.array([r.std() * 0.7, r.std() * 1.6])
    A = np.array([[0.98, 0.02], [0.05, 0.95]]); pi = np.array([0.5, 0.5])
    prev = -np.inf
    for _ in range(iters):
        B = stats.norm.pdf(r[:, None], mu, sd) + 1e-300
        al = np.empty((n, 2)); c = np.empty(n)
        al[0] = pi * B[0]; c[0] = al[0].sum(); al[0] /= c[0]
        for t in range(1, n):
            al[t] = (al[t - 1] @ A) * B[t]; c[t] = al[t].sum(); al[t] /= c[t]
        be = np.empty((n, 2)); be[-1] = 1
        for t in range(n - 2, -1, -1):
            be[t] = (A @ (B[t + 1] * be[t + 1])) / c[t + 1]
        ga = al * be; ga /= ga.sum(1, keepdims=True)
        xi = (al[:-1, :, None] * A[None] * (B[1:] * be[1:])[:, None, :]) / c[1:, None, None]
        A = xi.sum(0) / xi.sum((0, 2))[:, None]
        pi = ga[0]
        w = ga.sum(0); mu = (ga * r[:, None]).sum(0) / w
        sd = np.sqrt((ga * (r[:, None] - mu) ** 2).sum(0) / w) + 1e-8
        ll = np.log(c).sum()
        if ll - prev < 1e-6: break
        prev = ll
    return dict(mu=mu, sd=sd, A=A, pi=pi, filt=al[-1], ll=ll)


def hmm_filter_last(m, r):
    B = stats.norm.pdf(np.asarray(r)[:, None], m["mu"], m["sd"]) + 1e-300
    a = m["pi"] * B[0]; a /= a.sum()
    for t in range(1, len(r)):
        a = (a @ m["A"]) * B[t]; a /= a.sum()
    return a


# ---------- Hurst by DFA ----------
def hurst_dfa(x, scales=(8, 16, 32, 64)):
    x = np.asarray(x, float); y = np.cumsum(x - x.mean()); F = []
    for s in scales:
        n = len(y) // s
        if n < 2: continue
        seg = y[: n * s].reshape(n, s); t = np.arange(s)
        res = []
        for row in seg:
            c = np.polyfit(t, row, 1); res.append(np.mean((row - np.polyval(c, t)) ** 2))
        F.append(np.sqrt(np.mean(res)))
    return float(np.polyfit(np.log(scales[: len(F)]), np.log(F), 1)[0])


# ---------- one-head attention regressor (a tiny transformer), numpy, Adam ----------
class Attention:
    def __init__(self, d_in, d=16, seed=0):
        g = np.random.default_rng(seed); s = 1 / np.sqrt(d_in)
        self.p = {"Wq": g.normal(0, s, (d_in, d)), "Wk": g.normal(0, s, (d_in, d)), "Wv": g.normal(0, s, (d_in, d)),
                  "P": g.normal(0, 0.1, (22, d_in)), "w": g.normal(0, 1 / np.sqrt(d), d), "b": np.zeros(1)}
        self.d = d

    def _fwd(self, X):
        p = self.p; Xp = X + p["P"][None]                  # B,T,din
        q = Xp[:, -1] @ p["Wq"]; K = Xp @ p["Wk"]; V = Xp @ p["Wv"]
        s = np.einsum("btd,bd->bt", K, q) / np.sqrt(self.d)
        s -= s.max(1, keepdims=True); a = np.exp(s); a /= a.sum(1, keepdims=True)
        h = np.einsum("bt,btd->bd", a, V)
        return h @ p["w"] + p["b"][0], (Xp, q, K, V, a, h)

    def predict(self, X):
        return self._fwd(X)[0]

    def fit(self, X, y, epochs=40, bs=64, lr=3e-3, seed=0):
        g = np.random.default_rng(seed); m = {k: 0 * v for k, v in self.p.items()}; v2 = {k: 0 * v for k, v in self.p.items()}
        it = 0
        for _ in range(epochs):
            idx = g.permutation(len(y))
            for i in range(0, len(y), bs):
                j = idx[i:i + bs]; Xb = X[j]; yb = y[j]
                out, (Xp, q, K, V, a, h) = self._fwd(Xb)
                d_out = 2 * (out - yb) / len(yb)
                gr = {"w": h.T @ d_out, "b": np.array([d_out.sum()])}
                dh = d_out[:, None] * self.p["w"][None]
                da = np.einsum("bd,btd->bt", dh, V)
                dV = a[:, :, None] * dh[:, None, :]
                ds = a * (da - (da * a).sum(1, keepdims=True)) / np.sqrt(self.d)
                dK = ds[:, :, None] * q[:, None, :]
                dq = np.einsum("bt,btd->bd", ds, K)
                gr["Wv"] = np.einsum("bti,btd->id", Xp, dV)
                gr["Wk"] = np.einsum("bti,btd->id", Xp, dK)
                gr["Wq"] = Xp[:, -1].T @ dq
                dXp = dV @ self.p["Wv"].T + dK @ self.p["Wk"].T
                dXp[:, -1] += dq @ self.p["Wq"].T
                gr["P"] = dXp.sum(0)
                it += 1
                for k in self.p:                                  # Adam
                    m[k] = 0.9 * m[k] + 0.1 * gr[k]; v2[k] = 0.999 * v2[k] + 0.001 * gr[k] ** 2
                    mh = m[k] / (1 - 0.9 ** it); vh = v2[k] / (1 - 0.999 ** it)
                    self.p[k] -= lr * mh / (np.sqrt(vh) + 1e-8)
        return self
