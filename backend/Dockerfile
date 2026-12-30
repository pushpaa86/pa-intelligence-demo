FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The sample data lives in ../data in the repo and is mounted at /data by
# docker-compose (see volumes: in docker-compose.yml) — not copied here,
# since this Dockerfile's build context is ./backend only.

EXPOSE 8000

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

CMD ["/entrypoint.sh"]
