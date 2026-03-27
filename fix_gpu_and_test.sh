#!/bin/bash
# WSL GPU Fix and Qwen2.5-3B Test

set -e

echo "========================================"
echo "WSL GPU Fix & Qwen2.5-3B Test"
echo "========================================"
echo ""

# Step 1: Check current GPU status
echo "Step 1: Checking GPU status..."
if nvidia-smi 2>&1 | grep -q "Failed to initialize"; then
    echo "⚠️  GPU access blocked"
    echo ""
    echo "To fix this, run in Windows PowerShell (Admin):"
    echo "  wsl --shutdown"
    echo ""
    echo "Then restart WSL and run this script again."
    echo ""
    
    # Continue with CPU mode
    echo "Continuing with CPU mode..."
    DEVICE="cpu"
else
    echo "✅ GPU available"
    nvidia-smi --query-gpu=name,memory.total --format=csv
    DEVICE="cuda"
fi
echo ""

# Step 2: Setup virtual environment
echo "Step 2: Setting up environment..."
if [ ! -d ".venv" ]; then
    uv venv --python 3.10
fi

source .venv/bin/activate

# Step 3: Install dependencies
echo "Step 3: Installing dependencies..."

if [ "$DEVICE" = "cuda" ]; then
    echo "Installing GPU version of PyTorch..."
    uv pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
else
    echo "Installing CPU version of PyTorch..."
    uv pip install torch --index-url https://download.pytorch.org/whl/cpu
fi

echo "Installing transformers and other libs..."
uv pip install transformers accelerate optimum

echo "Installing SafeSquid..."
uv pip install -e .

echo ""

# Step 4: Set environment
export HF_ENDPOINT=https://hf-mirror.com

# Step 5: Run test
echo "Step 5: Running Qwen2.5-3B test..."
echo ""

python test_qwen_ner_full.py

echo ""
echo "========================================"
echo "Complete!"
echo "========================================"

if [ "$DEVICE" = "cpu" ]; then
    echo ""
    echo "💡 Tip: For faster inference, fix GPU access:"
    echo "   1. Run in Windows PowerShell: wsl --shutdown"
    echo "   2. Restart WSL"
    echo "   3. Run: nvidia-smi (should work)"
fi
