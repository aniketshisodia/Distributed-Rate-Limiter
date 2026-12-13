import math
import time
import redis




class TokenBucketRateLimiter:
    def __init__(self, redis_client, capacity: int, refill_rate: float, key_prefix: str = "rate_limit"):
        self.capacity = float(capacity)
        self.refill_rate = float(refill_rate)
        self.key_prefix = key_prefix
        self.redis = redis_client

    def allow_requests(self, user_id: str, requests: int = 1) -> tuple[int, int]:
        if requests <= 0:
            return 0, 0

        key = f"{self.key_prefix}:{user_id}"  # e.g., "rate_limit:123"
        now = time.time()

        # 1. Get bucket of that user_id
        bucket = self.redis.hgetall(key)

        if not bucket:
            last_time = now
            current_tokens = self.capacity
        else:
            last_time = float(bucket["last_time"])
            current_tokens = float(bucket["tokens"])  

        # 2. Refill tokens based on elapsed time
        elapsed_time = max(0.0, now - last_time)    
        available_tokens = min(self.capacity, current_tokens + elapsed_time * self.refill_rate)  

        # 3. Find accepted and rejected whole requests
        accepted_requests = min(requests, int(available_tokens))  
        rejected_requests = requests - accepted_requests
        remaining_tokens = available_tokens - accepted_requests

        # 4. Save updated data in Redis
        self.redis.hset(
            key,
            mapping={
                "last_time": now,
                "tokens": remaining_tokens,
            },
        )

        # 5. Auto-expire inactive users
        ttl_seconds = math.ceil(self.capacity / self.refill_rate)  # Fixed: integer via math.ceil
        self.redis.expire(key, ttl_seconds)

        return accepted_requests, rejected_requests  # Fixed: added return


if __name__ == "__main__":
    # shared_redis = fakeredis.FakeRedis(decode_responses=True)
    shared_redis = redis.Redis(host="localhost", port=6379, decode_responses=True)

    server_a = TokenBucketRateLimiter(shared_redis, capacity=10, refill_rate=2.0)
    server_b = TokenBucketRateLimiter(shared_redis, capacity=10, refill_rate=2.0)

    print("Server A (requests 6):", server_a.allow_requests("123", requests=6))  # (6, 0)
    print("Server B (requests 6):", server_b.allow_requests("123", requests=6))  # (4, 2)
    print("Redis stored hash:    ", shared_redis.hgetall("rate_limit:123"))
    print("Redis TTL (seconds):  ", shared_redis.ttl("rate_limit:123"))