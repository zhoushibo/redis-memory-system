# Redis Memory System - Redis + Markdown 混合记忆系统

**高性能记忆存储与检索（0.1s 写入，0.05s 读取）**

---

## 📋 简介

**Redis + Markdown 混合架构**，兼顾性能与可读性：

- **Redis 优先写入**（0.1s）- 高性能实时查询
- **Markdown 异步归档** - 人类可读，Git 版本控制
- **降级机制** - Redis 宕机时自动降级到 Markdown

---

## 🚀 快速开始

### 安装依赖

```bash
pip install redis
```

### 使用示例

```python
from redis_memory_manager import RedisMemoryManager
from hybrid_memory_manager import HybridMemoryManager

# 创建 Redis 记忆管理器
redis_manager = RedisMemoryManager()

# 添加记忆
memory_id = redis_manager.add_memory(
    employee_name="worker_1",
    memory_type="task_result",
    content="Completed novel chapter 1"
)

# 搜索记忆
results = redis_manager.search_memory("novel", limit=5)
for item in results:
    print(f"[{item['employee']}] {item['content']}")


# 创建混合记忆管理器（推荐 ⭐）
hybrid_manager = HybridMemoryManager()

# 添加记忆（先写 Redis，后归档 Markdown）
memory_id = hybrid_manager.add_memory(
    employee_name="worker_2",
    memory_type="task_result",
    content="Completed bug fix",
    important=False
)

# 自动异步归档到 `memory/YYYY-MM-DD.md`
```

---

## 📊 性能对比

| 操作 | Markdown | Redis | 混合方案 | 提升 |
|------|----------|-------|---------|------|
| **写入** | 0.5s | 0.1s | 0.1s | 5x ⚡ |
| **读取** | 1s | 0.05s | 0.05s | 20x ⚡ |
| **搜索** | 5s | 0.5s* | 0.5-1s | 5-10x ⚡ |

**说明：** * 如果安装了 RediSearch 模块，搜索性能可达 0.5s；否则降级为遍历搜索（0.5-1s）

---

## 🏗️ 架构设计

### 混合架构

```
┌──────────────────────────────────────────┐
│      HybridMemoryManager（混合管理器）   │
│                                           │
│  add_memory() → add_memory_safe()         │
│  search_memory() → 查询 Redis + Markdown │
└────┬────────────────────────┬───────────┘
     ↓                        ↓
┌──────────────┐        ┌──────────────┐
│ Redis（优先）│        │ Markdown     │
│              │        │（归档）      │
├──────────────┤        ├──────────────┤
│ 0.1s 写入    │        │ 异步归档     │
│ 短期记忆    │        │ 人类可读     │
│ 搜索索引    │        │ Git 版本控制 │
│（降级方案） │        │ 长期备份     │
└──────────────┘        └──────────────┘
     │                         │
     ↓                         ↓
降级机制：                  长期备份
Redis 宰机 → Markdown   永久存储
```

---

## 🛡️ 特性

### RedisMemoryManager

- ✅ 高性能读写（0.1s 写入，0.05s 读取）
- ✅ 短期记忆（FIFO，最多 10 条每个员工）
- ✅ 长期记忆（完整历史）
- ✅ 搜索功能（RediSearch 或降级遍历）
- ✅ 健康检查
- ✅ 统计信息

### HybridMemoryManager

- ✅ Redis 优先写入（0.1s）
- ✅ Markdown 异步归档（人类可读）
- ✅ 降级机制（Redis 宰机 → Markdown）
- ✅ 自动重试（归档失败）
- ✅ 数据一致性检查（可选）

---

## ⚙️ 配置

### Redis 配置

```python
from redis_memory_manager import RedisMemoryManager

# 默认配置：localhost:6379
manager = RedisMemoryManager()

# 自定义配置
manager = RedisMemoryManager(
    redis_host="localhost",
    redis_port=6379,
    redis_db=0
)
```

### Hybrid 配置

```python
from hybrid_memory_manager import HybridMemoryManager

# 默认配置
manager = HybridMemoryManager()

# 自定义配置
manager = HybridMemoryManager(
    redis_host="localhost",
    redis_port=6379,
    redis_db=0,
    markdown_dir="memory"
)
```

---

## 🚨 RediSearch 状态

**当前状态：** 使用降级方案（遍历搜索）

**原因：**
- Redis 未安装 RediSearch 模块
- 降级方案性能足够（0.5-1s 搜索最近 100 条）
- 零成本（无需安装）

**如需启用 RediSearch：**
1. 安装 Redis Stack（包含 RediSearch）
2. 或手动安装 RediSearch 模块
3. 重启服务，自动启用索引搜索（0.5s）

**详细决策：** 参考 `DECISION.md`

---

## 📄 相关文档

- **架构设计：** `ARCHITECTURE.md`
- **决策记录：** `DECISION.md`

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

---

## 📄 许可证

MIT License

---

**项目主页：** https://github.com/zhoushibo/redis-memory-system
