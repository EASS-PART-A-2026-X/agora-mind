# Security review

| Asset | Risk | Control |
|---|---|---|
| Model provider keys | Leak through Git or another service | `.env` is [git-ignored](../.gitignore). The key is passed [only to the AI service](../compose.yaml), and [`clean-checkout.sh`](../scripts/clean-checkout.sh) fails if `.env` is committed |
| Hidden limits | The model reveals them | They are never in a request to the AI service ([`_assess_request` and `_plan_round`](../backend/app/routers/attempts.py), [`_feedback_request`](../backend/app/routers/feedback.py)). The API shows them only in `/outcome`, after the try is closed |
| Offers and outcomes | Prompt injection in a message | The model never sets a number. [Code computes every offer](../backend/app/counterpart.py), and a fooled rating can only reach the hidden limit sooner, never pass it |
| Model output | Invented numbers or rule-breaking text | [Validators](../ai-service/app/rules.py) in the AI service. The backend [checks every response again](../backend/app/ai_client.py) against its own models |
| AI spending | Runaway use | `UsageLimits` on every agent run, and an optional [daily cap](../ai-service/app/main.py) |
| AI service | Direct access from outside | [No published port](../compose.yaml). Bodies reject unknown fields, and errors are fixed sentences |
| Backend and frontends | Access from the network | Published on `127.0.0.1` only |
| Containers | A compromised process | Non-root user 10001, all capabilities dropped, `no-new-privileges` |
| Browser page | Markup in user or model text | React escapes text. The Streamlit page escapes it with [`plain()`](../frontend/streamlit_app.py) |
| CI | A compromised action | Read-only token, and [actions pinned by commit SHA](../.github/workflows/ci.yml) |

The public demo adds its own boundary, described in
[vercel-local.md](vercel-local.md#boundary-and-verification). The protected demo
adds passwords, one-time codes and separate workspaces, described in
[deployment-proposal.md](deployment-proposal.md#protection-and-limits).

## Dependency audit

On 31 December 2026, `uv audit --locked --preview-features audit-command`
reported no known vulnerabilities in the locked packages of the backend (43),
AI service (89) and access guard (23), and one in the Streamlit frontend (50):

| Advisory | Package | Assessment |
|---|---|---|
| GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940) | `pillow` 13.0.0 | A crash in `ImageMath`. No fixed version exists yet. The frontend uses Pillow only to read images and never calls `ImageMath` |

CI ignores this one advisory only until a fixed version is released (checked 31 December 2026). The npm packages of the React frontend are not covered by that audit.

## If a key leaks

Revoke it at the provider first, then check its usage. After that, remove it
from the repository and put the new key in `.env`.
