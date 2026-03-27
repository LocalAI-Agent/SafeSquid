#!/bin/bash
# Qwen2.5-3B NER Test with GPU support
# This script sets up the environment and runs Qwen2.5-3B for NER testing

set -e

echo "========================================"
echo "Qwen2.5-3B NER Test (GPU)"
echo "========================================"
echo ""

# Check GPU
echo "Checking GPU..."
if ! command -v nvidia-smi &> /dev/null; then
    echo "⚠️  NVIDIA drivers not found"
else
    nvidia-smi --query-gpu=name,memory.total --format=csv
fi
echo ""

# Create/activate virtual environment
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    uv venv --python 3.10
fi

source .venv/bin/activate

# Install GPU dependencies
echo "Installing GPU dependencies..."
uv pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
uv pip install transformers accelerate optimum

# Set environment variables
export HF_ENDPOINT=https://hf-mirror.com
export CUDA_VISIBLE_DEVICES=0

# Run test
echo ""
echo "Running Qwen2.5-3B NER test..."
python test_qwen_ner_gpu.py

echo ""
echo "========================================"
echo "Test Complete"
echo "========================================"
