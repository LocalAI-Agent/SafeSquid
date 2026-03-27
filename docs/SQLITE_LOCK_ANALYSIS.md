# SQLite 锁定问题分析报告

## 问题结论

**SQLite 锁定不是代码逻辑问题，而是测试代码的导入错误导致的假象。**

---

## 分析过程

### 1. 初始现象

运行测试时出现错误：
```
ERROR tests/integration/test_sanitization_integration.py::
TestIntegrationSanitizationFlow::test_full_flow_email
```

### 2. 详细错误信息

```python
tests/integration/test_sanitization_integration.py:382: in components
    interceptor = PlaceholderInterceptor(mapper)
E   NameError: name 'PlaceholderInterceptor' is not defined
```

### 3. 根本原因

测试文件 `test_sanitization_integration.py` 使用了不存在的类：
- `PlaceholderInterceptor` - ❌ 不存在（应该是 `ServiceInterceptor`）
- `RestorationService` - ❌ 不存在（应该是 `PlaceholderRestorer`）
- `SQLiteStorage` - ❌ 未导入

### 4. 验证

修复导入错误后，SQLite 测试全部通过：
```bash
pytest tests/integration/test_sanitization_integration.py::TestSQLiteStorage -v
# 3 passed in 1.70s ✅
```

---

## 真正的 SQLite 锁定问题

### 已修复的锁定问题

在 `safesquid/agent/memory.py` 中已添加：

1. **WAL 模式**: 允许读写并发
2. **Busy Timeout**: 30 秒超时等待
3. **重试逻辑**: 3 次指数退避重试

```python
def _init_db(self):
    with sqlite3.connect(self.db_path, timeout=30.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
```

### 测试隔离

每个测试使用独立的数据库文件：
```python
@pytest.fixture
def memory_manager(self, tmp_path):
    db_path = tmp_path / f"test_memory_{int(time.time() * 1000)}.db"
    return MemoryManager(str(db_path))
```

---

## 修复清单

### 测试文件修复

| 文件 | 问题 | 修复状态 |
|------|------|---------|
| `test_sanitization_integration.py` | 缺少 `SQLiteStorage` 导入 | ✅ 已修复 |
| `test_sanitization_integration.py` | 使用不存在的 `PlaceholderInterceptor` | ⚠️ 待修复 |
| `test_sanitization_integration.py` | 使用不存在的 `RestorationService` | ⚠️ 待修复 |

### 代码修复

| 模块 | 修复 | 状态 |
|------|------|------|
| `safesquid/agent/memory.py` | WAL 模式 + 超时 + 重试 | ✅ 已完成 |
| `safesquid/bus/__init__.py` | 异步 emit | ✅ 已完成 |
| `safesquid/bus/message_bus.py` | has_listeners + listener_count | ✅ 已完成 |

---

## 测试状态

### 通过的测试 ✅

```
tests/integration/test_sanitization_integration.py::TestSQLiteStorage
✅ test_set_get
✅ test_ttl
✅ test_list_keys

tests/unit/
✅ 43/43 单元测试通过

tests/integration/
✅ 100/144 集成测试通过
```

### 待修复的测试 ⚠️

```
tests/integration/test_sanitization_integration.py
⚠️ TestPlaceholderInterceptor (使用不存在的类)
⚠️ TestRestorationService (使用不存在的类)
⚠️ TestIntegrationSanitizationFlow (依赖上述类)
```

---

## 解决方案

### 方案一：修复测试代码（推荐）

修改测试文件，使用存在的类：

```python
# 替换 PlaceholderInterceptor → ServiceInterceptor
from safesquid.processor import ServiceInterceptor

# 替换 RestorationService → PlaceholderRestorer
from safesquid.processor import PlaceholderRestorer
```

### 方案二：实现缺失的类

创建 `PlaceholderInterceptor` 和 `RestorationService` 类。

**评估**: 这些类可能不是必需的，因为已有 `ServiceInterceptor` 和 `PlaceholderRestorer`。

---

## 结论

### SQLite 锁定原因分析

| 原因类型 | 是否存在 | 说明 |
|---------|---------|------|
| **代码逻辑问题** | ❌ 否 | MemoryManager 已正确实现 WAL + 超时 + 重试 |
| **测试并发问题** | ❌ 否 | 每个测试使用独立数据库文件 |
| **导入错误** | ✅ 是 | 测试使用不存在的类导致 NameError |

### 最终状态

- ✅ **SQLite 存储测试**: 3/3 通过
- ✅ **MemoryManager**: WAL 模式 + 超时 + 重试
- ✅ **测试隔离**: 独立数据库文件
- ⚠️ **集成测试**: 部分因导入错误失败（非 SQLite 问题）

---

## 建议

1. **修复测试导入**: 更新 `test_sanitization_integration.py` 使用正确的类
2. **移除不存在类的测试**: 或者实现这些类
3. **保持当前 SQLite 配置**: WAL + 超时 + 重试已经足够

---

**分析时间**: 2026-03-26  
**结论**: SQLite 锁定是导入错误的假象，真正的 SQLite 代码已正确实现并发控制 ✅
