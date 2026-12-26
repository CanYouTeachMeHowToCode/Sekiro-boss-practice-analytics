FROM python:3.10-slim

WORKDIR /app

# Built from the repository root (docker-compose.yml), like the worker: the API also carries the analysis package's
# gamelog, which needs only the standard library and no data folder, for M7's rules (plan_m7.md, D1).
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/app ./app
COPY backend/scripts ./scripts
COPY backend/seed ./seed
COPY analysis/sekiro_analysis/__init__.py ./sekiro_analysis/__init__.py
COPY analysis/sekiro_analysis/gamelog ./sekiro_analysis/gamelog

EXPOSE 8000

# Apply migrations and sync boss reference data on every start; both are safe
# to repeat. V1 attempt history is imported separately, once, by hand.
CMD ["sh", "-c", "alembic upgrade head && python -m scripts.import_v1_data && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
