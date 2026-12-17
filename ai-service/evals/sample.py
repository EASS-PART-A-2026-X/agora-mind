"""Run a small endpoint check against the configured model on synthetic examples."""

from time import monotonic

from fastapi.testclient import TestClient

from app.main import app
from evals.run_evals import load_dataset


def main() -> None:
    with TestClient(app) as client:
        print("Model", client.get("/health").json()["model"], flush=True)
        for suite in ("reply", "feedback"):
            case = next(
                c for c in load_dataset(suite).cases if not c.metadata.get("held_out")
            )
            started = monotonic()
            result = client.post("/" + suite, json=case.inputs.model_dump())
            print(
                case.name,
                result.status_code,
                f"{monotonic() - started:.2f}s",
                result.json(),
                flush=True,
            )


if __name__ == "__main__":
    main()
