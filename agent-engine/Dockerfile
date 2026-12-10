FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV CLOUD_MODE=true
EXPOSE 8765
CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT:-8765}"]
