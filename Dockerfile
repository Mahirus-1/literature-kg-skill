FROM python:3.11-slim

# The skill has no third-party dependencies (see requirements.txt); the image is
# pinned only so the runtime is reproducible.
WORKDIR /app
COPY . /app/submission
WORKDIR /app/submission

# Same contract the evaluator uses: read /input, write /app/output.
CMD ["python3", "scripts/run_case.py", "--input", "/input", "--out", "/app/output"]
