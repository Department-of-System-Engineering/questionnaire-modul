FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/Backend

COPY pyproject.toml* uv.lock* requirements.txt* ./
RUN pip install --no-cache-dir --upgrade pip \
    && if [ -f pyproject.toml ]; then pip install --no-cache-dir .; \
    elif [ -f requirements.txt ]; then pip install --no-cache-dir -r requirements.txt; fi

COPY src ./src
COPY Validator ./Validator
COPY base_questionnaires.json ./

EXPOSE 8000

CMD ["fastapi", "dev", "src/main.py", "--host", "0.0.0.0", "--port", "8000"]