import time

mp = {}
refill_rate = 3
capacity = 10

def allow_request(user_id, requests):
    now = time.monotonic()

    # 1. If user is new, initialize them with a full bucket [timestamp, tokens]
    if user_id not in mp:
        mp[user_id] = [now, float(capacity)]

    # 2. Refill tokens based on elapsed time
    last_time, current_tokens = mp[user_id]
    times_passed = now - last_time
    new_tokens = times_passed * refill_rate
    
    # Add new tokens to existing tokens, capped at capacity
    available_tokens = min(float(capacity), current_tokens + new_tokens)

    # 3. Process as many requests as available tokens allow (whole requests)
    allowed = min(requests, int(available_tokens))
    rejected = requests - allowed

    # 4. Update the user's timestamp and remaining tokens
    mp[user_id] = [now, available_tokens - allowed]

    if rejected == 0:
        print(f"All {allowed} requests processed. Tokens left: {mp[user_id][1]:.2f}")
    else:
        print(f"Processed requests: {allowed}")
        print(f"Rejected requests: {rejected}")
        print(f"Tokens left: {mp[user_id][1]:.2f}")

if __name__ == "__main__":
    allow_request("123", 11)   # Processes 10, rejects 1, leaves 0.00 tokens
    time.sleep(1.0)            # Refills 3 tokens
    allow_request("123", 5)    # Processes 3, rejects 2, leaves 0.00 tokens