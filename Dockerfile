FROM python:3.10-slim

# Устанавливаем системные пакеты (git нужен для transformers)
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Устанавливаем Python-зависимости
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем проект и модель внутрь контейнера
COPY . .

# Открываем порт
EXPOSE 8000

CMD ["python", "main.py"]
