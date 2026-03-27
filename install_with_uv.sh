#!/bin/bash
# SafeSquid UV Installation Script with China Mirror

set -e

echo "========================================"
echo "SafeSquid UV Installation (China Mirror)"
echo "========================================"

# Create virtual environment
echo "Creating virtual environment..."
rm -rf .venv
uv venv --python 3.10

# Activate
source .venv/bin/activate

# Set China mirror
export UV_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"

# Install core package
echo "Installing SafeSquid core..."
uv pip install -e .

# Install ML dependencies (transformers + torch)
echo "Installing ML dependencies (transformers + torch)..."
uv pip install torch torchvision torchaudio \
    --index-url https://download.pytorch.org/whl/cu118

# Install transformers and other ML libs
echo "Installing transformers..."
uv pip install transformers sentencepiece protobuf

# Install test dependencies
echo "Installing test dependencies..."
uv pip install pytest pytest-asyncio pytest-cov aiohttp datasets evaluate seqeval

# Verify installations
echo ""
echo "=== Verifying Installations ==="
python -c "
import torch
import transformers
print(f'✅ torch: {torch.__version__}')
print(f'✅ transformers: {transformers.__version__}')
print(f'✅ CUDA available: {torch.cuda.is_available()}')
if torch.cuda.is_available():
    print(f'✅ GPU: {torch.cuda.get_device_name(0)}')
"

echo ""
echo "========================================"
echo "Installation Complete!"
echo "========================================"
echo ""
echo "Activate: source .venv/bin/activate"
echo "Run tests: pytest tests/test_public_datasets.py -v"
