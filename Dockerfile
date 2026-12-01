FROM python:3.11-slim

# No third-party packages (see requirements.txt); the image is pinned only so
# the runtime is reproducible.
WORKDIR /w
COPY . .

# Same entry point the manifest declares. src/reproduce.py chdirs to the bundle
# root and falls back to the packaged corpus, so this runs with or without an
# /input mount.
CMD ["python3", "src/reproduce.py"]
