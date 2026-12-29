# syntax=docker/dockerfile:1
FROM public.ecr.aws/lambda/python:3.13 AS lambda
COPY pyproject.toml ./
COPY accesspath ./accesspath
RUN pip install --no-cache-dir .
CMD ["accesspath.api.handler"]

FROM python:3.13-slim AS local
# The map reader needs this library, and the slim image leaves it out.
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*
# Create the folder first: ADD would otherwise give it the file's permissions, and nobody could open it.
WORKDIR /maps
# A map of Leipzig used as a test file by GraphHopper, pinned by commit and checksum.
# Map data (c) OpenStreetMap contributors, ODbL.
ADD --chmod=644 --checksum=sha256:8e4dc5895a02fe738da257406c88db49ceb63be81ffcf8599a3619bc885b69a2 \
    https://raw.githubusercontent.com/graphhopper/graphhopper/c60dbd8100dc7dba0a2fa422b49f31470b4a9892/map-matching/files/leipzig_germany.osm.pbf \
    /maps/leipzig.osm.pbf
WORKDIR /app
COPY pyproject.toml ./
COPY accesspath ./accesspath
RUN pip install --no-cache-dir ".[import]"
USER nobody
CMD ["python", "-u", "-m", "accesspath.local"]
