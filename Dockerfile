FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Default: show usage. Override the command to run a specific script, e.g.
#   docker run --rm --env-file .env devin-workflow python -m src.create_playbook
ENTRYPOINT ["python"]
CMD ["-m", "src.simulate_workflow"]
