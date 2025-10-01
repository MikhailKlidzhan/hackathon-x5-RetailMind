## Деплой на сервер

1. Подготовка на VM:

```bash
# Установите Docker на VM
sudo apt update
sudo apt install docker.io
sudo systemctl start docker
sudo systemctl enable docker

# Добавьте пользователя в группу docker (опционально)
sudo usermod -aG docker $USER
```

2. Копирование файлов на VM:

```bash
# С вашей локальной машины
scp -r ./<project-folder>/ <user>@<vm-ip>:/home/user/x5-ner-api/
```

4. Сборка и запуск контейнера:

```bash
cd /home/user/x5-ner-api

# Сборка Docker образа
docker build -t x5-ner-api .

# Запуск контейнера
docker run -d \
  --name x5-ner-service \
  -p 8000:8000 \
  --restart unless-stopped \
  x5-ner-api
```
