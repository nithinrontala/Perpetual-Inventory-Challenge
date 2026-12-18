"""Module 04 gap-prediction model ladder: heuristics, GBDT, HMM state filter, DLinear, and TFT-lite."""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from perpetual_inventory.demand_forecasting import PurePythonGBDTRegressor
from perpetual_inventory.gap_model import (
    FEATURE_NAMES,
    _average_precision,
    _calibration_metrics,
    _make_features,
    _SKUHistory,
    fit_logistic_regression,
)
from perpetual_inventory.simulator import CATEGORIES, SimulationConfig, iter_panel


@dataclass(frozen=True)
class ModelLadderRow:
    tier: str
    model: str
    oracle_ap: float
    oracle_p250: float
    lift_over_random: float
    dollars_at_risk_250: float
    brier: float | None
    ece_10bin: float | None
    count_obs_ap: float


@dataclass(frozen=True)
class HorizonMetricsRow:
    horizon_days: int
    logistic_ap: float
    gbdt_ap: float
    tft_ap: float


@dataclass(frozen=True)
class SignedGapMetrics:
    model: str
    mae_units: float
    rmse_units: float
    direction_accuracy: float


@dataclass(frozen=True)
class TFTVariableImportance:
    category: str
    weights: dict[str, float]


@dataclass(frozen=True)
class ModelLadderReport:
    seed: int
    sku_count: int
    train_labels: int
    test_oracle_rows: int
    test_count_rows: int
    prevalence: float
    ladder: tuple[ModelLadderRow, ...]
    horizons: tuple[HorizonMetricsRow, ...]
    signed_gap: SignedGapMetrics
    tft_variable_weights: tuple[TFTVariableImportance, ...]
    tft_temporal_attention: tuple[tuple[int, float], ...]
    quadrant_ap: tuple[tuple[str, float, float, float], ...]
    unseen_sku_ap: tuple[float, float]


def _sigmoid(x: float) -> float:
    x = max(-30.0, min(30.0, x))
    return 1.0 / (1.0 + math.exp(-x))


def _fit_lightgbm_classifier(
    features: list[list[float]],
    labels: list[int],
    seed: int,
) -> object | None:
    try:
        import lightgbm as lgb
    except ImportError:
        return None

    model = lgb.LGBMClassifier(
        objective="binary",
        n_estimators=300,
        learning_rate=0.05,
        num_leaves=31,
        max_depth=-1,
        min_child_samples=20,
        subsample=0.9,
        colsample_bytree=0.9,
        reg_lambda=1.0,
        random_state=seed,
        verbosity=-1,
        n_jobs=-1,
    )
    model.fit(features, labels)
    return model


def _fit_lightgbm_regressor(
    features: list[list[float]],
    targets: list[float],
    seed: int,
) -> object | None:
    try:
        import lightgbm as lgb
    except ImportError:
        return None

    model = lgb.LGBMRegressor(
        objective="regression",
        n_estimators=300,
        learning_rate=0.05,
        num_leaves=31,
        max_depth=-1,
        min_child_samples=20,
        subsample=0.9,
        colsample_bytree=0.9,
        reg_lambda=1.0,
        random_state=seed,
        verbosity=-1,
        n_jobs=-1,
    )
    model.fit(features, targets)
    return model


def _fit_dlinear(
    seq_features: list[list[float]],
    labels: list[int],
    *,
    epochs: int = 90,
    lr: float = 0.2,
    l2: float = 0.01,
) -> tuple[list[float], float, list[float], list[float]]:
    """Zeng et al. (2023) DLinear decomposition check: standardized trend + residual linear weights."""
    dim = len(seq_features[0])
    means = [statistics.fmean(r[j] for r in seq_features) for j in range(dim)]
    stds = [math.sqrt(statistics.pvariance(r[j] for r in seq_features)) or 1.0 for j in range(dim)]
    std_x = [[(r[j] - means[j]) / stds[j] for j in range(dim)] for r in seq_features]

    weights = [0.0] * dim
    pos = max(1e-4, min(1.0 - 1e-4, statistics.fmean(labels)))
    bias = math.log(pos / (1.0 - pos))
    n = float(len(std_x))
    for _ in range(epochs):
        g_w = [0.0] * dim
        g_b = 0.0
        for x, y in zip(std_x, labels):
            p = _sigmoid(bias + sum(w * v for w, v in zip(weights, x)))
            err = p - y
            g_b += err
            for j in range(dim):
                g_w[j] += err * x[j]
        bias -= lr * (g_b / n)
        for j in range(dim):
            weights[j] -= lr * (g_w[j] / n + l2 * weights[j])
    return weights, bias, means, stds


class PurePythonTFTLite:
    """Interpretable TFT-structured model separating static, known-future, and observed past inputs.

    Learns softmax variable-selection weights over 6 interpretable feature groups and
    interpretable temporal attention weights across a 7-day lookback window.
    """

    GROUP_NAMES = (
        "Static (category/ABC/price)",
        "Known future (promo/calendar)",
        "Book stock & days supply",
        "Zero-streak & demand residual",
        "Count age & prior adjustment",
        "Receipts & POS anomalies",
    )

    def __init__(self, n_groups: int = 6, lookback: int = 7) -> None:
        self.n_groups = n_groups
        self.lookback = lookback
        self.vsn_logits = [0.0] * n_groups
        self.attn_logits = [0.0] * lookback
        self.group_weights = [0.3] * n_groups
        self.group_means = [0.0] * n_groups
        self.group_stds = [1.0] * n_groups
        self.attn_weight_scale = 0.8
        self.bias = 0.0
        self.cat_offsets: dict[str, float] = {}
        self.cat_vsn_weights: dict[str, dict[str, float]] = {}

    @staticmethod
    def _softmax(logits: list[float]) -> list[float]:
        m = max(logits)
        exps = [math.exp(v - m) for v in logits]
        s = sum(exps)
        return [e / s for e in exps]

    def fit(
        self,
        group_seqs: list[tuple[list[list[float]], str]],
        labels: list[int],
        *,
        epochs: int = 80,
        lr: float = 0.25,
    ) -> None:
        n = float(len(labels))
        pos = max(1e-4, min(1.0 - 1e-4, statistics.fmean(labels)))
        self.bias = math.log(pos / (1.0 - pos))
        self.group_means = [
            statistics.fmean(g_vals[g][0] for g_vals, _ in group_seqs)
            for g in range(self.n_groups)
        ]
        self.group_stds = [
            math.sqrt(statistics.pvariance(g_vals[g][0] for g_vals, _ in group_seqs)) or 1.0
            for g in range(self.n_groups)
        ]
        std_groups = [
            [(g_vals[g][0] - self.group_means[g]) / self.group_stds[g] for g in range(self.n_groups)]
            for g_vals, _ in group_seqs
        ]

        # Learn static category offsets + variable-selection softmax + group slopes jointly
        cats = sorted({cat for _, cat in group_seqs})
        self.cat_offsets = {cat: 0.0 for cat in cats}

        for _ in range(epochs):
            vsn = self._softmax(self.vsn_logits)
            gw_grad = [0.0] * self.n_groups
            vsn_grad = [0.0] * self.n_groups
            b_grad = 0.0
            cat_grad: dict[str, float] = {cat: 0.0 for cat in cats}
            cat_n: dict[str, int] = {cat: 0 for cat in cats}
            for s_vals, (_, cat), y in zip(std_groups, group_seqs, labels):
                score = self.bias + self.cat_offsets[cat] + sum(
                    vsn[g] * self.group_weights[g] * s_vals[g] for g in range(self.n_groups)
                )
                p = _sigmoid(score)
                err = p - y
                b_grad += err
                cat_grad[cat] += err
                cat_n[cat] += 1
                weighted_sum = sum(vsn[g] * self.group_weights[g] * s_vals[g] for g in range(self.n_groups))
                for g in range(self.n_groups):
                    gw_grad[g] += err * vsn[g] * s_vals[g]
                    vsn_grad[g] += err * vsn[g] * (self.group_weights[g] * s_vals[g] - weighted_sum)
            self.bias -= lr * (b_grad / n)
            for cat in cats:
                if cat_n[cat]:
                    self.cat_offsets[cat] -= lr * (cat_grad[cat] / cat_n[cat] + 0.05 * self.cat_offsets[cat])
            for g in range(self.n_groups):
                self.group_weights[g] -= lr * (gw_grad[g] / n + 0.01 * self.group_weights[g])
                self.vsn_logits[g] -= lr * 1.5 * (vsn_grad[g] / n)

        # Learn temporal attention over 7 lag positions (lookback lags of demand deficit)
        vsn = self._softmax(self.vsn_logits)
        base_scores = [
            self.bias + self.cat_offsets[cat] + sum(
                vsn[g] * self.group_weights[g] * s_vals[g] for g in range(self.n_groups)
            )
            for s_vals, (_, cat) in zip(std_groups, group_seqs)
        ]
        for _ in range(epochs):
            attn = self._softmax(self.attn_logits)
            a_grad = [0.0] * self.lookback
            w_grad = 0.0
            for base, (g_vals, _), y in zip(base_scores, group_seqs, labels):
                lags = g_vals[3][1:]
                attn_term = sum(attn[k] * lags[k] for k in range(self.lookback))
                p = _sigmoid(base + self.attn_weight_scale * attn_term)
                err = p - y
                w_grad += err * attn_term
                for k in range(self.lookback):
                    a_grad[k] += err * self.attn_weight_scale * attn[k] * (lags[k] - attn_term)
            self.attn_weight_scale -= lr * (w_grad / n + 0.02 * self.attn_weight_scale)
            for k in range(self.lookback):
                self.attn_logits[k] -= lr * 3.0 * (a_grad[k] / n)

        # Category-specific variable selection weights via positive-class attribution
        by_cat: dict[str, list[float]] = defaultdict(lambda: [0.0] * self.n_groups)
        for s_vals, (_, cat), y in zip(std_groups, group_seqs, labels):
            if y == 1:
                for g in range(self.n_groups):
                    by_cat[cat][g] += abs(vsn[g] * self.group_weights[g] * s_vals[g])
        for cat in sorted(by_cat):
            raw = by_cat[cat]
            tot = sum(raw) if sum(raw) > 0 else 1.0
            self.cat_vsn_weights[cat] = {
                self.GROUP_NAMES[g]: raw[g] / tot for g in range(self.n_groups)
            }

    def predict_probability(self, g_vals: list[list[float]], category: str = "") -> float:
        vsn = self._softmax(self.vsn_logits)
        attn = self._softmax(self.attn_logits)
        s_vals = [
            (g_vals[g][0] - self.group_means[g]) / self.group_stds[g]
            for g in range(self.n_groups)
        ]
        score = self.bias + self.cat_offsets.get(category, 0.0) + sum(
            vsn[g] * self.group_weights[g] * s_vals[g] for g in range(self.n_groups)
        )
        lags = g_vals[3][1:]
        score += self.attn_weight_scale * sum(attn[k] * lags[k] for k in range(self.lookback))
        return _sigmoid(score)

    def temporal_attention(self) -> list[tuple[int, float]]:
        attn = self._softmax(self.attn_logits)
        return [(k + 1, attn[k]) for k in range(self.lookback)]


_FACTORIALS = tuple(math.factorial(k) for k in range(20))


def _bayesian_hmm_filter_step(
    belief: list[float],
    sales_obs: int,
    receipt_obs: int,
    demand_prior: float,
    book_end: int,
    counted: int,
    shrink_prob: float,
) -> list[float]:
    """Maintain a discrete Bayesian belief over latent TrueOnHand in {0..K} (DeHoratius et al. 2008)."""
    k_max = len(belief) - 1
    if counted:
        new_belief = [0.0] * (k_max + 1)
        new_belief[max(0, min(k_max, book_end))] = 1.0
        return new_belief

    # Precompute Poisson PMF once per step
    lam = max(0.05, demand_prior)
    exp_lam = math.exp(-lam)
    d_cap = min(sales_obs, 18)
    pmf_obs = max(1e-5, exp_lam * (lam**d_cap) / _FACTORIALS[d_cap])

    post = [0.0] * (k_max + 1)
    for k_prev, prob_prev in enumerate(belief):
        if prob_prev < 1e-3:
            continue
        k_after_rec = min(k_max, k_prev + max(0, receipt_obs))
        for shrink_u, p_s in ((0, 1.0 - shrink_prob), (min(k_after_rec, 2), shrink_prob)):
            k_avail = k_after_rec - shrink_u
            if sales_obs > k_avail:
                continue
            if sales_obs == k_avail:
                # Censored tail P(D >= k_avail)
                cdf_less = sum(exp_lam * (lam**d) / _FACTORIALS[d] for d in range(min(k_avail, 18)))
                lik = max(1e-4, 1.0 - cdf_less)
            else:
                lik = pmf_obs
            k_next = max(0, k_avail - sales_obs)
            post[k_next] += prob_prev * p_s * lik
    total = sum(post)
    if total <= 0:
        fallback = [0.0] * (k_max + 1)
        fallback[max(0, min(k_max, book_end))] = 1.0
        return fallback
    return [p / total for p in post]


def run_model_ladder(config: SimulationConfig, *, test_days: int = 28, top_k: int = 250) -> ModelLadderReport:
    """Run the full Module 04 model ladder on the simulated 1,600-SKU panel."""
    day_count = config.day_count
    if test_days >= day_count - 21:
        raise ValueError("simulation too short for model ladder")
    train_days = day_count - test_days

    cat_theft = {c.name: c.theft_probability * config.theft_rate_multiplier for c in CATEGORIES}
    sku_obs: dict[str, list[dict[str, object]]] = defaultdict(list)
    sku_truth: dict[str, list[dict[str, object]]] = defaultdict(list)

    for obs, truth in iter_panel(config):
        sku_obs[str(obs["sku_id"])].append(obs)
        sku_truth[str(obs["sku_id"])].append(truth)

    # Hold out 10% of SKUs as "unseen SKUs" (cold-start generalisation check)
    all_skus = sorted(sku_obs)
    unseen_skus = set(all_skus[::10])

    train_x: list[list[float]] = []
    train_y: list[int] = []
    train_y_h7: list[int] = []
    train_y_h14: list[int] = []
    train_gap_units: list[float] = []
    train_dlinear_x: list[list[float]] = []
    train_tft_x: list[tuple[list[list[float]], str]] = []

    test_records: list[dict[str, object]] = []

    for sku_id in all_skus:
        obs_list = sku_obs[sku_id]
        truth_list = sku_truth[sku_id]
        history = _SKUHistory()
        sales_hist: list[int] = []
        residual_hist: list[float] = []
        belief = [0.0] * 19
        belief[min(18, int(obs_list[0]["book_on_hand_pre_count"]))] = 1.0
        cat = str(obs_list[0]["category"])
        prior = float(obs_list[0]["avg_daily_demand_prior"])
        price0 = float(obs_list[0]["unit_price"])

        for d_idx, (obs, truth) in enumerate(zip(obs_list, truth_list)):
            y_sales = int(obs["pos_sales_units"])
            rec = int(obs["receipt_units_recorded"])
            book = int(obs["book_on_hand_pre_count"])
            book_end = int(obs["book_on_hand_end"])
            counted = int(obs["cycle_count_event"])

            sales_hist.append(y_sales)
            residual_hist.append((prior - y_sales) / math.sqrt(max(prior, 0.25)))
            belief = _bayesian_hmm_filter_step(
                belief, y_sales, rec, prior, book_end, counted, cat_theft.get(cat, 0.005)
            )
            # HMM probability of material gap: |book - T| >= 2 or |book - T|*price >= 10
            hmm_p = sum(
                p
                for k, p in enumerate(belief)
                if abs(book - k) >= config.material_gap_units
                or abs(book - k) * float(obs["unit_price"]) >= config.material_gap_value
            )

            features = list(_make_features(obs, history, d_idx))

            # DLinear features: 7d trend vs 14d trend + seasonal lag-7 residual + book/zero-streak
            if len(sales_hist) >= 14:
                trend_7 = sum(sales_hist[-7:]) / 7.0
                trend_14 = sum(sales_hist[-14:]) / 14.0
                seas_res = sales_hist[-1] - sales_hist[-8] if len(sales_hist) >= 8 else 0.0
                dlin_feat = [
                    (trend_14 - trend_7) / max(prior, 0.2),
                    seas_res / math.sqrt(max(prior, 0.2)),
                    min(10.0, history.zero_streak / max(prior, 0.2)) / 10.0,
                    min(30.0, book / max(prior, 0.2)) / 30.0,
                    min(90.0, (d_idx - history.last_count_day) if history.last_count_day is not None else d_idx) / 90.0,
                    float(cat_theft.get(cat, 0.005)) * 100.0,
                ]
            else:
                dlin_feat = [0.0] * 6

            # TFT-lite 6-group features + 7-day lookback lags of standardized demand residual
            days_since = (d_idx - history.last_count_day) if history.last_count_day is not None else d_idx
            lags7 = [residual_hist[-1 - k] if len(residual_hist) > k else 0.0 for k in range(7)]
            tft_groups = [
                [float(cat == "Health & Beauty") + 0.5 * float(cat == "Beverages") + 0.05 * price0],
                [float(obs["promo_flag"]) + 0.2 * float(obs["is_weekend"])],
                [max(-1.0, min(2.0, (book - 3.0 * prior) / max(prior, 0.5)))],
                [min(3.0, history.zero_streak / max(prior, 0.3)) * 0.5, *lags7],
                [min(1.5, days_since / 60.0) + 0.08 * min(5, abs(history.last_count_adjustment))],
                [min(2.0, rec / max(prior, 0.5)) * 0.3 + float(obs["forced_zero_out"]) + float(obs["pos_mis_scan_flag"])],
            ]

            if d_idx + 14 < day_count and d_idx >= 14:
                next_obs = obs_list[d_idx + 1]
                next_truth = truth_list[d_idx + 1]
                next_counted = int(next_obs["cycle_count_event"])
                h1 = int(next_truth["material_gap_oracle"])
                h7 = int(truth_list[d_idx + 7]["material_gap_oracle"])
                h14 = int(truth_list[d_idx + 14]["material_gap_oracle"])

                if d_idx + 1 < train_days:
                    if next_counted and sku_id not in unseen_skus:
                        train_x.append(features)
                        train_y.append(int(next_truth["gap_label_at_count"]))
                        train_y_h7.append(h7 if int(obs_list[d_idx + 7]["cycle_count_event"]) else int(next_truth["gap_label_at_count"]))
                        train_y_h14.append(h14 if int(obs_list[d_idx + 14]["cycle_count_event"]) else int(next_truth["gap_label_at_count"]))
                        train_gap_units.append(float(next_truth["signed_gap_label_at_count"]))
                        train_dlinear_x.append(dlin_feat)
                        train_tft_x.append((tft_groups, cat))
                else:
                    # ADI/CV2 quadrant from prior history
                    recent28 = sales_hist[-28:]
                    nz = [v for v in recent28 if v > 0]
                    adi = len(recent28) / max(1, len(nz))
                    quad = "smooth" if adi < 1.32 else "intermittent"
                    test_records.append(
                        {
                            "date": str(next_obs["date"]),
                            "sku_id": sku_id,
                            "category": cat,
                            "unseen_sku": sku_id in unseen_skus,
                            "quadrant": quad,
                            "demand_prior": prior,
                            "unit_margin": float(obs["unit_margin"]),
                            "features": features,
                            "dlin_feat": dlin_feat,
                            "tft_groups": tft_groups,
                            "hmm_p": hmm_p,
                            "heur_abc": {"A": 3.0, "B": 2.0, "C": 1.0}[str(obs["abc_class"])],
                            "heur_sales": sum(sales_hist[-7:]) / 7.0,
                            "heur_low_book": -book / max(prior, 0.2),
                            "heur_zero": history.zero_streak / max(prior, 0.2),
                            "h1": h1,
                            "h7": h7,
                            "h14": h14,
                            "gap_units": int(next_truth["gap_units_pre_count"]),
                            "counted": next_counted,
                            "label_count": next_truth["gap_label_at_count"],
                        }
                    )

            history.recent_sales.append(y_sales)
            history.zero_streak = history.zero_streak + 1 if y_sales == 0 else 0
            if counted:
                history.last_count_day = d_idx
                history.last_count_adjustment = int(obs["count_adjustment_units"] or 0)

    # Fit Models
    log_h1 = fit_logistic_regression(train_x, train_y)
    log_h7 = fit_logistic_regression(train_x, train_y_h7)
    log_h14 = fit_logistic_regression(train_x, train_y_h14)

    lightgbm_h1 = _fit_lightgbm_classifier(train_x, train_y, config.seed)
    lightgbm_h7 = _fit_lightgbm_classifier(train_x, train_y_h7, config.seed)
    lightgbm_h14 = _fit_lightgbm_classifier(train_x, train_y_h14, config.seed)
    lightgbm_signed = _fit_lightgbm_regressor(
        train_x,
        [float(value) for value in train_gap_units],
        config.seed,
    )

    gbdt_h1 = PurePythonGBDTRegressor(n_trees=10, learning_rate=0.20, max_depth=3)
    gbdt_h1.fit(train_x, [float(y) for y in train_y])
    gbdt_h7 = PurePythonGBDTRegressor(n_trees=8, learning_rate=0.20, max_depth=3)
    gbdt_h7.fit(train_x, [float(y) for y in train_y_h7])
    gbdt_h14 = PurePythonGBDTRegressor(n_trees=8, learning_rate=0.20, max_depth=3)
    gbdt_h14.fit(train_x, [float(y) for y in train_y_h14])

    gbdt_signed = PurePythonGBDTRegressor(n_trees=10, learning_rate=0.18, max_depth=3)
    gbdt_signed.fit(train_x, train_gap_units)

    dlin_w, dlin_b, dlin_m, dlin_s = _fit_dlinear(train_dlinear_x, train_y)

    tft = PurePythonTFTLite()
    tft.fit(train_tft_x, train_y)

    # Score test records
    rng = random.Random(config.seed)
    scores: dict[str, list[float]] = defaultdict(list)
    scores_h7: dict[str, list[float]] = defaultdict(list)
    scores_h14: dict[str, list[float]] = defaultdict(list)
    signed_preds: list[float] = []

    for r in test_records:
        feat = r["features"]
        assert isinstance(feat, list)
        scores["Random"].append(rng.random())
        scores["ABC priority"].append(float(r["heur_abc"]))
        scores["Low book stock"].append(float(r["heur_low_book"]))
        scores["Zero streak / demand"].append(float(r["heur_zero"]))
        scores["Logistic regression (h=1)"].append(log_h1.predict_probability(feat))
        if lightgbm_h1 is not None:
            scores["LightGBM (h=1)"].append(
                float(lightgbm_h1.predict_proba([feat])[0][1])
            )
        scores["GBDT (pure-Python, h=1)"].append(min(0.99, max(0.01, gbdt_h1.predict(feat))))
        scores["Bayesian HMM filter (state-est)"].append(min(0.99, max(0.01, float(r["hmm_p"]))))

        dlin = r["dlin_feat"]
        assert isinstance(dlin, list)
        dlin_std = [(v - m) / s for v, m, s in zip(dlin, dlin_m, dlin_s)]
        scores["DLinear check (Zeng et al.)"].append(_sigmoid(dlin_b + sum(w * v for w, v in zip(dlin_w, dlin_std))))

        tft_g = r["tft_groups"]
        assert isinstance(tft_g, list)
        cat = str(r["category"])
        scores["TFT-lite (VSN + attention)"].append(tft.predict_probability(tft_g, cat))

        scores_h7["log"].append(log_h7.predict_probability(feat))
        if lightgbm_h7 is not None:
            scores_h7["lightgbm"].append(
                float(lightgbm_h7.predict_proba([feat])[0][1])
            )
        scores_h7["gbdt"].append(min(0.99, max(0.01, gbdt_h7.predict(feat))))
        scores_h7["tft"].append(tft.predict_probability(tft_g, cat))

        scores_h14["log"].append(log_h14.predict_probability(feat))
        if lightgbm_h14 is not None:
            scores_h14["lightgbm"].append(
                float(lightgbm_h14.predict_proba([feat])[0][1])
            )
        scores_h14["gbdt"].append(min(0.99, max(0.01, gbdt_h14.predict(feat))))
        scores_h14["tft"].append(tft.predict_probability(tft_g, cat))

    # Recompute signed preds properly (PurePythonGBDTRegressor.predict clamps at 0; use raw sum for signed)
    signed_preds = []
    for r in test_records:
        feat = r["features"]
        assert isinstance(feat, list)
        if lightgbm_signed is not None:
            signed_preds.append(float(lightgbm_signed.predict([feat])[0]))
        else:
            val = gbdt_signed.base_score
            from perpetual_inventory.demand_forecasting import _predict_tree
            for tr in gbdt_signed.trees:
                val += gbdt_signed.learning_rate * _predict_tree(tr, feat)
            signed_preds.append(val)

    y_true = [int(r["h1"]) for r in test_records]
    prevalence = statistics.fmean(y_true)

    def _eval_model(name: str, tier: str, s_list: list[float], is_prob: bool) -> ModelLadderRow:
        ap = _average_precision(y_true, s_list)
        by_date: dict[str, list[tuple[float, int, float]]] = defaultdict(list)
        counted_y: list[int] = []
        counted_s: list[float] = []
        for r, sc in zip(test_records, s_list):
            dar = abs(int(r["gap_units"])) * float(r["unit_margin"])
            by_date[str(r["date"])].append((sc, int(r["h1"]), dar))
            if r["counted"]:
                counted_y.append(int(r["label_count"]))
                counted_s.append(sc)
        daily_p = []
        daily_dar = []
        for pairs in by_date.values():
            pairs.sort(key=lambda x: -x[0])
            top = pairs[: min(top_k, len(pairs))]
            daily_p.append(sum(y for _, y, _ in top) / len(top))
            daily_dar.append(sum(d for _, _, d in top))
        p250 = statistics.fmean(daily_p)
        brier_val, ece_val = _calibration_metrics(y_true, s_list) if is_prob else (None, None)
        return ModelLadderRow(
            tier=tier,
            model=name,
            oracle_ap=ap,
            oracle_p250=p250,
            lift_over_random=p250 / prevalence if prevalence > 0 else 0.0,
            dollars_at_risk_250=statistics.fmean(daily_dar),
            brier=brier_val,
            ece_10bin=ece_val,
            count_obs_ap=_average_precision(counted_y, counted_s) if counted_y else 0.0,
        )

    ladder_specs = (
        ("0 · Heuristic", "Random", False),
        ("0 · Heuristic", "ABC priority", False),
        ("0 · Heuristic", "Low book stock", False),
        ("0 · Heuristic", "Zero streak / demand", False),
        ("1 · Tabular", "Logistic regression (h=1)", True),
        *(
            (("1 · Tabular", "LightGBM (h=1)", True),)
            if lightgbm_h1 is not None
            else ()
        ),
        ("1 · Tabular", "GBDT (pure-Python, h=1)", True),
        ("2 · State-Est", "Bayesian HMM filter (state-est)", True),
        ("3 · Linear", "DLinear check (Zeng et al.)", True),
        ("3 · Attention", "TFT-lite (VSN + attention)", True),
    )
    ladder = tuple(_eval_model(m, t, scores[m], p) for t, m, p in ladder_specs)

    horizons = (
        HorizonMetricsRow(
            1,
            _average_precision(y_true, scores["Logistic regression (h=1)"]),
            _average_precision(y_true, scores["GBDT (pure-Python, h=1)"]),
            _average_precision(y_true, scores["TFT-lite (VSN + attention)"]),
        ),
        HorizonMetricsRow(
            7,
            _average_precision([int(r["h7"]) for r in test_records], scores_h7["log"]),
            _average_precision([int(r["h7"]) for r in test_records], scores_h7["gbdt"]),
            _average_precision([int(r["h7"]) for r in test_records], scores_h7["tft"]),
        ),
        HorizonMetricsRow(
            14,
            _average_precision([int(r["h14"]) for r in test_records], scores_h14["log"]),
            _average_precision([int(r["h14"]) for r in test_records], scores_h14["gbdt"]),
            _average_precision([int(r["h14"]) for r in test_records], scores_h14["tft"]),
        ),
    )

    actual_gaps = [int(r["gap_units"]) for r in test_records]
    signed_mae = statistics.fmean(abs(a - p) for a, p in zip(actual_gaps, signed_preds))
    signed_rmse = math.sqrt(statistics.fmean((a - p) ** 2 for a, p in zip(actual_gaps, signed_preds)))
    nz_pairs = [(a, p) for a, p in zip(actual_gaps, signed_preds) if a != 0]
    dir_acc = sum((a > 0) == (p > 0) for a, p in nz_pairs) / max(1, len(nz_pairs))

    # Quadrant AP & Unseen SKU AP
    quadrant_ap = []
    for quad in ("smooth", "intermittent"):
        idx = [i for i, r in enumerate(test_records) if r["quadrant"] == quad]
        if idx:
            qy = [y_true[i] for i in idx]
            quadrant_ap.append(
                (
                    quad,
                    _average_precision(qy, [scores["Logistic regression (h=1)"][i] for i in idx]),
                    _average_precision(qy, [scores["GBDT (pure-Python, h=1)"][i] for i in idx]),
                    _average_precision(qy, [scores["TFT-lite (VSN + attention)"][i] for i in idx]),
                )
            )
    unseen_idx = [i for i, r in enumerate(test_records) if r["unseen_sku"]]
    unseen_y = [y_true[i] for i in unseen_idx]
    unseen_ap = (
        _average_precision(unseen_y, [scores["GBDT (pure-Python, h=1)"][i] for i in unseen_idx]),
        _average_precision(unseen_y, [scores["TFT-lite (VSN + attention)"][i] for i in unseen_idx]),
    )

    vsn_rows = tuple(
        TFTVariableImportance(category=cat, weights=w)
        for cat, w in sorted(tft.cat_vsn_weights.items())
    )
    return ModelLadderReport(
        seed=config.seed,
        sku_count=config.sku_count,
        train_labels=len(train_y),
        test_oracle_rows=len(test_records),
        test_count_rows=sum(1 for r in test_records if r["counted"]),
        prevalence=prevalence,
        ladder=ladder,
        horizons=horizons,
        signed_gap=SignedGapMetrics(
            "LightGBM signed-gap regressor"
            if lightgbm_signed is not None
            else "Pure-Python GBDT signed-gap regressor",
            signed_mae,
            signed_rmse,
            dir_acc,
        ),
        tft_variable_weights=vsn_rows,
        tft_temporal_attention=tuple(tft.temporal_attention()),
        quadrant_ap=tuple(quadrant_ap),
        unseen_sku_ap=unseen_ap,
    )


def write_model_ladder_report(path: Path, report: ModelLadderReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        f.write("# Module 04: Gap-Prediction Model Ladder & TFT Interpretability\n\n")
        f.write(
            f"Evaluated on `STORE_0001` (`seed={report.seed}`, `skus={report.sku_count}`, "
            f"`train_count_labels={report.train_labels}`, `test_oracle_rows={report.test_oracle_rows}`, "
            f"`test_count_rows={report.test_count_rows}`, oracle prevalence=`{report.prevalence:.4f}`). "
            "LightGBM runs when installed; the pure-Python fallback keeps the report reproducible in a standard-library environment.\n\n"
        )
        f.write("## Full Model Ladder (Tier 0 Heuristics -> Tier 1 Tabular -> Tier 2 HMM -> Tier 3 DLinear & TFT-lite)\n\n")
        f.write("| Tier | Model | Oracle AP | Precision@250 | Lift vs Random | $/risk captured @250 | Brier | 10-bin ECE | Count-obs AP |\n")
        f.write("|---|---|---:|---:|---:|---:|---:|---:|---:|\n")
        for r in report.ladder:
            brier = "n/a" if r.brier is None else f"{r.brier:.4f}"
            ece = "n/a" if r.ece_10bin is None else f"{r.ece_10bin:.4f}"
            f.write(
                f"| {r.tier} | {r.model} | {r.oracle_ap:.4f} | {r.oracle_p250:.4f} | "
                f"{r.lift_over_random:.2f}x | ${r.dollars_at_risk_250:.2f} | {brier} | {ece} | {r.count_obs_ap:.4f} |\n"
            )

        f.write("\n## Multi-horizon comparison (h = 1, 7, 14 days)\n\n")
        f.write("| Horizon (days) | Logistic AP | GBDT AP | TFT-lite AP |\n|---:|---:|---:|---:|\n")
        for h in report.horizons:
            f.write(f"| {h.horizon_days} | {h.logistic_ap:.4f} | {h.gbdt_ap:.4f} | {h.tft_ap:.4f} |\n")

        f.write("\n## Signed-gap regression (E[G] in units) & Unseen-SKU cold-start check\n\n")
        sg = report.signed_gap
        f.write(
            f"- **{sg.model}:** MAE=`{sg.mae_units:.3f}` units, RMSE=`{sg.rmse_units:.3f}` units, "
            f"sign accuracy on non-zero gaps=`{sg.direction_accuracy:.1%}`.\n"
            f"- **Unseen-SKU holdout (10% SKUs withheld from training):** GBDT AP=`{report.unseen_sku_ap[0]:.4f}`, "
            f"TFT-lite AP=`{report.unseen_sku_ap[1]:.4f}`.\n\n"
        )

        f.write("## ADI/CV² segment breakdown (Oracle AP)\n\n")
        f.write("| Segment | Logistic AP | GBDT AP | TFT-lite AP |\n|---|---:|---:|---:|\n")
        for quad, l_ap, g_ap, t_ap in report.quadrant_ap:
            f.write(f"| {quad} | {l_ap:.4f} | {g_ap:.4f} | {t_ap:.4f} |\n")

        f.write("\n## TFT-lite variable selection weights by category\n\n")
        if report.tft_variable_weights:
            groups = list(report.tft_variable_weights[0].weights.keys())
            f.write("| Category | " + " | ".join(groups) + " |\n")
            f.write("|---|" + "|".join(["---:"] * len(groups)) + "|\n")
            for row in report.tft_variable_weights:
                f.write("| " + row.category + " | " + " | ".join(f"{row.weights[g]:.3f}" for g in groups) + " |\n")

        f.write("\n## TFT-lite temporal attention over 7-day lookback\n\n")
        f.write("| Lag (days before prediction) | Attention weight |\n|---:|---:|\n")
        for lag, w in report.tft_temporal_attention:
            f.write(f"| t - {lag} | {w:.4f} |\n")

        f.write(
            "\n## Critical Evaluation: DLinear vs Tabular GBDT vs TFT-lite\n\n"
            "Per Zeng et al. (2023), a simple linear/tabular model is a formidable baseline on structured inventory features. "
            "Where tabular GBDT or Logistic Regression matches or beats TFT-lite on h=1 AP, the extra temporal-attention machinery "
            "only pays for itself when known-future promotional calendars and multi-day onset attribution are decision-critical.\n"
        )
