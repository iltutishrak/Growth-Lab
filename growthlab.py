"""
growthlab.py

The simplest thing I could write that actually thinks about growth on a
usage-based AI API platform, end to end, in one file you can read top to bottom.

There are three pieces, and they build on each other:

  1. a funnel + cohort simulator   (signup -> first call -> activation -> paid -> expansion)
  2. an A/B experiment evaluator   (frequentist + Bayesian + a "did you even power this" check)
  3. a Claude-powered analyst       (turns the numbers into a written growth brief)

The whole point is the third piece. A dashboard tells you what moved. A growth
PM has to say what to do about it and why, in prose a team can act on. That last
hop is where a frontier model earns its seat: the code produces a structured
snapshot, Claude writes the brief, a human edits and owns it.

No dependencies. Pure standard library. random.betavariate gives us Bayesian
sampling and math.erf gives us the normal CDF, so there is nothing to install and
nothing hidden. If you set ANTHROPIC_API_KEY the analyst calls Claude for real,
otherwise it falls back to a transparent rule-based brief so this always runs.

    python3 growthlab.py

That's it. Go read the code.
"""

from __future__ import annotations

import json
import math
import os
import random
import textwrap
from dataclasses import dataclass, field


# ============================================================================ #
#  PART 1 - THE FUNNEL
#
#  A developer signs up, maybe makes a first successful API call, maybe sticks
#  around (activation), maybe starts paying, then expands or churns. We model
#  that as a cascade of probabilities, one acquisition channel at a time. The
#  trick that keeps it honest: each channel carries a single `quality` score
#  that modulates every stage, so you cannot quietly hand-tune a different
#  conversion rate per stage to get the answer you wanted.
# ============================================================================ #

@dataclass(frozen=True)
class Channel:
    name: str
    signups: int
    quality: float   # 0..1 multiplier on baseline conversion; intent-rich -> higher
    cac: float        # fully loaded cost per signup, USD


CHANNELS = [
    Channel("docs_seo",          signups=4200, quality=0.95, cac=4.0),
    Channel("organic_referral",  signups=2600, quality=1.00, cac=2.0),
    Channel("content_devrel",    signups=1800, quality=0.85, cac=11.0),
    Channel("paid_search",       signups=2000, quality=0.55, cac=38.0),
    Channel("marketplace",       signups=1400, quality=0.70, cac=16.0),
]


@dataclass(frozen=True)
class Tier:
    name: str
    floor: float          # platform / commit fee per month
    share: float          # fraction of payers who land here
    usage: float          # month-1 usage spend on top of the floor
    margin: float         # gross margin after inference COGS (resale is thin)


# A barbell, like real developer platforms: a wide base of small self-serve
# spenders and a tiny tail of enterprise whales that carry the revenue.
TIERS = [
    Tier("build",      floor=0.0,    share=0.75, usage=55.0,   margin=0.45),
    Tier("scale",      floor=0.0,    share=0.20, usage=720.0,  margin=0.55),
    Tier("enterprise", floor=2500.0, share=0.05, usage=9000.0, margin=0.65),
]


@dataclass
class Funnel:
    # the cascade, as baseline probabilities (channel quality scales each one)
    p_first_call: float = 0.62
    p_activation: float = 0.45
    p_paid: float = 0.06
    monthly_churn: float = 0.030
    monthly_expansion: float = 0.040
    horizon_months: int = 24


@dataclass
class Result:
    signups: int
    first_call: int
    activated: int
    paid: int
    blended_cac: float
    activation_rate: float
    free_to_paid: float
    month1_mrr: float
    nrr: float
    ltv_margin: float        # gross-margin LTV per paying dev, not topline
    ltv_cac: float
    payback_months: float    # on margin, not topline
    revenue_curve: list[float] = field(default_factory=list)

    def headline(self) -> dict[str, str]:
        return {
            "activation_rate":     f"{self.activation_rate:.1%}",
            "free_to_paid":        f"{self.free_to_paid:.1%}",
            "blended_CAC":         f"${self.blended_cac:,.0f}",
            "month1_MRR":          f"${self.month1_mrr:,.0f}",
            "NRR_at_horizon":      f"{self.nrr:.0%}",
            "LTV_margin_per_paid": f"${self.ltv_margin:,.0f}",
            "LTV:CAC":             f"{self.ltv_cac:.1f}x",
            "CAC_payback":         f"{self.payback_months:.1f} mo",
        }


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def simulate(channels=CHANNELS, f=Funnel(), tiers=TIERS, seed=7) -> Result:
    rng = random.Random(seed)
    signups = sum(c.signups for c in channels)
    spend = sum(c.signups * c.cac for c in channels)

    # Walk each channel through the cascade. We sample developer by developer so
    # channel mix actually matters: a cheap-but-low-quality channel drags the
    # blended numbers exactly the way it would in real life.
    first_call = activated = paid = 0
    for c in channels:
        fc = sum(1 for _ in range(c.signups) if rng.random() < clamp(f.p_first_call * c.quality))
        ac = sum(1 for _ in range(fc)         if rng.random() < clamp(f.p_activation * c.quality))
        pd = sum(1 for _ in range(ac)         if rng.random() < clamp(f.p_paid * c.quality))
        first_call += fc; activated += ac; paid += pd

    blended_cac = spend / paid if paid else float("inf")

    # Topline ARPA and gross-margin ARPA. We do payback and LTV on MARGIN, because
    # reselling inference is thin-margin and topline payback is a flattering lie.
    arpa0 = sum(t.share * (t.floor + t.usage) for t in tiers)
    margin_arpa0 = sum(t.share * (t.floor + t.usage) * t.margin for t in tiers)

    # Roll the cohort forward: retained logos expand, churned logos leave.
    retained, arpa, marpa = float(paid), arpa0, margin_arpa0
    revenue, margin_rev = [], []
    for _ in range(f.horizon_months):
        revenue.append(retained * arpa)
        margin_rev.append(retained * marpa)
        retained *= (1 - f.monthly_churn)
        arpa *= (1 + f.monthly_expansion)
        marpa *= (1 + f.monthly_expansion)

    nrr = revenue[-1] / revenue[0] if revenue[0] else 0.0
    ltv_margin = sum(margin_rev) / paid if paid else 0.0

    return Result(
        signups=signups, first_call=first_call, activated=activated, paid=paid,
        blended_cac=blended_cac,
        activation_rate=activated / signups if signups else 0.0,
        free_to_paid=paid / activated if activated else 0.0,
        month1_mrr=paid * arpa0,
        nrr=nrr,
        ltv_margin=ltv_margin,
        ltv_cac=ltv_margin / blended_cac if blended_cac else float("inf"),
        payback_months=blended_cac / margin_arpa0 if margin_arpa0 else float("inf"),
        revenue_curve=revenue,
    )


def sweep(lever: str, values: list[float], base=Funnel()) -> list[tuple[float, Result]]:
    """Move one lever, hold everything else, see what it's worth. This is how you
    answer 'is activation or conversion the better place to spend the next sprint'
    with a number instead of a hunch."""
    return [(v, simulate(f=Funnel(**{**base.__dict__, lever: v}))) for v in values]


# ============================================================================ #
#  PART 2 - THE EXPERIMENT
#
#  Almost every growth decision here is a two-arm conversion test. We score it
#  two ways on purpose. The frequentist p-value is the argument; the Bayesian
#  P(treatment better) is the decision you actually carry into the room. And
#  before either, we check the thing everybody skips: was the test ever big
#  enough to see the effect you claim to care about?
# ============================================================================ #

@dataclass
class Arm:
    name: str
    n: int
    conversions: int

    @property
    def rate(self) -> float:
        return self.conversions / self.n if self.n else 0.0


def normal_cdf(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def frequentist(c: Arm, t: Arm) -> dict:
    """Two-proportion z-test, two-sided, plus a 95% CI on the absolute lift."""
    pc, pt = c.rate, t.rate
    lift = pt - pc
    p_pool = (c.conversions + t.conversions) / (c.n + t.n)
    se_pool = math.sqrt(p_pool * (1 - p_pool) * (1 / c.n + 1 / t.n))
    z = lift / se_pool if se_pool else 0.0
    p = 2 * (1 - normal_cdf(abs(z)))
    se = math.sqrt(pc * (1 - pc) / c.n + pt * (1 - pt) / t.n)
    return {
        "lift_abs": lift,
        "lift_rel": lift / pc if pc else float("inf"),
        "p_value": p,
        "ci95": (lift - 1.96 * se, lift + 1.96 * se),
        "significant": p < 0.05,
    }


def bayesian(c: Arm, t: Arm, draws=50_000, seed=7) -> dict:
    """Beta-Binomial posteriors with a uniform prior, compared by Monte Carlo.
    Returns P(treatment > control), which is the honest way to state a result:
    '93% chance it's better' beats 'p = 0.07, technically not significant'."""
    rng = random.Random(seed)
    ac, bc = 1 + c.conversions, 1 + (c.n - c.conversions)
    at, bt = 1 + t.conversions, 1 + (t.n - t.conversions)
    wins, lifts = 0, []
    for _ in range(draws):
        sc, st = rng.betavariate(ac, bc), rng.betavariate(at, bt)
        if st > sc:
            wins += 1
        if sc > 0:
            lifts.append((st - sc) / sc)
    lifts.sort()
    return {
        "prob_better": wins / draws,
        "expected_rel_lift": sum(lifts) / len(lifts),
        "cred95": (lifts[int(0.025 * len(lifts))], lifts[int(0.975 * len(lifts))]),
    }


def sample_size_per_arm(baseline: float, min_rel_lift: float) -> int:
    """How big does each arm need to be to detect this lift at 80% power, 5% alpha?
    The single most useful number in growth experimentation and the one nobody
    computes before they start peeking at the dashboard."""
    z_a, z_b = 1.96, 0.8416
    p1 = baseline
    p2 = baseline * (1 + min_rel_lift)
    pbar = (p1 + p2) / 2
    num = (z_a * math.sqrt(2 * pbar * (1 - pbar)) +
           z_b * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return math.ceil(num / (p2 - p1) ** 2)


def decide(c: Arm, t: Arm, baseline: float, min_rel_lift: float) -> tuple[str, str]:
    """Combine power, frequentist, and Bayesian into one verdict:
    ship / iterate / kill / underpowered."""
    need = sample_size_per_arm(baseline, min_rel_lift)
    if min(c.n, t.n) < need:
        return ("underpowered",
                f"Each arm needs ~{need:,} users to resolve a {min_rel_lift:.0%} "
                f"lift; smallest arm has {min(c.n, t.n):,}. Do not call this yet.")
    f, b = frequentist(c, t), bayesian(c, t)
    p = "p<0.001" if f["p_value"] < 0.001 else f"p={f['p_value']:.3f}"
    if f["significant"] and b["prob_better"] > 0.95 and f["lift_abs"] > 0:
        return ("ship", f"Significant ({p}), P(better)={b['prob_better']:.0%}, "
                        f"+{f['lift_rel']:.1%} relative lift.")
    if b["prob_better"] > 0.85 and f["lift_abs"] > 0:
        return ("iterate", f"Promising, not conclusive: P(better)={b['prob_better']:.0%}, "
                           f"{p}. Extend it or sharpen the treatment.")
    return ("kill", f"No credible lift: P(better)={b['prob_better']:.0%}, {p}. "
                    f"Give the slot to a higher-leverage test.")


# ============================================================================ #
#  PART 3 - THE ANALYST
#
#  Everything above produces numbers. This turns them into a brief. If a real
#  Claude key is around, Claude writes it (with prompt caching on the stable
#  system prompt). If not, we fall back to a rule-based synthesis that encodes
#  the same prioritization a PM would do by hand, and we label it honestly as
#  the heuristic baseline the live model is supposed to beat.
# ============================================================================ #

MODEL = "claude-opus-4-8"

SYSTEM = textwrap.dedent("""
    You are a growth PM for a usage-based AI API platform. Given a structured
    snapshot of the developer funnel and a set of experiment verdicts, write a
    tight growth brief for a cross-functional launch review.

    Rules:
      - Lead with the single highest-leverage move and why the numbers point there.
      - Tie every recommendation to a specific metric in the snapshot.
      - Separate acquisition, activation, and monetization plays.
      - Name the one metric you would set as the team North Star this quarter.
      - Concrete and brief. No hedging, no filler.
""").strip()


def snapshot(r: Result, verdicts: list[tuple[str, tuple[str, str]]]) -> str:
    return json.dumps({
        "funnel": r.headline(),
        "raw_counts": {"signups": r.signups, "first_call": r.first_call,
                       "activated": r.activated, "paid": r.paid},
        "experiments": [{"name": n, "decision": d, "why": w} for n, (d, w) in verdicts],
    }, indent=2)


def ask_claude(system: str, user: str) -> str | None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
    except ImportError:
        return None
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=1200,
        # cache the stable system prompt so repeat runs pay for it once
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
    )
    return "".join(b.text for b in msg.content if b.type == "text")


def heuristic_brief(r: Result, verdicts) -> str:
    h = r.headline()
    drops = {
        "signup -> first call":       1 - r.first_call / r.signups,
        "first call -> activation":   1 - r.activated / max(r.first_call, 1),
        "activation -> paid":         1 - r.paid / max(r.activated, 1),
    }
    leak = max(drops, key=drops.get)
    out = ["# Growth Brief (local heuristic, no API key set)\n"]
    out.append(f"**Highest-leverage move.** The biggest leak is **{leak}** "
               f"({drops[leak]:.0%} drop-off). It gates everything downstream, so it "
               f"gets the next sprint.\n")
    out.append(f"**Acquisition.** Blended CAC {h['blended_CAC']} vs margin LTV "
               f"{h['LTV_margin_per_paid']} ({h['LTV:CAC']} LTV:CAC). Distrust the "
               f"blend: a few enterprise logos carry it, so watch self-serve unit "
               f"economics on their own and lean on high-quality channels over broad paid.\n")
    out.append(f"**Activation.** Rate is {h['activation_rate']}. Fastest unlock is "
               f"time-to-first-successful-call: pre-provisioned keys, a one-call "
               f"quickstart, and an in-product nudge when a signup never calls.\n")
    out.append(f"**Monetization.** Free-to-paid {h['free_to_paid']}, NRR "
               f"{h['NRR_at_horizon']}. NRR over 100% means expansion is the engine: "
               f"prompt the upgrade exactly when a developer hits a tier ceiling.\n")
    if verdicts:
        out.append("**Experiment calls:**")
        for n, (d, w) in verdicts:
            out.append(f"  - `{n}`: **{d}**. {w}")
        out.append("")
    out.append(f"**Proposed North Star:** activation rate ({h['activation_rate']}). "
               f"Most leverage on both retention and revenue, and the product team "
               f"can move it directly.")
    return "\n".join(out)


def growth_brief(r: Result, verdicts) -> str:
    live = ask_claude(SYSTEM, "Write the growth brief.\n\n" + snapshot(r, verdicts))
    return f"# Growth Brief (Claude {MODEL})\n\n{live}" if live else heuristic_brief(r, verdicts)


# ============================================================================ #
#  MAIN - talk is cheap, here's the whole thing running
# ============================================================================ #

def banner(title: str) -> None:
    print("\n" + "=" * 70 + f"\n{title}\n" + "=" * 70)


def main() -> None:
    banner("1. BASELINE FUNNEL")
    r = simulate()
    for k, v in r.headline().items():
        print(f"  {k:>20}: {v}")
    print(f"  {'signups':>20}: {r.signups:,}")
    print(f"  {'-> first call':>20}: {r.first_call:,}")
    print(f"  {'-> activated':>20}: {r.activated:,}")
    print(f"  {'-> paid':>20}: {r.paid:,}")

    banner("2. WHAT IS MOVING ACTIVATION WORTH?")
    print(f"  {'activation p':>14} | {'paid':>6} | {'NRR':>5} | {'payback':>8}")
    print("  " + "-" * 42)
    for v, res in sweep("p_activation", [0.40, 0.45, 0.50, 0.55, 0.60]):
        print(f"  {v:>14.2f} | {res.paid:>6,} | {res.nrr:>4.0%} | {res.payback_months:>6.1f}mo")

    banner("3. EXPERIMENT VERDICTS")
    verdicts = []
    # a properly powered activation test: a guided first API call
    d1 = decide(Arm("current", 14000, 2590), Arm("guided_first_call", 14000, 2954),
                baseline=0.185, min_rel_lift=0.08)
    verdicts.append(("guided_first_call_onboarding", d1))
    # an underpowered pricing nudge, to show the guardrail refuse to call it
    d2 = decide(Arm("control", 900, 58), Arm("usage_upgrade_nudge", 910, 64),
                baseline=0.064, min_rel_lift=0.10)
    verdicts.append(("usage_upgrade_nudge", d2))
    for name, (decision, why) in verdicts:
        print(f"  {name} -> {decision.upper()}\n    {why}")

    banner("4. GROWTH BRIEF")
    print(growth_brief(r, verdicts))


if __name__ == "__main__":
    main()
