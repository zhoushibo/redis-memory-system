#!/usr/bin/env python3
"""
Hybrid Memory Manager - 混合记忆管理器（Redis + Markdown）

功能：Redis 高速读写 + Markdown 可读归档
"""

import json
import uuid
import threading
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path
import time
import logging

# 导入 Redis Memory Manager
from redis_memory_manager import RedisMemoryManager

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class HybridMemoryManager:
    """混合记忆管理器（Redis + Markdown）"""

    def __init__(
        self,
        redis_host="localhost",
        redis_port=6379,
        redis_db=0,
        markdown_dir="memory"
    ):
        """初始化混合记忆管理器"""
        # Redis 管理器
        self.redis_manager = RedisMemoryManager(redis_host, redis_port, redis_db)

        # Markdown 目录
        self.markdown_dir = Path(markdown_dir)
        self.markdown_dir.mkdir(exist_ok=True)

        # 降级模式标志
        self.fallback_mode = False

    def health_check(self) -> Dict[str, Any]:
        """健康检查"""
        redis_health = self.redis_manager.health_check()

        # 检查 Markdown 目录
        markdown_dir_ok = self.markdown_dir.exists() and self.markdown_dir.is_dir()

        # 如果 Redis 不健康，启用降级模式
        if not redis_health.get("healthy"):
            self.fallback_mode = True
            logger.warning("[HybridMemoryManager] Fallback mode enabled")
        else:
            self.fallback_mode = False

        return {
            "redis_healthy": redis_health.get("healthy", False),
            "markdown_dir_ok": markdown_dir_ok,
            "fallback_mode": self.fallback_mode,
            "message": "Hybrid system healthy"
        }

    def add_memory(
        self,
        employee_name: str,
        memory_type: str,
        content: str,
        important: bool = False,
        archive_to_markdown: bool = True
    ) -> str:
        """添加记忆（Redis 优先，Markdown 归档）"""

        # 降级模式：直接写入 Markdown
        if self.fallback_mode:
            logger.warning("[HybridMemoryManager] Fallback: Writing to Markdown only")
            memory_id = str(uuid.uuid4())
            self._archive_to_markdown(
                employee_name, memory_type, memory_id, content, important
            )
            return memory_id

        # 正常模式：写入 Redis
        memory_id = self.redis_manager.add_memory(
            employee_name, memory_type, content, important
        )

        # 异步归档到 Markdown
        if archive_to_markdown:
            threading.Thread(
                target=self._archive_to_markdown_safe,
                args=(employee_name, memory_type, memory_id, content, important),
                daemon=True
            ).start()

        return memory_id

    def search_memory(
        self,
        query: str,
        employee_name: Optional[str] = None,
        memory_type: Optional[str] = None,
        important_only: bool = False,
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索记忆（先 Redis，后 Markdown）"""

        # 降级模式：只搜索 Markdown
        if self.fallback_mode:
            logger.warning("[HybridMemoryManager] Fallback: Searching Markdown only")
            return self._search_markdown(query, limit)

        # 正常模式：先搜索 Redis
        results = self.redis_manager.search_memory(
            query, employee_name, memory_type, important_only, limit
        )

        # Redis 结果足够，直接返回
        if len(results) >= limit:
            return results

        # Redis 不足，从 Markdown 补充
        markdown_results = self._search_markdown(query, limit - len(results))
        results.extend(markdown_results)

        return results

    def get_short_term(self, employee_name: str, limit: int = 10) -> List[Dict[str, Any]]:
        """获取短期记忆"""
        # 降级模式：返回空
        if self.fallback_mode:
            return []

        # 正常模式：从 Redis 获取
        return self.redis_manager.get_short_term(employee_name, limit)

    def get_recent_memory(self, limit: int = 20) -> List[Dict[str, Any]]:
        """获取最近的记忆"""
        # 降级模式：从 Markdown 获取
        if self.fallback_mode:
            return self._search_markdown("", limit)

        # 正常模式：从 Redis 获取
        return self.redis_manager.get_recent_memory(limit)

    def get_memory(self, memory_id: str) -> Optional[Dict[str, Any]]:
        """获取单条记忆（通过 ID）"""
        # 先从 Redis 获取
        result = self.redis_manager.get_memory(memory_id)
        if result:
            return result

        # Redis 不到，从 Markdown 搜索
        markdown_results = self._search_markdown(memory_id, 1)
        if markdown_results:
            return markdown_results[0]

        return None

    def _archive_to_markdown(
        self,
        employee_name: str,
        memory_type: str,
        memory_id: str,
        content: str,
        important: bool
    ):
        """归档到 Markdown（同步）"""
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            markdown_file = self.markdown_dir / f"{today}.md"

            # 格式化 Markdown
            timestamp = datetime.now().isoformat()
            important_tag = " [IMPORTANT]" if important else ""

            markdown_content = f"""
### {timestamp} - {employee_name}{important_tag}

**ID:** {memory_id}
**Type:** {memory_type}
**Content:** {content}

---
"""

            # 追加到文件
            with open(markdown_file, 'a', encoding='utf-8') as f:
                f.write(markdown_content)

            logger.info(f"[HybridMemoryManager] Archived to Markdown: {markdown_file}")

        except Exception as e:
            logger.error(f"[HybridMemoryManager] Markdown archive failed: {e}")

    def _archive_to_markdown_safe(
        self,
        employee_name: str,
        memory_type: str,
        memory_id: str,
        content: str,
        important: bool,
        max_retries: int = 3
    ):
        """归档到 Markdown（带重试，异步）"""
        for attempt in range(max_retries):
            try:
                self._archive_to_markdown(
                    employee_name, memory_type, memory_id, content, important
                )
                return

            except Exception as e:
                logger.error(
                    f"[HybridMemoryManager] Markdown archive failed "
                    f"(attempt {attempt + 1}/{max_retries}): {e}"
                )

                # 重试前等待（指数退避）
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)

                # 最后一次失败，记录到日志
                if attempt == max_retries - 1:
                    logger.error(
                        f"[HybridMemoryManager] Markdown archive final failed, "
                        f"memory ID: {memory_id}"
                    )

    def _search_markdown(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """搜索 Markdown 文件（降级方案）"""
        try:
            results = []
            today = datetime.now().strftime("%Y-%m-%d")
            markdown_file = self.markdown_dir / f"{today}.md"

            # 检查文件是否存在
            if not markdown_file.exists():
                return []

            # 读取文件（降级：使用 read 工具）
            try:
                with open(markdown_file, 'r', encoding='utf-8') as f:
                    content = f.read()
            except:
                # 如果无法读取，返回空
                return []

            # 简单字符串匹配
            if query:
                # 搜索包含 query 的行
                lines = content.split('\n')
                for i, line in enumerate(lines):
                    if query.lower() in line.lower():
                        # 提取记忆上下文
                        context = self._extract_context(lines, i)
                        results.append({
                            "content": context,
                            "source": "markdown"
                        })
                        if len(results) >= limit:
                            break
            else:
                # 无查询，返回最近的记忆
                lines = content.split('---')[-10:]  # 最近 10 条
                for line in lines:
                    if line.strip():
                        results.append({
                            "content": line.strip(),
                            "source": "markdown"
                        })
                        if len(results) >= limit:
                            break

            return results

        except Exception as e:
            logger.error(f"[HybridMemoryManager] Markdown search failed: {e}")
            return []

    def _extract_context(self, lines: List[str], index: int) -> str:
        """提取记忆上下文（上下 2 行）"""
        start = max(0, index - 2)
        end = min(len(lines), index + 3)
        return '\n'.join(lines[start:end])

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return self.redis_manager.get_stats()


if __name__ == "__main__":
    # 测试 Hybrid Memory Manager
    print("=" * 60)
    print("Hybrid Memory Manager Test")
    print("=" * 60)

    # 初始化
    manager = HybridMemoryManager()

    print("\n[1] Health Check")
    health = manager.health_check()
    print(f"Healthy: {health}")

    print("\n[2] Add Test Memories")
    test_memories = [
        ("worker_1", "task_result", "Completed novel chapter 2", False),
        ("worker_2", "task_result", "Completed bug fix", False),
        ("main_agent", "decision", "Decided to refactor context keeper", True),
        ("context_keeper", "context", "Retrieved recent memories", False),
        ("scribe", "record", "Recorded today's meeting", False),
    ]

    for employee, mem_type, content, important in test_memories:
        memory_id = manager.add_memory(employee, mem_type, content, important)
        print(f"OK [{employee}] {mem_type}: {content} (ID: {memory_id[:8]}...)")

        # 等待一下，让异步归档完成
        time.sleep(0.1)

    print("\n[3] Search Memories")
    results = manager.search_memory("novel")
    print(f"Search results ('novel'): {len(results)} items")
    for item in results[:3]:
        print(f"  - {item.get('employee', 'N/A')}: {item.get('content', 'N/A')}")

    print("\n[4] Get Short Term")
    short_term = manager.get_short_term("worker_1")
    print(f"Worker 1 short term: {len(short_term)} items")

    print("\n[5] Get Recent Memory")
    recent = manager.get_recent_memory(5)
    print(f"Recent 5 memories:")
    for item in recent[:3]:
        print(f"  - {item.get('employee', 'N/A')}: {item.get('content', 'N/A')}")

    print("\n[6] Get Statistics")
    stats = manager.get_stats()
    print(f"Long memory: {stats.get('long_memory_count', 0)} items")
    print(f"Short memory: {stats.get('short_memory_count', 0)} items")

    print("\n" + "=" * 60)
    print("OK Test completed")
    print("=" * 60)
