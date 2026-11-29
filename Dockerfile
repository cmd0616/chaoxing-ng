FROM python:3.11-slim

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md LICENSE uv.lock ./
COPY src ./src

RUN uv sync --no-dev --frozen

VOLUME ["/config"]

ENTRYPOINT ["uv", "run", "--no-dev", "chaoxing-ng"]
CMD ["run", "--config", "/config/config.ini"]
