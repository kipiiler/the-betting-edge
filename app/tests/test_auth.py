from fastapi.testclient import TestClient
from app.main import app  # Your FastAPI app

client = TestClient(app)

def test_register_api():
    response = client.post("/auth/register", json={"username": "user", "password": "securepass"})
    assert response.status_code == 200  # Adjust based on your API response

def test_register_duplicate_api():
    client.post("/auth/register", json={"username": "duplicate_user", "password": "securepass"})
    response = client.post("/auth/register", json={"username": "duplicate_user", "password": "securepass"})
    assert response.status_code == 400  # Expect failure for duplicate users

