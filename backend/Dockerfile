FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

# Docling system deps: OpenCV and the layout models load libGL and GLib
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

# Dependencies first, so code changes don't reinstall them
COPY pyproject.toml uv.lock .python-version ./
# the uv cache stays outside the image (it was 1.6 GB of it) but still speeds up rebuilds
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

# Parsing and chunking models are fetched here, by the app's own loaders, so ingestion
# needs no network at runtime. Only ingest.py and the modules it imports are copied first:
# other code changes keep this layer, and a new import there fails the build loudly.
ENV HF_HOME=/opt/huggingface
COPY app/config.py app/providers.py app/ingest.py ./app/
RUN python -c "from docling.datamodel.base_models import InputFormat; \
from app.ingest import _chunker, _converter; \
_chunker(); _converter().initialize_pipeline(InputFormat.PDF)"
# from here on a missing model fails at once instead of reaching for the network
ENV HF_HUB_OFFLINE=1

COPY app ./app

EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
