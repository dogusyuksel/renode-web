FROM ubuntu:22.04
ARG DEBIAN_FRONTEND=noninteractive

USER root

RUN apt-get update && \
    apt-get -y upgrade && \
    apt-get -y --no-install-recommends install \
        build-essential \
        git \
        python3 \
        python3-pip \
        vim \
        wget \
        can-utils \
        gdb-multiarch \
        graphviz \
        gcc-multilib \
        g++-multilib \
        can-utils \
        openocd \
        valgrind \
        libncurses5 \
        libncurses5-dev \
        cmake \
        gdb && \
    apt-get -y clean

RUN git config --global --add safe.directory /workspace

RUN ln -s /usr/bin/python3 /usr/bin/python

RUN pip install Pillow graphviz reportlab matplotlib pygments
RUN pip install flask==3.1.2
RUN pip install jsonify==0.5

# Install Renode
ARG RENODE_VERSION=1.16.0
RUN wget https://github.com/renode/renode/releases/download/v${RENODE_VERSION}/renode_${RENODE_VERSION}_amd64.deb && \
    apt-get update && \
    apt-get install -y --no-install-recommends ./renode_${RENODE_VERSION}_amd64.deb python3-dev && \
    rm ./renode_${RENODE_VERSION}_amd64.deb && \
    rm -rf /var/lib/apt/lists/*
RUN pip3 install -r /opt/renode/tests/requirements.txt --no-cache-dir

CMD ["/bin/bash"]

WORKDIR /workspace/
