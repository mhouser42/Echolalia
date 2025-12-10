import asyncio
import time
import logging
from typing import Any, Callable

logger = logging.getLogger('NarratorBot')

class MessageQueue:
    def __init__(self, discord_rate_limit: float = 1.0, api_rate_limit: float = 1.0, active_channels_checker=None) -> None:
        self.queue: asyncio.Queue[Any] = asyncio.Queue()
        self.last_sent: float = 0
        self.discord_rate_limit: float = discord_rate_limit
        self.api_rate_limit: float = api_rate_limit
        self.last_api_request: float = 0
        self.typing_users: set[Any] = set()
        self.last_typing_time: float = 0
        self.typing_check_task: Any = None
        self.processing_lock: asyncio.Lock = asyncio.Lock()
        self.is_processing: bool = False
        self.messages: list[Any] = []
        self.char_count: int = 0
        self.batch_task: Any = None
        self.last_message_time: float = 0
        self.llm_lock: asyncio.Lock = asyncio.Lock()
        self.api_semaphore: asyncio.Semaphore = asyncio.Semaphore(1)
        self.active_channels_checker = active_channels_checker

    async def put(self, item: Any) -> None:
        logger.debug(f"Adding item to queue: {item}")
        await self.queue.put(item)

    async def get(self) -> Any:
        return await self.queue.get()

    async def send_message(self, channel: Any) -> None:
        if self.active_channels_checker and hasattr(channel, 'id'):
            if not self.active_channels_checker(channel.id):
                logger.warning(f"Attempted to send message to inactive channel {channel.id} ({getattr(channel, 'name', 'Unknown')})")
                return

        async with self.processing_lock:
            if self.queue.empty() or self.is_processing:
                return
            self.is_processing = True
        try:
            current_time = time.time()
            if current_time - self.last_sent < self.discord_rate_limit:
                await asyncio.sleep(self.discord_rate_limit - (current_time - self.last_sent))
            item = await self.get()
            if asyncio.iscoroutinefunction(item):
                await self.wait_for_api()
                result = await item()
                if isinstance(result, str):
                    await channel.send(result)
            elif asyncio.iscoroutine(item):
                await self.wait_for_api()
                result = await item
                if isinstance(result, str):
                    await channel.send(result)
            elif isinstance(item, str):
                await channel.send(item)
            self.last_sent = time.time()
            self.queue.task_done()
        finally:
            async with self.processing_lock:
                self.is_processing = False

    async def wait_for_api(self) -> bool:
        async with self.api_semaphore:
            current_time = time.time()
            if current_time - self.last_api_request < self.api_rate_limit:
                await asyncio.sleep(self.api_rate_limit - (current_time - self.last_api_request))
            self.last_api_request = time.time()
            return True

    async def api_request_allowed(self) -> bool:
        async with self.llm_lock:
            return await self.wait_for_api()

    async def execute_api_task(self, api_func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Execute an API task with rate limiting."""
        func_name = api_func.__name__ if hasattr(api_func, '__name__') else str(api_func)
        request_id = f"{id(api_func)}-{int(time.time())}"

        logger.debug(f"[{request_id}] Requesting execution of API task: {func_name}")

        if self.llm_lock.locked():
            logger.debug(f"[{request_id}] PARALLEL REQUEST DETECTED! Waiting for llm_lock to be released...")

        async with self.llm_lock:
            logger.debug(f"[{request_id}] Acquired llm_lock for {func_name}")
            try:
                logger.debug(f"[{request_id}] Waiting for API rate limit")
                await self.wait_for_api()
                logger.debug(f"[{request_id}] API rate limit satisfied, executing {func_name}")

                start_time = time.time()
                result = await api_func(*args, **kwargs)
                duration = time.time() - start_time

                logger.debug(f"[{request_id}] API task {func_name} completed in {duration:.2f}s")
                return result
            except Exception as e:
                logger.error(f"[{request_id}] Error executing API task {func_name}: {str(e)}", exc_info=True)
                raise
            finally:
                logger.debug(f"[{request_id}] Released llm_lock for {func_name}")
