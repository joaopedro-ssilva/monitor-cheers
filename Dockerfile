FROM python:3.12-slim

WORKDIR /app

# Dependencias primeiro: o Docker reaproveita esta camada se so o codigo mudar
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Logs aparecem na hora no "docker compose logs"
ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "app.main"]
