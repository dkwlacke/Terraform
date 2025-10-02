# 1. Базовый образ с Python 3.10
FROM python:3.10

# 2. Рабочая папка внутри контейнера
WORKDIR /app

# 3. Копируем файл зависимостей и ставим пакеты
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Копируем весь проект в контейнер
COPY . .

# 5. Открываем порт для FastAPI
EXPOSE 8000

# 6. Команда запуска сервера
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
