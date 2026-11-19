# Coordenador do correio (app ddbot-correio): só Python + flyctl, sem jogo, sem porta pública.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSL https://fly.io/install.sh | sh -s 0.5.13
ENV FLYCTL=/root/.fly/bin/flyctl PYTHONUNBUFFERED=1 HORARIO=22:00 FUSO_HORAS=-3
COPY coordenador.py remoto.py /app/
CMD ["python3", "-I", "/app/coordenador.py", "servico"]
