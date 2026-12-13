"""
================================================================================
PHASE 1: SINGLE-NODE THREAD-SAFE TOKEN BUCKET RATE LIMITER
================================================================================

1. ALGORITHM (Lazy Token Bucket):
   - Each user starts with a full bucket (`capacity` tokens).
   - Tokens refill continuously at `refill_rate` tokens/second.
   - Instead of a background timer thread, tokens are calculated lazily on each
     request using elapsed time: `elapsed * refill_rate`, capped at `capacity`.
   - Fractional tokens (e.g., 0.6 left over) are preserved across requests.

2. KEY ENGINEERING CHOICES:
   - `time.monotonic()`: Strictly forward-moving clock (immune to NTP wall-clock
     jumps that could cause negative elapsed time).
   - `threading.Lock()`: Makes the Read -> Calculate -> Write cycle atomic across
     multiple threads inside a single Python process, preventing race conditions.
   - `remove_inactive_users()`: Evicts users whose buckets have refilled to full
     (`elapsed >= capacity / refill_rate`) to prevent unbounded RAM growth.
   - Two-pass deletion: Collects expired keys first, then deletes them—avoiding
     Python's `RuntimeError: dictionary changed size during iteration`.

3. COMPLEXITY:
   - `allow_requests`: O(1) time | O(U) space (where U = active users in memory)
   - `remove_inactive_users`: O(U) time

4. LIMITATION (Why Phase 2 / Redis is needed):
   - `self.buckets` and `self.lock` live in one server's local RAM.
   - Behind a load balancer with N servers, a user gets N * capacity requests.
   - Fix: Move bucket state to Redis and execute the math via an atomic Lua script.
================================================================================
"""


import time
import threading 


class TokenBucketRateLimiter:
    def __init__ (self , capacity : int , refill_rate : float):
        self.capacity = float(capacity)
        self.refill_rate = float(refill_rate)
        self.buckets = {} 
        self.lock = threading.Lock()

    def allow_requests(self , user_id : str , requests : int = 1) -> tuple [int , int] :
        currentTime = time.monotonic()

        with self.lock :
            if user_id not in self.buckets:
                self.buckets[user_id] = [currentTime, float(self.capacity)]

            # 2. Refill tokens based on elapsed time
            last_time, current_tokens = self.buckets[user_id]
            times_passed = currentTime - last_time
            new_tokens = times_passed * self.refill_rate
            available_tokens = min(float(self.capacity), current_tokens + new_tokens)

            # 3. Process as many whole requests as available tokens allow
            allowed = min(requests, int(available_tokens))
            rejected = requests - allowed

            # 4. Update timestaself.buckets and remaining tokens
            self.buckets[user_id] = [currentTime, available_tokens - allowed]

            print(f"[User {user_id}] Requested: {requests} | Allowed: {allowed} | Rejected: {rejected} | Tokens left: {self.buckets[user_id][1]:.2f}")
            return allowed, rejected    
            pass

    def remove_inactive_users(self) :

        now = time.monotonic()
        list_of_users_removed = []
        full_refill_seconds = self.capacity / self.refill_rate

        with self.lock:
            # Pass 1: Find all inactive users without modifying self.buckets yet
            for key, (last_updated, tokens) in self.buckets.items():
                if now - last_updated >= full_refill_seconds:
                    list_of_users_removed.append(key)

            # Pass 2: Safely delete them from self.buckets
            for key in list_of_users_removed:
                del self.buckets[key]

            return len(list_of_users_removed)            
            pass

            
if __name__ == "__main__":
    login_limiter = TokenBucketRateLimiter(10, 2)
    login_limiter.allow_requests("122", 1)   # User 122 goes idle now

    time.sleep(3.0)                          # 3s passes (122 idle for 3s)
    login_limiter.allow_requests("123", 5)   # User 123 is active now (idle 0s)

    time.sleep(2.2)                          # Another 2.2s passes:
                                             # - User 122 idle = 5.2s (>= 5.0s -> EVICTED)
                                             # - User 123 idle = 2.2s (< 5.0s -> KEPT)

    removed_users = login_limiter.remove_inactive_users()
    print(f"Removed: {removed_users}")              # Prints: 1
    print(f"Remaining keys: {list(login_limiter.buckets.keys())}")  # Prints: ['123']