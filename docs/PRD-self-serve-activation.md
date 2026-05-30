# PRD: Time-to-First-Successful-Call

**Status:** Draft for review
**Owner:** Ishrak Iltut (PM, API Growth)
**One-line:** Cut the time and friction between signup and a developer's first successful API call, because that single moment predicts everything downstream.

---

## 1. Problem

In the funnel model for this platform, 62 percent of signups ever make a first successful API call, and only 45 percent of those go on to sustained usage. The largest absolute leak in the funnel sits between signup and that first call. A developer who signs up, opens the docs, and does not get a 200 back inside their first session rarely returns.

This is the cheapest leak to fix because it is upstream of everything. Every point of activation we recover compounds into conversion, retention, and expansion. The lever sweep in the model shows that moving activation from 45 to 55 percent grows the paying base by roughly 16 percent with no change to acquisition spend.

The problem is not that developers do not want the product. It is that the path from "I have an account" to "I made the model do something useful" has too many steps, too much undifferentiated setup, and no in-product recovery when a developer stalls.

## 2. Goals and non-goals

**Goals**
- Increase signup to first-successful-call rate from 62 to 75 percent within two quarters.
- Reduce median time-to-first-successful-call to under 10 minutes from account creation.
- Do it without weakening the safety or abuse posture of free-tier key issuance.

**Non-goals**
- Free-to-paid conversion mechanics. That is a separate, downstream effort.
- Enterprise onboarding. This is the self-serve developer path.
- A full docs redesign. We are removing friction on the critical path, not rebuilding everything around it.

## 3. Who and when

The target user is an individual developer evaluating the platform for a project, arriving from docs, search, or a referral. The critical window is the first session. If they leave without a successful call, the model says they mostly do not come back.

## 4. Proposed solution

Three changes on the critical path, shipped and measured independently.

**4a. Pre-provisioned key and a one-call quickstart.**
Issue a scoped, rate-limited test key at account creation and drop the developer onto a single copy-paste request that returns a real completion. The first win should require zero configuration decisions.

**4b. Stall detection and an in-product nudge.**
If a developer creates an account but makes no successful call within the session, trigger a contextual nudge: a prefilled snippet in their language of choice and a one-click run. If they make a failed call, surface the specific error and the fix inline rather than sending them to search.

**4c. A guided first-call flow as the default landing state.**
The experiment `guided_first_call_onboarding` in the model tests exactly this and returns a ship verdict: a 14 percent relative lift in activation, significant at p below 0.001, powered at 14,000 per arm. This is the anchor change.

## 5. Success metrics

| Metric | Baseline | Target |
| --- | --- | --- |
| Signup to first successful call | 62% | 75% |
| Median time-to-first-call | unknown, instrument first | < 10 min |
| First-call to activation | 45% | 50% |
| Guardrail: free-tier abuse rate | current | no material increase |

The abuse rate is a hard guardrail. Pre-provisioning keys lowers friction for legitimate developers and for abuse alike, so the rollout gates on the abuse metric staying flat.

## 6. Experiment plan

Ship 4c first as a properly powered A/B test, since the model already shows it as the highest-confidence win. Power each arm for an 8 percent relative lift before reading it. Roll 4a and 4b as follow-on tests once the anchor is in. Do not call any test before it reaches the sample size in the guardrail, no matter how good the early curve looks.

## 7. Risks

- **Abuse surface.** Easier key issuance helps abusers too. Mitigation: scoped test keys, tight rate limits, and the abuse guardrail as a rollout gate.
- **Quality of the first win.** A first call that returns something unimpressive is worse than friction. The quickstart has to show the model doing something a developer finds genuinely useful.
- **Instrumentation gap.** We cannot manage time-to-first-call until we measure it. Instrumenting it is step zero, before any of the three changes ship.

## 8. Open questions

- What is the single most compelling one-call use case to anchor the quickstart on for the median new developer?
- Should the pre-provisioned key carry a small amount of free usage credit, and what does that do to the abuse guardrail?
- How do we handle developers who arrive through an SDK rather than a raw HTTP call?
