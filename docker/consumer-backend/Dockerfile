ARG BUILDER_IMAGE
FROM ${BUILDER_IMAGE}

WORKDIR /app
COPY ./docker/consumer-backend/* /app
COPY src/consumer-backend-py /app

RUN mkdir -p /app/data && chmod -R 777 /app/data
# /etc/mime.types: without it Python's mimetypes knows only ~100 media types
RUN apt-get update && apt-get install -y --no-install-recommends media-types && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r /app/requirements.txt

CMD ["python", "app.py"]
