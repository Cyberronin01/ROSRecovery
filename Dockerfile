FROM python:3.11-slim

WORKDIR /app

# Copy project files
COPY pyproject.toml .
COPY rosrecover/ ./rosrecover/
COPY server/ ./server/

# Install dependencies
RUN pip install --no-cache-dir fastapi uvicorn httpx pydantic

# Expose port
EXPOSE 7860

# Enable web interface (for OpenEnv web UI)
ENV ENABLE_WEB_INTERFACE=true

# Run the server
CMD ["python", "-m", "uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "7860"]
