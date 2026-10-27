Project Summary in English
Project Name: socratic-mind
Tagline: Socratic Argument Engine & Critical Thinking Gym
1. What is the Purpose?
socratic-mind is a structured software platform that trains critical thinking, disciplined reflection, and first-principles reasoning.
Instead of acting as an open chatbot that gives sycophantic answers, it acts as an intellectual adversary: it challenges the user's claims, classifies logical fallacies from a fixed enum, and guides the user through exactly 3 Socratic turns that end in a structured synthesis report.
2. What Problem Does It Solve?
Erosion of deep attention and independent thought: Information overload and instant gratification weaken the ability to stay with a problem and break it down from first principles.
AI sycophancy and hallucination: Generative AI tools often agree with flawed logic instead of challenging it, and free-form generation can invent citations and philosophical sources.
3. How Does It Satisfy the Course Requirements (EASS)?
Three-service architecture (compose.yaml). The browser talks only to the frontend, the frontend talks only to the backend, and only the backend calls the AI service and touches the database.
1. Frontend (frontend, port 8501)
Built with Streamlit.
Lets the user pick a dilemma or write a new thesis, shows explicit progress (Turn 1 of 3 → Turn 2 of 3 → Turn 3 of 3), and renders the final report.
Health check: GET /_stcore/health.
Handles loading, empty, error, and success states explicitly.
Covered by an automated Playwright browser test.
2. Backend (backend, port 8000)
A FastAPI service with Pydantic request and response validation and an explicit session state machine: TURN_1 → TURN_2 → TURN_3 → COMPLETED.
The backend, not the model, enforces the turn limit and state transitions, and it validates every AI response before saving it.
The sole owner of persistent storage: SQLite via SQLModel on a Docker named volume, so data survives container removal and restarts.
Provides the CRUD part of EX1 for dilemmas and sessions, with automated tests, backend/Dockerfile, and clean-clone run instructions.
Health check: GET /health.
Calls the AI service over HTTP on the internal Docker network (http://ai-service:8001).
3. The third service (ai-service, internal port 8001)
An independent, stateless FastAPI service running a Pydantic AI agent, with no database access.
Port 8001 is not published to the host; only the backend can reach it on the Compose network.
Health check: GET /health.
For turns 1 and 2, the backend calls POST /challenge, which returns a strict Pydantic schema:
detected_fallacy: FallacyType — fixed enum: STRAW_MAN, FALSE_DILEMMA, CIRCULAR_REASONING, AD_HOMINEM, SLIPPERY_SLOPE, APPEAL_TO_AUTHORITY, NONE.
critique: str — a concise, targeted logical challenge.
next_question: str — one focused counter-question.
After the user's third answer, the backend requests no further challenge: it calls POST /analyze-session, saves the structured synthesis, and moves the session to COMPLETED.
Code tests vs. model evaluation
CI tests (code correctness): Run in GitHub Actions against pydantic-ai TestModel, with no network calls, keys, or cost. They check schema compliance, state-machine transitions, 422 responses for invalid input, and a Compose smoke test, not classification accuracy.
Real-model evaluation (task quality): Run separately against a local Ollama model (e.g., llama3.2) on a golden dataset of 15 arguments, including NONE cases to check the model does not invent fallacies in valid arguments. Results go in the README with the date and model (e.g., 11/15 correct, llama3.2, 3 Jan 2027).
Resource limits (UsageLimits): Caps requests and tokens per turn to prevent runaway model calls.
Failure handling and draft preservation: When ai-service is stopped (docker compose stop ai-service), CRUD and session viewing keep working, and challenge requests return a handled HTTP 503. The user's typed text stays in the UI's session state, so they can resend it once the service recovers.
