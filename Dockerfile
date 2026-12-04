
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY simulator/ ./simulator/
COPY storage/ ./storage/
COPY monitoring/ ./monitoring/
COPY integration/ ./integration/

RUN groupadd --system telecom && \
    useradd --system --gid telecom --uid 10001 telecom && \
    mkdir -p /app/data && \
    chown -R telecom:telecom /app

USER telecom

CMD ["python", "-m", "monitoring.worker", "--cycles", "5", "--interval", "2"]
