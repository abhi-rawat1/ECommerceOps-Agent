import os


# Prevent integration and live-LLM tests from exporting synthetic traces into
# the development or production Langfuse project.
os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("LANGFUSE_TRACING_ENABLED", "false")
