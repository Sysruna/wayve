FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 1000 wayve
WORKDIR /app
COPY pyproject.toml requirements.txt ./
COPY wayve ./wayve
RUN pip install --no-cache-dir --no-deps .
USER wayve
EXPOSE 8791
CMD ["wayve", "serve", "--host", "0.0.0.0", "--port", "8791"]
