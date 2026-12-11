# Disposable test-runner image. Bake dependencies in: the sandbox runs with --network none.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest
RUN useradd -u 1000 -m runner
USER runner
