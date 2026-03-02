#!/usr/bin/env python3
"""
Redis Memory Manager - Redis 记忆管理器

功能：高性能记忆存储与检索（0.1s 写入，0.05s 读取）
"""

import json
import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
import redis


class RedisMemoryManager:
    """Redis 记忆管理器"""

    def __init__(self, redis_host="localhost", redis_port=6379, redis_db=0):
        """初始化 Redis 连接"""
        self.redis = redis.Redis(
            host=redis_host,
            port=redis_port,
            db=redis_db,
            decode_responses=True
        )
        self.short_term_max = 10  # 短期记忆最大条数
        self.search_available = False  # 搜索功能是否可用

        # 初始化搜索索引
        self._init_search_index()

    def _init_search_index(self):
        """初始化 RediSearch 索引"""
        try:
            # 检查 RediSearch 是否可用
            self.redis.ft("memory:index").info()
            print("[RedisMemoryManager] OK RediSearch index exists")
            self.search_available = True
        except Exception as e:
            # 检查是否是 RediSearch 不可用的错误
            if "unknown command" in str(e) or "FT.INFO" in str(e):
                print("[RedisMemoryManager] WARNING RediSearch unavailable, search disabled")
                self.search_available = False
                return

            # 索引不存在，创建索引
            try:
                self.redis.ft("memory:index").create_index(
                    (
                        redis.commands.search.field.TextField("content"),
                        redis.commands.search.field.TagField("employee"),
                        redis.commands.search.field.TagField("type"),
                        redis.commands.search.field.TagField("important"),
                        redis.commands.search.field.NumericField("timestamp_unix"),
                    )
                )
                print("[RedisMemoryManager] OK RediSearch index created")
                self.search_available = True
            except Exception as e2:
                print(f"[RedisMemoryManager] ERROR Failed to create RediSearch index: {e2}")
                self.search_available = False

    def health_check(self) -> Dict[str, Any]:
        """健康检查"""
        try:
            # 1. Ping 测试
            self.redis.ping()

            # 2. 内存检查
            info = self.redis.info("memory")
            memory_usage = info["used_memory"] / (1024 * 1024)  # MB

            # 3. 检查索引（如果可用）
            index_count = 0
            if self.search_available:
                try:
                    index_info = self.redis.ft("memory:index").info()
                    index_count = index_info.get("num_docs", 0)
                except:
                    pass

            return {
                "healthy": True,
                "memory_usage_mb": round(memory_usage, 2),
                "index_count": index_count,
                "search_available": self.search_available,
                "message": "Redis is healthy"
            }
        except Exception as e:
            return {
                "healthy": False,
                "error": str(e),
                "message": "Redis health check failed"
            }

    def add_memory(
        self,
        employee_name: str,
        memory_type: str,
        content: str,
        important: bool = False
    ) -> str:
        """添加记忆（返回记忆 ID）"""
        memory_id = str(uuid.uuid4())
        timestamp = datetime.now().isoformat()
        timestamp_unix = int(datetime.now().timestamp())

        memory_data = {
            "id": memory_id,
            "timestamp": timestamp,
            "timestamp_unix": timestamp_unix,
            "employee": employee_name,
            "type": memory_type,
            "content": content,
            "important": "true" if important else "false"
        }

        # 1. 添加到短期记忆（FIFO，最多 10 条）
        short_key = f"memory:short:{employee_name}"
        pipe = self.redis.pipeline()
        pipe.lpush(short_key, json.dumps(memory_data))
        pipe.ltrim(short_key, 0, self.short_term_max - 1)
        pipe.expire(short_key, 86400)  # 过期时间：1 天
        pipe.execute()

        # 2. 添加到长期记忆
        long_key = f"memory:long:history"
        self.redis.rpush(long_key, json.dumps(memory_data))

        return memory_id

    def get_memory(self, memory_id: str) -> Optional[Dict[str, Any]]:
        """获取单条记忆（通过 ID）"""
        long_key = "memory:long:history"

        # 遍历长期记忆（可以优化：建立 ID 索引）
        for item in self.redis.lrange(long_key, 0, -1):
            data = json.loads(item)
            if data.get("id") == memory_id:
                return data

        return None

    def get_short_term(self, employee_name: str, limit: int = 10) -> List[Dict[str, Any]]:
        """获取短期记忆（最近 N 条）"""
        short_key = f"memory:short:{employee_name}"
        items = self.redis.lrange(short_key, 0, limit - 1)

        return [json.loads(item) for item in items]

    def search_memory(
        self,
        query: str,
        employee_name: Optional[str] = None,
        memory_type: Optional[str] = None,
        important_only: bool = False,
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索记忆（RediSearch 或降级方案）"""

        # 检查搜索功能是否可用
        if not self.search_available:
            # 降级：遍历长期记忆
            print("[RedisMemoryManager] WARNING Search unavailable, using fallback")
            return self._search_memory_fallback(
                query, employee_name, memory_type, important_only, limit
            )

        # RediSearch 可用，使用 RediSearch
        try:
            from redis.commands.search.query import Query

            # 构建 RediSearch 查询
            search_query_str = query

            # 添加过滤条件
            filters = []

            if employee_name:
                filters.append(f"@employee:{{{employee_name}}}")

            if memory_type:
                filters.append(f"@type:{{{memory_type}}}")

            if important_only:
                filters.append("@important:{true}")

            if filters:
                search_query_str = " ".join(filters) + " " + search_query_str

            # 执行搜索
            search_query = Query(search_query_str).limit(0, limit)

            results = self.redis.ft("memory:index").search(search_query)

            # 将 RediSearch 文档转换为字典
            result_dicts = []
            for doc in results.docs:
                result_dict = {}
                for field in ["id", "content", "employee", "type", "important", "timestamp"]:
                    if hasattr(doc, field):
                        result_dict[field] = getattr(doc, field)
                result_dicts.append(result_dict)

            return result_dicts

        except Exception as e:
            print(f"[RedisMemoryManager] ERROR RediSearch failed, using fallback: {e}")
            return self._search_memory_fallback(
                query, employee_name, memory_type, important_only, limit
            )

    def _search_memory_fallback(
        self,
        query: str,
        employee_name: Optional[str] = None,
        memory_type: Optional[str] = None,
        important_only: bool = False,
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索记忆（降级方案：遍历长期记忆）"""

        results = []
        long_key = "memory:long:history"
        items = self.redis.lrange(long_key, -100, -1)  # 只搜索最近 100 条

        for item in items:
            data = json.loads(item)

            # 过滤条件
            if employee_name and data.get("employee") != employee_name:
                continue

            if memory_type and data.get("type") != memory_type:
                continue

            if important_only and data.get("important") != "true":
                continue

            # 关键词匹配
            if query.lower() in data.get("content", "").lower():
                results.append(data)

            if len(results) >= limit:
                break

        return results

    def get_recent_memory(self, limit: int = 20) -> List[Dict[str, Any]]:
        """获取最近的记忆（从长期记忆）"""
        long_key = "memory:long:history"
        items = self.redis.lrange(long_key, -limit, -1)

        return [json.loads(item) for item in items]

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        try:
            # 1. 长期记忆总数
            long_count = self.redis.llen("memory:long:history")

            # 2. 短期记忆总数（所有员工）
            short_keys = list(self.redis.scan_iter("memory:short:*"))
            short_count = sum(self.redis.llen(key) for key in short_keys)

            # 3. 索引文档数（如果可用）
            index_count = 0
            if self.search_available:
                try:
                    index_info = self.redis.ft("memory:index").info()
                    index_count = index_info.get("num_docs", 0)
                except:
                    pass

            # 4. 内存使用
            info = self.redis.info("memory")
            memory_usage_mb = info["used_memory"] / (1024 * 1024)

            return {
                "long_memory_count": long_count,
                "short_memory_count": short_count,
                "index_count": index_count,
                "search_available": self.search_available,
                "memory_usage_mb": round(memory_usage, 2)
            }
        except Exception as e:
            return {
                "error": str(e)
            }

    def clear_short_term(self, employee_name: str):
        """清空短期记忆（某个员工）"""
        short_key = f"memory:short:{employee_name}"
        self.redis.delete(short_key)

    def clear_all_short_term(self):
        """清空所有短期记忆"""
        keys = list(self.redis.scan_iter("memory:short:*"))
        if keys:
            self.redis.delete(*keys)


if __name__ == "__main__":
    # 测试 Redis Memory Manager
    print("=" * 60)
    print("Redis Memory Manager Test")
    print("=" * 60)

    # 初始化
    manager = RedisMemoryManager()

    print("\n[1] Health Check")
    health = manager.health_check()
    print(f"Healthy: {health}")

    print("\n[2] Add Test Memories")
    test_memories = [
        ("worker_1", "task_result", "Completed novel chapter 1"),
        ("worker_2", "task_result", "Completed code refactoring"),
        ("main_agent", "decision", "Decided to use Redis + Markdown hybrid"),
        ("context_keeper", "context", "Retrieved relevant memories"),
        ("scribe", "record", "Recorded expert meeting conclusion"),
    ]

    for employee, mem_type, content in test_memories:
        memory_id = manager.add_memory(employee, mem_type, content)
        print(f"OK [{employee}] {mem_type}: {content} (ID: {memory_id[:8]}...)")

    print("\n[3] Get Short Term Memories")
    short_term = manager.get_short_term("worker_1")
    print(f"Worker 1 short term: {len(short_term)} items")
    for item in short_term:
        print(f"  - {item['content']}")

    print("\n[4] Search Memories")
    results = manager.search_memory("novel")
    print(f"Search results ('novel'): {len(results)} items")
    for item in results:
        print(f"  - {item.get('employee', 'N/A')}: {item.get('content', 'N/A')}")

    print("\n[5] Get Recent Memories")
    recent = manager.get_recent_memory(5)
    print(f"Recent 5 memories:")
    for item in recent:
        print(f"  - [{item['employee']}] {item['content']}")

    print("\n[6] Get Statistics")
    stats = manager.get_stats()
    print(f"Long memory: {stats.get('long_memory_count', 0)} items")
    print(f"Short memory: {stats.get('short_memory_count', 0)} items")
    print(f"Index docs: {stats.get('index_count', 0)} items")
    print(f"Search available: {stats.get('search_available', False)}")
    print(f"Memory usage: {stats.get('memory_usage_mb', 0)} MB")

    print("\n" + "=" * 60)
    print("OK Test completed")
    print("=" * 60)
