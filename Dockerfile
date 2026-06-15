# Stage 1: Build Frontend
FROM node:18-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# Stage 2: Build Backend
FROM python:3.11-slim
WORKDIR /app

# Install dependencies
COPY backend/pyproject.toml ./
RUN pip install fastapi "uvicorn[standard]" httpx pydantic aiosqlite python-dotenv

# Copy backend source
COPY backend/app ./backend/app

# Copy frontend build to serve statically
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# Environment variables
ENV HOST=0.0.0.0
ENV PORT=8000
ENV DATABASE_PATH=/app/data/app.db
ENV PYTHONPATH=/app/backend

# Expose port
EXPOSE 8000

# Start server
CMD ["python", "-m", "backend.app.main"]
