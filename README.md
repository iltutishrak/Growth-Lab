# growthlab

The simplest thing I could write that actually reasons about growth on a usage-based AI API platform, end to end, in one file you can read top to bottom.

It is one Python file, `growthlab.py`, around 400 lines, no dependencies. You run it and it thinks out loud about a developer platform shaped like [platform.claude.com](https://platform.claude.com): how a developer goes from signup to first API call to sustained usage to paid, what each stage is worth, and what a team should do next.

```bash
python3 growthlab.py
```

That's the whole setup. Go read the file.

## the idea

There are three pieces and they stack:

1. **a funnel + cohort simulator.** signup → first call → activation → paid → expansion. One acquisition channel at a time, each carrying a single quality score that scales every stage, so you cannot quietly hand-tune a conversion rate per stage to get the answer you wanted.
2. **an A/B experiment evaluator.** A two-arm conversion test scored three ways: a frequentist z-test, a Bayesian P(treatment is better), and a sample-size check that refuses to render a verdict until the test was actually powered for the effect you claim to care about.
3. **a Claude-powered analyst.** It takes the numbers from the first two and writes a growth brief.

The third piece is the point. A dashboard tells you *what* moved. A growth PM has to say *what to do about it and why*, in prose a team can act on. That last hop is where a frontier model earns its seat: the code builds a structured snapshot, Claude writes the brief, a human edits and owns it. Set `ANTHROPIC_API_KEY` and it calls Claude for real (with prompt caching on the system prompt). Leave it unset and it falls back to a transparent rule-based brief, labeled as the heuristic baseline the model is supposed to beat, so the thing always runs.

## what it prints

```
1. BASELINE FUNNEL
       activation_rate: 21.4%
          free_to_paid: 5.5%
           blended_CAC: $1,001
            month1_MRR: $106,435
        NRR_at_horizon: 122%
   LTV_margin_per_paid: $12,539
               LTV:CAC: 12.5x
           CAC_payback: 2.1 mo

3. EXPERIMENT VERDICTS
  guided_first_call_onboarding -> SHIP
    Significant (p<0.001), P(better)=100%, +14.1% relative lift.
  usage_upgrade_nudge -> UNDERPOWERED
    Each arm needs ~24,023 users to resolve a 10% lift; smallest arm has 900.
```

## three opinions in the code, on purpose

- **payback and LTV run on gross margin, not topline.** reselling inference is thin-margin, so topline payback is a flattering lie. the model carries a margin per pricing tier and reports margin LTV and margin payback.
- **the blend lies.** a 12.5x LTV:CAC looks pristine until you notice a handful of enterprise logos carry it. the analyst is built to say that out loud and push the team to watch self-serve unit economics on their own.
- **an underpowered test is not a flat result.** the most common own-goal in growth is calling a 2% lift "no change" when the test never had the power to see anything under 12%. the guardrail just won't let you.

## what it is, honestly

A thinking tool and a writing sample, not a production system. The numbers are illustrative inputs chosen to be believable for an AI developer platform, not measured data from a real product. The value is the structure: the metric definitions, the experiment rigor, the prioritization logic, and the human-in-the-loop analyst pattern. There is a companion PRD in [`docs/PRD-self-serve-activation.md`](docs/PRD-self-serve-activation.md) that takes the highest-leverage lever the model surfaces and writes it up as a real product spec.

## who

Ishrak Iltut. Six years shipping AI and developer-platform products at AWS Applied AI, including externalizing a forecasting engine as a paid, usage-based API and owning its acquisition, activation, and monetization funnel. Two startups before that. I build on Claude most days, and this is one of the ways I think through what growth on a developer platform actually takes.

MIT.
