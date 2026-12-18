FROM python:3.12-slim
WORKDIR /app
COPY services/analytics/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY database/__init__.py ./database/__init__.py
COPY database/models.py ./database/models.py
COPY services/analytics/app ./app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

