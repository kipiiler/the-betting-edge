import redis
import json
from redis.exceptions import RedisError
from app.config.setting import settings


class RedisService:
    def __init__(self, host=None, port=6379, db=0):
        # Use settings if no host specified
        if host is None:
            host = settings.REDIS_URL
            
        try:
            self.client = redis.Redis(host=host, port=port, db=db, decode_responses=True)
            # Test connection
            self.client.ping()
        except RedisError as e:
            raise ConnectionError(f"Redis connection failed: {e}")

    def put(self, key, value, expire=None):
        """
        Store a key-value pair in Redis with optional expiration time.
        Automatically serializes dicts/lists to JSON.
        """
        try:
            if isinstance(value, (dict, list)):
                value = json.dumps(value)

            if expire:
                self.client.setex(key, expire, value)
            else:
                self.client.set(key, value)
        except RedisError as e:
            print(f"Redis put error for key '{key}': {e}")

    def get(self, key):
        """
        Retrieve the value associated with a key from Redis.
        Automatically deserializes JSON if possible.
        """
        try:
            value = self.client.get(key)
            if value is None:
                return None

            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        except RedisError as e:
            print(f"Redis get error for key '{key}': {e}")
            return None

    def remove(self, key):
        """
        Remove a key-value pair from Redis.
        Returns True if a key was deleted, False otherwise.
        """
        try:
            return self.client.delete(key) > 0
        except RedisError as e:
            print(f"Redis remove error for key '{key}': {e}")
            return False
