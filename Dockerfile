# The web page in a container. The browser takes the pictures and the controller is reached over the network,
# so the container needs no camera, USB port or other device.
FROM python:3.13-slim

WORKDIR /src
COPY pyproject.toml README.md LICENSE.md ./
COPY LICENSES LICENSES
COPY src src
# The version comes from the release tag. The image has no git history to read it from.
ARG VERSION=0.0.0
RUN SETUPTOOLS_SCM_PRETEND_VERSION=$VERSION pip install --no-cache-dir . && rm -rf /src/*

# The flap list and the old settings
RUN useradd --create-home sfcal && install -d -o sfcal /data
VOLUME /data
WORKDIR /data
USER sfcal

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=1s CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://localhost:8080/api/about')"]
ENTRYPOINT ["sfcal", "serve", "--host", "0.0.0.0", "--data", "/data"]
