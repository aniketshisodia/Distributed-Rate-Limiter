# token bucket algorithm using simple python functions
# with basic testing as well


import time

mp = {}
refill_rate = 3
capacity = 10

def allow_request(user_id, requests):
    now = time.monotonic()

    # 1. Initialize new user with a full bucket [timestamp, tokens]
    if user_id not in mp:
        mp[user_id] = [now, float(capacity)]

    # 2. Refill tokens based on elapsed time
    last_time, current_tokens = mp[user_id]
    times_passed = now - last_time
    new_tokens = times_passed * refill_rate
    available_tokens = min(float(capacity), current_tokens + new_tokens)

    # 3. Process as many whole requests as available tokens allow
    allowed = min(requests, int(available_tokens))
    rejected = requests - allowed

    # 4. Update timestamp and remaining tokens
    mp[user_id] = [now, available_tokens - allowed]

    print(f"[User {user_id}] Requested: {requests} | Allowed: {allowed} | Rejected: {rejected} | Tokens left: {mp[user_id][1]:.2f}")
    return allowed, rejected


def run_tests():
    # Reset state before starting tests
    mp.clear()

    print("--- TEST 1: Burst Traffic (Exceeding Capacity) ---")
    # User A starts with 10 tokens and fires 14 requests at once
    allowed, rejected = allow_request("user_A", 14)
    assert allowed == 10 and rejected == 4, "Should allow max capacity (10) and reject 4"

    print("\n--- TEST 2: User Isolation (Multiple Users) ---")
    # User A is empty, so User A should be blocked; User B is new and should get all 6
    allowed_a, rejected_a = allow_request("user_A", 2)
    allowed_b, rejected_b = allow_request("user_B", 6)
    assert allowed_a == 0 and rejected_a == 2, "User A should have 0 tokens left"
    assert allowed_b == 6 and rejected_b == 0, "User B should have an independent full bucket"

    print("\n--- TEST 3: Partial Refill (Fractional Tokens) ---")
    # Sleep 0.5s -> at refill_rate=3/sec, User A earns ~1.5 tokens
    time.sleep(0.5)
    # Requesting 2: only 1 whole token is ready; ~0.5 fractional token stays saved
    allowed, rejected = allow_request("user_A", 2)
    assert allowed == 1 and rejected == 1, "Should allow 1 request and save ~0.5 fractional token"

    # Sleep another 0.2s -> ~0.5 saved + ~0.6 earned = ~1.1 tokens ready!
    time.sleep(0.2)
    allowed, rejected = allow_request("user_A", 1)
    assert allowed == 1 and rejected == 0, "Saved fractional token + 0.2s refill should allow 1 request"

    print("\n--- TEST 4: Capacity Cap (Idle User) ---")
    # Even if User A waits 5 seconds (which would earn 15 tokens), cap stays at 10
    time.sleep(5.0)
    allowed, rejected = allow_request("user_A", 12)
    assert allowed == 10 and rejected == 2, "Idle bucket must never exceed capacity of 10"

    print("\nAll tests passed!")


if __name__ == "__main__":
    run_tests()