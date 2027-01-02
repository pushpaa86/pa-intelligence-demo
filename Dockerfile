# The public demo as one web service: example data only, read-only, no AI key needed.
FROM node:20-slim AS website
WORKDIR /site
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN VITE_SITE=1 npm run build

FROM python:3.12-slim
WORKDIR /srv/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
# Only made-up and public files.
COPY data/online_retail_weekly_shop.csv data/sample_sales.csv data/sample_transport.csv data/sample_hospital.csv data/sample_website.csv data/sample_reviews.csv data/sample_posts.csv data/sample_orders.csv ../data/
COPY --from=website /site/dist ../frontend/dist
RUN useradd -m demo && chown -R demo /srv/backend
USER demo
ENV PUBLIC_DEMO=1 PORT=10000
CMD ["sh", "-c", "exec uvicorn app.public:site --host 0.0.0.0 --port $PORT"]
