#!/bin/bash
# SafeSquid Complete Installation and Test Script
# This script installs all dependencies and runs the complete test suite

set -e

echo "========================================"
echo "SafeSquid Installation & Test Script"
echo "========================================"
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored messages
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check Python version
print_info "Checking Python version..."
python3 --version
PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')

if (( $(echo "$PYTHON_VERSION < 3.10" | bc -l) )); then
    print_error "Python 3.10+ is required. Found: $PYTHON_VERSION"
    exit 1
fi

# Create virtual environment if not exists
if [ ! -d "venv" ]; then
    print_info "Creating virtual environment..."
    python3 -m venv venv
    print_info "Virtual environment created."
else
    print_info "Virtual environment already exists."
fi

# Activate virtual environment
print_info "Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
print_info "Upgrading pip..."
pip install --upgrade pip

# Install base dependencies
print_info "Installing base dependencies..."
pip install -e .

# Install ML dependencies (for NER model)
print_info "Installing ML dependencies (transformers, torch, sentencepiece)..."
pip install -e ".[ml]"

# Install test dependencies
print_info "Installing test dependencies..."
pip install pytest pytest-asyncio pytest-cov aiohttp httpx

# Install development dependencies
print_info "Installing development dependencies..."
pip install -e ".[dev]" 2>/dev/null || print_warn "Dev dependencies not available, skipping..."

# Verify installations
print_info "Verifying installations..."

echo ""
echo "=== Installed Packages ==="
pip list | grep -E "safesquid|transformers|torch|sentencepiece|pytest|aiohttp|httpx|pyyaml|pydantic|langgraph|openai"
echo ""

# Run tests
print_info "Running complete test suite..."

echo ""
echo "========================================"
echo "Running Tests"
echo "========================================"
echo ""

# Create test output directory
mkdir -p test_results

# Run configuration tests
print_info "Running configuration tests..."
pytest tests/test_config_integration.py -v --tb=short --cov=safesquid.config --cov-report=html:test_results/config_cov 2>&1 | tee test_results/config_tests.log

# Run processor tests
print_info "Running processor tests..."
pytest tests/test_processor.py -v --tb=short --cov=safesquid.processor --cov-report=html:test_results/processor_cov 2>&1 | tee test_results/processor_tests.log

# Run subagent optimization tests
print_info "Running subagent optimization tests..."
pytest tests/test_subagent_optimizations.py -v --tb=short --cov=safesquid.agent.subagent --cov-report=html:test_results/subagent_cov 2>&1 | tee test_results/subagent_tests.log

# Run local LLM sanitization tests
print_info "Running local LLM sanitization tests..."
pytest tests/test_local_llm_sanitization.py -v -s --tb=short 2>&1 | tee test_results/local_llm_tests.log

# Run cloud agent loop tests
print_info "Running cloud agent loop tests..."
pytest tests/test_cloud_agent_loop.py -v -s --tb=short 2>&1 | tee test_results/cloud_agent_tests.log

# Run subagent integration tests
print_info "Running subagent integration tests..."
pytest tests/test_subagent_integration.py -v --tb=short 2>&1 | tee test_results/subagent_integration_tests.log

# Generate combined coverage report
print_info "Generating combined coverage report..."
pytest tests/ --cov=safesquid --cov-report=html:test_results/full_cov --cov-report=term-missing 2>&1 | tee test_results/coverage.log

# Summary
echo ""
echo "========================================"
echo "Test Summary"
echo "========================================"
echo ""

# Count results
TOTAL_TESTS=$(grep -h "passed" test_results/*.log | tail -1 | grep -oP '\d+(?= passed)' || echo "0")
FAILED_TESTS=$(grep -h "failed" test_results/*.log | tail -1 | grep -oP '\d+(?= failed)' || echo "0")
SKIPPED_TESTS=$(grep -h "skipped" test_results/*.log | tail -1 | grep -oP '\d+(?= skipped)' || echo "0")

print_info "Total Tests: $TOTAL_TESTS"
if [ "$FAILED_TESTS" != "0" ]; then
    print_warn "Failed Tests: $FAILED_TESTS"
else
    print_info "Failed Tests: $FAILED_TESTS"
fi
print_info "Skipped Tests: $SKIPPED_TESTS"

echo ""
echo "========================================"
echo "Coverage Reports"
echo "========================================"
echo ""
print_info "Full coverage: test_results/full_cov/index.html"
print_info "Config coverage: test_results/config_cov/index.html"
print_info "Processor coverage: test_results/processor_cov/index.html"
print_info "Subagent coverage: test_results/subagent_cov/index.html"

echo ""
echo "========================================"
echo "Installation & Testing Complete!"
echo "========================================"
echo ""
print_info "Virtual environment: venv/"
print_info "To activate: source venv/bin/activate"
print_info "Test logs: test_results/"
print_info "Coverage reports: test_results/*/index.html"

# Deactivate virtual environment
deactivate

echo ""
print_info "Done!"
