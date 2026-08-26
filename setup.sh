#!/bin/bash
set -e

echo "Setting up Ayusync on EC2..."

# 1. Unpack code
mkdir -p ayusync
tar -xzf ayusync.tar.gz -C ayusync
cd ayusync

# 2. Install Docker
if ! command -v docker &> /dev/null
then
    echo "Installing Docker..."
    sudo apt-get update
    sudo apt-get install docker.io -y
    sudo systemctl start docker
    sudo systemctl enable docker
    sudo usermod -aG docker ubuntu
fi

# 3. Install Ngrok
if ! command -v ngrok &> /dev/null
then
    echo "Installing Ngrok..."
    sudo snap install ngrok
fi

# 4. Build and Run Docker Container
echo "Building Docker container..."
sudo docker build -t ayusync .

echo "Starting Docker container..."
sudo docker stop ayusync_server 2>/dev/null || true
sudo docker rm ayusync_server 2>/dev/null || true
sudo docker run -d -p 8000:8000 --name ayusync_server ayusync

echo "Setup complete! Docker container is running."
