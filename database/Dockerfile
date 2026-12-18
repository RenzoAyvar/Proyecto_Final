FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . ./database
CMD ["sh", "-c", "alembic -c database/alembic.ini upgrade head && python -m database.seed"]
