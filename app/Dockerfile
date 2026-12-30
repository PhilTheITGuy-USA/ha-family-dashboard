# Stage 1: build the page.
FROM node:24-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

# Stage 2: the add-on.
FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /usr/local/bin/uv
WORKDIR /app
ENV PYTHONUNBUFFERED=1

# Exactly the locked versions, without the test tools.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache

# Named folders only. dev/ holds the local sign-in stand-in and must never be in the image.
COPY backend/family_app ./family_app
COPY --from=frontend /build/dist ./static

CMD ["/app/.venv/bin/python", "-m", "family_app.main"]
