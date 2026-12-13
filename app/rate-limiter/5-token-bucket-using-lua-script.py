import math
import threading
import redis


# Lua script executed atomically inside Redis in a single round-trip
TOKEN_BUCKET_LUA = """
-- KEYS[1] = Redis key (e.g., "rate_limit:atomic_test_user")
-- ARGV[1] = capacity (float)
-- ARGV[2] = refill_rate (float, tokens per second)
-- ARGV[3] = requested_tokens (int)
-- ARGV[4] = ttl_seconds (int)

local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local requested = tonumber(ARGV[3])
local ttl_seconds = tonumber(ARGV[4])

-- 1. Get Redis's own server time: TIME returns {seconds, microseconds}
local redis_time = redis.call('TIME')
local now = tonumber(redis_time[1]) + (tonumber(redis_time[2]) / 1000000.0)

-- 2. Read existing bucket state (HMGET returns {last_time, tokens})
local bucket = redis.call('HMGET', key, 'last_time', 'tokens')
local last_time = tonumber(bucket[1])
local current_tokens = tonumber(bucket[2])

if last_time == nil or current_tokens == nil then
    last_time = now
    current_tokens = capacity
end

-- 3. Refill tokens based on elapsed time
local elapsed = math.max(0.0, now - last_time)
local available_tokens = math.min(capacity, current_tokens + (elapsed * refill_rate))

-- 4. Calculate whole accepted & rejected requests
local accepted = math.min(requested, math.floor(available_tokens))
local rejected = requested - accepted
local remaining_tokens = available_tokens - accepted

-- 5. Save updated state and reset TTL atomically
redis.call('HSET', key, 'last_time', tostring(now), 'tokens', tostring(remaining_tokens))
redis.call('EXPIRE', key, ttl_seconds)

-- Return {accepted, rejected} back to Python
return {accepted, rejected}
"""


class AtomicRedisTokenBucketRateLimiter:
    def __init__(self, redis_client, capacity: int, refill_rate: float, key_prefix: str = "rate_limit"):
        self.redis = redis_client
        self.capacity = float(capacity)
        self.refill_rate = float(refill_rate)
        self.key_prefix = key_prefix

        # Register the Lua script once so redis-py caches its SHA1 hash (uses fast EVALSHA)
        self.lua_script = self.redis.register_script(TOKEN_BUCKET_LUA)

    def allow_requests(self, user_id: str, requests: int = 1) -> tuple[int, int]:
        if requests <= 0:
            return 0, 0

        # 1. Build namespaced Redis key
        key = f"{self.key_prefix}:{user_id}"

        # 2. Calculate integer TTL so Redis auto-cleans idle buckets once full
        ttl_seconds = math.ceil(self.capacity / self.refill_rate)

        # 3. Execute the Lua script atomically in a single network round-trip
        result = self.lua_script(
            keys=[key],
            args=[self.capacity, self.refill_rate, requests, ttl_seconds],
        )

        # 4. Return (accepted, rejected) as Python integers
        return int(result[0]), int(result[1])


if __name__ == "__main__":
    # Connect to your live Docker Redis container
    r = redis.Redis(host="localhost", port=6379, decode_responses=True)
    user_id = "atomic_test_user"
    key = f"rate_limit:{user_id}"
    r.delete(key)  # Start with a clean slate

    capacity = 10
    num_threads = 50
    barrier = threading.Barrier(num_threads)
    results = []
    results_lock = threading.Lock()

    def worker():
        server_limiter = AtomicRedisTokenBucketRateLimiter(r, capacity=capacity, refill_rate=0.01)
        barrier.wait()  # Release all 50 threads at the exact same instant
        accepted, rejected = server_limiter.allow_requests(user_id, requests=1)
        with results_lock:
            results.append(accepted)

    threads = [threading.Thread(target=worker) for _ in range(num_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    print(f"Bucket capacity:          {capacity}")
    print(f"Total concurrent bursts:  {num_threads}")
    print(f"Total requests accepted:  {sum(results)}  <-- Strictly {capacity}!")
    print(f"Final Redis bucket state: {r.hgetall(key)}")