set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq espeak-ng python3-venv python3-pip ffmpeg libsndfile1 2>&1 | tail -3
espeak-ng --version
