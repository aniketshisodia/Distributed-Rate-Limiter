import math
import threading
import time
import redis


class NaiveRedisTokenBucketRateLimiter:
    def __init__(self, redis_client, capacity: int, refill_rate: float, key_prefix: str = "rate_limit"):
        self.capacity = float(capacity)
        self.refill_rate = float(refill_rate)
        self.key_prefix = key_prefix
        self.redis = redis_client

    def allow_requests(self, user_id: str, requests: int = 1) -> tuple[int, int]:
        if requests <= 0:
            return 0, 0

        key = f"{self.key_prefix}:{user_id}"
        now = time.time()

        # 1. Read current state over the network
        bucket = self.redis.hgetall(key)

        if not bucket:
            last_time = now
            current_tokens = self.capacity
        else:
            last_time = float(bucket["last_time"])
            current_tokens = float(bucket["tokens"])

        # 2. Compute refill and deduction locally in Python
        elapsed_time = max(0.0, now - last_time)
        available_tokens = min(self.capacity, current_tokens + elapsed_time * self.refill_rate)

        accepted_requests = min(requests, int(available_tokens))
        rejected_requests = requests - accepted_requests
        remaining_tokens = available_tokens - accepted_requests

        # 3. Write updated state back over the network (race window between step 1 and step 3!)
        self.redis.hset(
            key,
            mapping={
                "last_time": now,
                "tokens": remaining_tokens,
            },
        )

        ttl_seconds = math.ceil(self.capacity / self.refill_rate)
        self.redis.expire(key, ttl_seconds)

        return accepted_requests, rejected_requests


def run_race_condition_demo():
    # Connect to your live Docker Redis instance
    r = redis.Redis(host="localhost", port=6379, decode_responses=True)

    user_id = "race_test_user"
    key = f"rate_limit:{user_id}"
    r.delete(key)  # Start with a clean slate

    # Capacity = 10 tokens, very slow refill (0.01/sec) so almost 0 tokens refill during the test
    capacity = 10
    limiter = NaiveRedisTokenBucketRateLimiter(r, capacity=capacity, refill_rate=0.01)

    num_threads = 50
    barrier = threading.Barrier(num_threads)  # Holds all 50 threads until all are ready
    results = []
    results_lock = threading.Lock()

    def worker():
        # Create a separate limiter instance per thread (simulating independent server requests)
        server_limiter = NaiveRedisTokenBucketRateLimiter(r, capacity=capacity, refill_rate=0.01)
        barrier.wait()  # Release all 50 threads at the exact same instant!
        accepted, rejected = server_limiter.allow_requests(user_id, requests=1)
        with results_lock:
            results.append(accepted)

    threads = [threading.Thread(target=worker) for _ in range(num_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    total_accepted = sum(results)
    print(f"Bucket capacity:          {capacity}")
    print(f"Total concurrent bursts:  {num_threads}")
    print(f"Total requests accepted:  {total_accepted}  <-- BUG if > {capacity}!")
    print(f"Final Redis bucket state: {r.hgetall(key)}")


if __name__ == "__main__":
    run_race_condition_demo()