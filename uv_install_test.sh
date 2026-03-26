#!/bin/bash
# SafeSquid UV Installation and Test Script
# Uses uv for fast dependency management

set -e

echo "========================================"
echo "SafeSquid UV Installation & Test"
echo "========================================"
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

print_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
print_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
print_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Check if uv is installed
if ! command -v uv &> /dev/null; then
    print_error "uv is not installed. Installing..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi

print_info "UV version: $(uv --version)"

# Remove old virtual environments
if [ -d ".venv" ]; then
    print_info "Removing old .venv..."
    rm -rf .venv
fi

# Create virtual environment with uv
print_info "Creating virtual environment with uv..."
UV_VENV_CLEAR=1 uv venv --python 3.10

# Activate virtual environment
print_info "Activating virtual environment..."
source .venv/bin/activate

# Install core package with uv
print_info "Installing SafeSquid core package..."
uv pip install -e .

# Install test dependencies with uv
print_info "Installing test dependencies..."
uv pip install pytest pytest-asyncio pytest-cov aiohttp httpx

# Install ML dependencies (optional)
if [ "$1" == "--with-ml" ]; then
    print_info "Installing ML dependencies (transformers, torch)..."
    uv pip install transformers torch sentencepiece protobuf
fi

# Verify installations
print_info "Verifying installations..."
python -c "import safesquid; print(f'✅ SafeSquid {safesquid.__version__}')"
python -c "import pytest; print('✅ pytest')"
python -c "import aiohttp; print('✅ aiohttp')"

# Run tests
echo ""
echo "========================================"
echo "Running Tests"
echo "========================================"
echo ""

mkdir -p test_results

# Run configuration tests
print_info "Running configuration tests..."
pytest tests/test_config_integration.py -v --tb=short 2>&1 | tee test_results/config_tests.log

# Run subagent optimization tests
print_info "Running subagent optimization tests..."
pytest tests/test_subagent_optimizations.py -v --tb=short 2>&1 | tee test_results/subagent_tests.log

# Run local LLM tests
print_info "Running local LLM sanitization tests..."
pytest tests/test_local_llm_sanitization.py -v -s --tb=short 2>&1 | tee test_results/local_llm_tests.log

# Run cloud agent tests
print_info "Running cloud agent loop tests..."
pytest tests/test_cloud_agent_loop.py -v -s --tb=short 2>&1 | tee test_results/cloud_agent_tests.log

# Generate coverage report
print_info "Generating coverage report..."
pytest tests/ --cov=safesquid --cov-report=html:test_results/cov --cov-report=term-missing 2>&1 | tee test_results/coverage.log

# Summary
echo ""
echo "========================================"
echo "Test Summary"
echo "========================================"
echo ""

TOTAL=$(grep -h "passed" test_results/*.log 2>/dev/null | tail -1 | grep -oP '\d+(?= passed)' || echo "0")
FAILED=$(grep -h "failed" test_results/*.log 2>/dev/null | tail -1 | grep -oP '\d+(?= failed)' || echo "0")

print_info "Total Tests: $TOTAL"
if [ "$FAILED" != "0" ]; then
    print_warn "Failed: $FAILED"
else
    print_info "Failed: $FAILED"
fi

echo ""
echo "========================================"
echo "UV Environment Ready!"
echo "========================================"
echo ""
print_info "Virtual environment: .venv/"
print_info "Activate: source .venv/bin/activate"
print_info "Test logs: test_results/"
print_info "Coverage: test_results/cov/index.html"
echo ""
print_info "Done!"
