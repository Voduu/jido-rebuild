# One image for the server and the slice 8 CLI (design doc 11.8).
# The user is set at run time with --user 99:100, so there is no USER
# line. The API keys are container settings and never part of the image.
FROM python:3.12-slim-trixie

# libasound2t64: system library of the Azure Speech SDK.
# tzdata: zone data for the timezone setting; it is not a Python
# dependency of the package.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libasound2t64 tzdata \
    && rm -rf /var/lib/apt/lists/*

# UniDic (775 MB) comes before the code, so a code change does not
# download it again. Keep this pin equal to the one in pyproject.toml:
# with another version, the install below would replace the package.
RUN pip install --no-cache-dir unidic==1.1.0 \
    && python -m unidic download

WORKDIR /app

COPY pyproject.toml ./
COPY src/ src/
COPY migrations/ migrations/

# Editable, because migrations/ sits outside the package and is found
# relative to src/jido/startup.py.
RUN pip install --no-cache-dir -e .

# The data folder of the host is mapped to /data (design doc 11.10).
ENV JIDO_DATA_DIR=/data
# User 99:100 cannot write .pyc files into /app.
ENV PYTHONDONTWRITEBYTECODE=1
# Output reaches "docker logs" at once.
ENV PYTHONUNBUFFERED=1

EXPOSE 8420

# One worker process (the default): each one loads its own copy of the
# data files and has its own pool (design doc 11.8).
CMD ["uvicorn", "--factory", "jido.server.app:create_started_app", "--host", "0.0.0.0", "--port", "8420"]
