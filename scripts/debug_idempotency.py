import os
import sys
import hashlib
import asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

def generate_key(user_id: str, callback_data: str) -> str:
    return hashlib.sha256(f"{user_id}:{callback_data}".encode()).hexdigest()

async def main():
    print("--- Idempotency Key Generation ---")
    k1 = generate_key("u1", "agent:rem:done:123")
    k2 = generate_key("u1", "agent:rem:done:123")
    print(f"Key 1: {k1}")
    print(f"Key 2: {k2}")
    print(f"Keys Match: {k1 == k2}")
    print()
    
    print("--- Mocking Action Flow ---")
    class MockRecord:
        def __init__(self, key):
            self.idempotency_key = key
            self.status = "pending"
    
    db = {}
    
    def handle_callback(user_id, callback_data):
        key = generate_key(user_id, callback_data)
        if key in db:
            record = db[key]
            if record.status in ["succeeded", "pending"]:
                print(f"[Duplicate Detected] Key {key} is {record.status}. Skipping.")
                return record
            else:
                print(f"[Retry] Key {key} was failed. Retrying.")
                record.status = "succeeded"
                return record
        else:
            print(f"[New Action] Creating record for key {key}.")
            record = MockRecord(key)
            db[key] = record
            record.status = "succeeded"
            print(f"Action Succeeded: {callback_data}")
            return record

    print("Call 1:")
    handle_callback("u1", "agent:rem:done:123")
    print("\nCall 2 (Duplicate):")
    handle_callback("u1", "agent:rem:done:123")
    print("\nCall 3 (Different Target):")
    handle_callback("u1", "agent:rem:done:456")

if __name__ == '__main__':
    asyncio.run(main())
