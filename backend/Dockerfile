FROM python:3.11-slim

WORKDIR /app

# Instalar dependências do sistema.
# libmagic1: usada por python-magic para identificar MIME real via magic bytes
#   do arquivo (defesa em profundidade contra upload de .exe disfarçado de jpg).
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    libmagic1 \
    && rm -rf /var/lib/apt/lists/*

# Copiar e instalar dependências Python
# constraints.txt trava também as dependências indiretas (evita builds que mudam versões sozinhos).
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

# Copiar código da aplicação
COPY . .

# Expor porta
EXPOSE 8000

# TODO: adicionar script de entrypoint para rodar migrações antes de iniciar
# --proxy-headers + --forwarded-allow-ips='*': em produção atrás de Caddy, sem
# isso o IP do request seria o do Caddy (constante) — rate limit por IP viraria
# global. Em dev sem proxy, Uvicorn ignora os headers se não vierem.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
