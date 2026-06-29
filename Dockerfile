FROM python:3.10-alpine

# Install system dependencies for building packages
RUN apk add --no-cache \
    libffi-dev \
    openssl-dev \
    musl-dev \
    gcc \
    python3-dev \
    cargo \
    libxml2-dev \
    libxslt-dev \
    build-base \
    curl \
    bash

RUN pip install --upgrade pip

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "--host", "0.0.0.0", "--port", "8000", "src.main:app"]

# ENTRYPOINT ["/app/run.sh"]