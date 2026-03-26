# SafeSquid 测试指南

## 测试目录结构

```
tests/
├── __init__.py                 # 测试包初始化
├── unit/                       # 单元测试（快速、独立）
│   ├── test_processor.py       # Processor 模块测试
│   ├── test_memory.py          # Memory 模块测试
│   ├── test_config.py          # 配置模块测试
│   ├── test_config_integration.py  # 配置集成测试
│   ├── test_subagent_optimizations.py  # 子 Agent 优化测试
│   └── ...
├── integration/                # 集成测试（多组件协作）
│   ├── test_integration.py     # 基础集成测试
│   ├── test_sanitization_integration.py  # 脱敏集成测试
│   ├── test_subagent_integration.py      # 子 Agent 集成测试
│   ├── test_cloud_agent_loop.py          # 云端 Agent Loop 测试
│   ├── test_local_llm_sanitization.py    # 本地 LLM 脱敏测试
│   └── test_streaming.py                 # 流式响应测试
└── conftest.py                 # Pytest fixtures（可选）
```

---

## 运行测试

### 运行所有测试

```bash
# 激活虚拟环境
source .venv/bin/activate

# 运行所有测试
pytest tests/ -v
```

### 运行单元测试

```bash
# 运行所有单元测试
pytest tests/unit/ -v

# 运行特定单元测试
pytest tests/unit/test_processor.py -v
```

### 运行集成测试

```bash
# 运行所有集成测试
pytest tests/integration/ -v

# 运行特定集成测试
pytest tests/integration/test_cloud_agent_loop.py -v
```

### 使用标记过滤测试

```bash
# 只运行单元测试
pytest -m unit -v

# 只运行集成测试
pytest -m integration -v

# 只运行慢速测试
pytest -m slow -v

# 只运行需要 LLM 的测试
pytest -m llm -v
```

### 生成覆盖率报告

```bash
# 生成 HTML 覆盖率报告
pytest --cov=safesquid --cov-report=html

# 生成终端覆盖率报告
pytest --cov=safesquid --cov-report=term-missing

# 查看特定模块覆盖率
pytest --cov=safesquid/processor --cov-report=term-missing
```

---

## 测试标记（Markers）

在测试函数上使用标记来分类：

```python
import pytest

@pytest.mark.unit
def test_something_fast():
    """Fast, isolated unit test."""
    pass

@pytest.mark.integration
def test_multiple_components():
    """Test involving multiple components."""
    pass

@pytest.mark.slow
def test_something_slow():
    """Slow running test."""
    pass

@pytest.mark.llm
def test_with_llm_api():
    """Test requiring LLM API access."""
    pass

@pytest.mark.vllm
def test_with_local_vllm():
    """Test requiring local vLLM service."""
    pass
```

---

## 编写新测试

### 单元测试模板

```python
"""
Test [Module Name]

Tests for [description].
"""

import pytest
from safesquid.[module] import [Class]


class Test[ClassName]:
    """Test [ClassName] functionality."""
    
    @pytest.fixture
    def setup(self):
        """Setup test fixtures."""
        # Setup code here
        yield
        # Teardown code here
    
    def test_basic_functionality(self, setup):
        """Test basic functionality."""
        # Test code here
        assert True
    
    def test_edge_case(self, setup):
        """Test edge case."""
        # Test code here
        assert True
```

### 集成测试模板

```python
"""
Test [Feature] Integration

Integration tests for [feature description].
"""

import pytest
from safesquid.[module1] import [Class1]
from safesquid.[module2] import [Class2]


class Test[Feature]Integration:
    """Test [Feature] integration."""
    
    @pytest.fixture
    def components(self):
        """Setup integrated components."""
        comp1 = Class1()
        comp2 = Class2()
        yield comp1, comp2
    
    @pytest.mark.integration
    def test_component_interaction(self, components):
        """Test interaction between components."""
        comp1, comp2 = components
        result = comp1.do_something(comp2)
        assert result is not None
```

---

## 测试配置

### pytest.ini 选项

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = "test_*.py"
python_functions = "test_*"
asyncio_mode = "auto"
addopts = "-v --tb=short --strict-markers"
markers = [
    "unit",
    "integration",
    "slow",
    "llm",
    "vllm",
]
numprocesses = 0  # Sequential execution
timeout = 300
```

### 使用 conftest.py

创建 `tests/conftest.py` 来定义共享 fixtures：

```python
"""
Shared pytest fixtures for all tests.
"""

import pytest
from safesquid.processor import Sanitizer, PlaceholderMapper


@pytest.fixture
def sanitizer():
    """Create sanitizer instance."""
    return Sanitizer(mode="ner")


@pytest.fixture
def mapper():
    """Create placeholder mapper."""
    return PlaceholderMapper()


@pytest.fixture
def sanitized_text(sanitizer):
    """Create sanitized text for testing."""
    text = "Contact test@example.com"
    sanitized, mapping = sanitizer.sanitize(text)
    return sanitized, mapping
```

---

## 最佳实践

### 1. 测试命名

```python
# ✅ 好的命名
def test_email_sanitization():
    pass

def test_placeholder_mapper_session_isolation():
    pass

# ❌ 避免的命名
def test1():
    pass

def test_stuff():
    pass
```

### 2. 测试组织

```python
# ✅ 按功能分组
class TestSanitizer:
    def test_email(self): ...
    def test_phone(self): ...

class TestMapper:
    def test_session_isolation(self): ...
    def test_ttl_expiration(self): ...

# ❌ 所有测试在一个类
class TestAll:
    def test_something(self): ...
    def test_other_thing(self): ...
```

### 3. 断言清晰

```python
# ✅ 清晰的断言
assert sanitized != original, "Text should be sanitized"
assert len(mapping) > 0, "Should have placeholder mappings"

# ❌ 不清晰的断言
assert sanitized
assert mapping
```

### 4. 使用 Fixtures

```python
# ✅ 使用 fixtures
@pytest.fixture
def sanitizer():
    return Sanitizer()

def test_sanitize(sanitizer):
    result = sanitizer.sanitize("test@example.com")
    assert "[EMAIL:" in result[0]

# ❌ 重复创建
def test_sanitize():
    s = Sanitizer()
    result = s.sanitize("test@example.com")
    assert "[EMAIL:" in result[0]

def test_sanitize_again():
    s = Sanitizer()  # 重复创建
    result = s.sanitize("another@test.com")
    assert "[EMAIL:" in result[0]
```

---

## 常见问题

### Q: 如何跳过某些测试？

```python
@pytest.mark.skip(reason="Not implemented yet")
def test_future_feature():
    pass

@pytest.mark.skipif(condition, reason="Skip if condition")
def test_conditional():
    pass
```

### Q: 如何测试异常？

```python
def test_raises_exception():
    with pytest.raises(ValueError):
        raise ValueError("Expected error")
```

### Q: 如何测试异步代码？

```python
@pytest.mark.asyncio
async def test_async_function():
    result = await async_function()
    assert result is not None
```

### Q: 如何并行运行测试？

```bash
# 安装 pytest-xdist
pip install pytest-xdist

# 使用所有 CPU 核心
pytest -n auto

# 使用特定数量
pytest -n 4
```

---

## 测试报告

### 生成 XML 报告

```bash
pytest --junitxml=test-results.xml
```

### 生成 HTML 报告

```bash
pip install pytest-html
pytest --html=report.html
```

### 查看测试时长

```bash
pytest --durations=10  # 显示最慢的 10 个测试
```

---

## CI/CD 集成

### GitHub Actions 示例

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.10", "3.11", "3.12"]
    
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: ${{ matrix.python-version }}
      
      - name: Install dependencies
        run: |
          pip install -e ".[test]"
      
      - name: Run tests
        run: |
          pytest tests/ -v --cov=safesquid --cov-report=xml
      
      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          file: ./coverage.xml
```

---

**更新时间**: 2026-03-26  
**测试框架**: pytest 7.0+  
**Python 版本**: 3.10+
