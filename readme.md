# Distributed Rate Limiter (Python + Redis)

A step-by-step implementation of a **Token Bucket Rate Limiter** in Python, evolving from a single-node thread-safe in-memory limiter to a distributed, multi-server Redis limiter with atomic Lua scripting.

---

## Project Architecture & Roadmap

```text
[Phase 1: Completed]  InMemoryTokenBucket  ──▶ Local dict + threading.Lock + manual cleanup
                            │
                            ▼
[Step 2A: Completed]  NaiveRedisLimiter    ──▶ Redis HGETALL / HSET / EXPIRE (shared across servers)
                            │
                            ▼
[Step 2B: Next]       AtomicRedisLimiter   ──▶ Redis + Lua script (1 round-trip, zero race conditions)
                            │
                            ▼
[Step 2C: Planned]    Strategy Pattern     ──▶ Abstract RateLimiter base class + 2-server concurrency test
```

---

## Local Setup (macOS + Docker Desktop)

### 1. Python Virtual Environment
Activate your `venv` and install dependencies:
```bash
source venv/bin/activate
pip install redis "fakeredis[lua]"
```

### 2. Start Redis via Docker Desktop
Make sure **Docker Desktop** is open and running, then create and start the Redis container once:
```bash
docker run -d --name my-redis -p 6379:6379 redis:alpine
```

Verify Redis is responding:
```bash
docker exec -it my-redis redis-cli ping
# Expected output: PONG
```

---

## Daily Docker & Redis Commands

| Action | Command |
| :--- | :--- |
| **Stop Redis** (when done coding) | `docker stop my-redis` |
| **Start Redis again** (next session) | `docker start my-redis` |
| **Open interactive Redis CLI** | `docker exec -it my-redis redis-cli` |
| **View all active rate-limit keys** | `docker exec -it my-redis redis-cli KEYS "*"` |
| **Inspect a user's bucket hash** | `docker exec -it my-redis redis-cli HGETALL rate_limit:123` |
| **Check remaining TTL (seconds)** | `docker exec -it my-redis redis-cli TTL rate_limit:123` |

### Watching Live Commands in Docker Desktop
1. Open **Docker Desktop** -> **Containers** -> click **`my-redis`**.
2. Open the **Exec** tab.
3. Run `redis-cli MONITOR` and execute your Python script to watch live `HGETALL`, `HSET`, and `EXPIRE` calls in real time (press `Ctrl + C` to stop monitoring).

---

## Key Design Decisions

* **Redis Hash Storage (`rate_limit:<user_id>`):** Stores `last_time` (wall-clock epoch seconds) and `tokens` (remaining float tokens) in $O(1)$ space per active user.
* **Namespaced Keys (`key_prefix:user_id`):** Prevents key collisions in shared Redis instances and allows multiple independent limiters (e.g., `rl:login:123` vs. `rl:api:123`).
* **Automatic TTL Cleanup (`EXPIRE`):** Sets `ttl_seconds = math.ceil(capacity / refill_rate)` on every update so Redis automatically evicts inactive buckets once they reach full capacity.
* **Why Lua Scripting (Step 2B):** Separating `HGETALL` and `HSET` across two network calls allows concurrent servers to read stale token counts simultaneously. Moving the read-refill-deduct-write cycle into an atomic Redis Lua script eliminates this race condition and cuts network overhead to a single round-trip.