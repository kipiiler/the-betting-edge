from fastapi.testclient import TestClient
from app.main import app  # Your FastAPI app
from app.service.db.utils import create_admin_user, delete_username

client = TestClient(app)

def register_user(username: str, password: str, email: str):
    response = client.post("/auth/register", json={"username": username, "password": password, "email": email})
    assert response.status_code == 200
    return response.json()

def login_user(username: str, password: str):
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]

def test_add_remove_leaderboard_entry():
    username1 = "user1"
    username2 = "user2"
    password1 = "1231"
    password2 = "1232"
    email1 = "mail1@uw.edu"
    email2 = "mail2@uw.edu"
    delete_username(username1)
    delete_username(username2)

    create_admin_user(username1, password1, email1)
    create_admin_user(username2, password2, email2)

    token1 = login_user(username1, password1)
    token2 = login_user(username2, password2)

    score = 100
    response = client.post("/leaderboard/add", json={"score": score}, headers={"Authorization": f"Bearer {token1}"})
    assert response.status_code == 200
    entry = response.json()["entry"]
    entry_id = entry["id"]
    assert entry["username"] == username1
    assert entry["score"] == score

    response = client.delete(f"/leaderboard/remove/{entry_id}", headers={"Authorization": f"Bearer {token2}"})
    assert response.status_code == 403
    assert response.json() == {"detail": "You can only remove your own entries"}

    response = client.delete(f"/leaderboard/remove/{entry_id}", headers={"Authorization": f"Bearer {token1}"})
    assert response.status_code == 200
    assert response.json() == {"message": f"Leaderboard entry {entry_id} removed"}

    response = client.delete(f"/leaderboard/remove/{entry_id}", headers={"Authorization": f"Bearer {token1}"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Leaderboard entry not found"}

def test_get_top_n():
    username1 = "user1"
    username2 = "user2"
    password1 = "1231"
    password2 = "1232"
    email1 = "mail1@uw.edu"
    email2 = "mail2@uw.edu"
    delete_username(username1)
    delete_username(username2)

    create_admin_user(username1, password1, email1)
    create_admin_user(username2, password2, email2)

    token1 = login_user(username1, password1)
    token2 = login_user(username2, password2)
    client.post("/leaderboard/add", json={"score": 100}, headers={"Authorization": f"Bearer {token1}"})
    client.post("/leaderboard/add", json={"score": 150}, headers={"Authorization": f"Bearer {token1}"})
    client.post("/leaderboard/add", json={"score": 120}, headers={"Authorization": f"Bearer {token2}"})

    response = client.get("/leaderboard/top/2")
    assert response.status_code == 200
    top_entries = response.json()
    assert len(top_entries) == 2
    assert top_entries[0]["username"] == username1
    assert top_entries[0]["score"] == 150
    assert top_entries[1]["username"] == username2
    assert top_entries[1]["score"] == 120