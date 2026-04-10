FROM python:3.11-slim

WORKDIR /app

# Copy the full package so pip can install it with all declared dependencies
COPY pyproject.toml .
COPY rosrecover/ ./rosrecover/
COPY server/ ./server/
COPY client.py .
COPY README.md ./README.md
COPY README.md ./readme.md
COPY README.md ./server/readme.md

# Install the package + all dependencies declared in pyproject.toml
# (includes openenv-core, fastapi, uvicorn, httpx, pydantic)
RUN pip install --no-cache-dir .

# Expose port
EXPOSE 7860

# Enable built-in OpenEnv web interface
ENV ENABLE_WEB_INTERFACE=true

# Run the server via the declared script entry point
CMD ["python", "-m", "uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "7860"]
