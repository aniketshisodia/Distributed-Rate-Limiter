import fakeredis

r = fakeredis.FakeRedis(decode_responses=True)

r.set("user:123:tokens", "10")
print("Tokens:", r.get("user:123:tokens"))

r.hset("bucket:123", mapping={"last_time": "100.5", "tokens": "8.0"})
print("Bucket:", r.hgetall("bucket:123"))