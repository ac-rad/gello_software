FROM nvidia/cuda:11.8.0-devel-ubuntu22.04

WORKDIR /gello

# Set environment variables first (less likely to change)
ENV PYTHONPATH=/gello:/gello/third_party/oculus_reader/

# Group apt updates and installs together
RUN apt update && apt install -y \
    libhidapi-dev \
    python3-pip \
    android-tools-adb \
    libegl1-mesa-dev && \
    rm -rf /var/lib/apt/lists/* 


# Python alias setup
RUN echo "alias python=python3" >> ~/.bashrc

# Install Python dependencies from the lockfile. The yam group's i2rt source needs SSH access
# to the fork, so it is left out here.
COPY --from=ghcr.io/astral-sh/uv:0.12.21 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock /gello/
COPY third_party/DynamixelSDK/python /gello/third_party/DynamixelSDK/python
RUN uv export --frozen --no-dev --no-group yam --no-emit-project --no-editable \
        -o /tmp/requirements.txt && \
    uv pip install --system -r /tmp/requirements.txt