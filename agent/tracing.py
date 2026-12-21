"""MLflow tracing, switched on by the caller. Without it, spans do nothing."""

import os
from contextlib import contextmanager

_mlflow = None


class _NoSpan:
    def __getattr__(self, _):
        return lambda *args, **kwargs: None


def enable(tracking_uri: str, experiment: str, client=None) -> str:
    """Turn tracing on and return the experiment id.

    For Databricks, MLflow reads its login from the environment. The short-lived
    token of the browser login is put there for this process only.
    """
    global _mlflow
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
    import mlflow

    if client is not None and "DATABRICKS_TOKEN" not in os.environ:
        header = client.config.authenticate()["Authorization"]
        os.environ["DATABRICKS_TOKEN"] = header.removeprefix("Bearer ")
        host = client.config.host
        os.environ["DATABRICKS_HOST"] = host if host.startswith("https://") else f"https://{host}"
    mlflow.set_tracking_uri(tracking_uri)
    _mlflow = mlflow
    return mlflow.set_experiment(experiment).experiment_id


@contextmanager
def span(name: str, kind: str, **inputs):
    if _mlflow is None:
        yield _NoSpan()
        return
    with _mlflow.start_span(name=name, span_type=kind) as live:
        live.set_inputs(inputs)
        yield live


def tokens(live, input_tokens: int, output_tokens: int) -> None:
    live.set_attribute("mlflow.chat.tokenUsage", {
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens})
