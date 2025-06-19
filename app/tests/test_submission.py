from fastapi.testclient import TestClient
from app.main import app
from app.service.db.utils import create_admin_user, delete_username
from unittest.mock import patch

client = TestClient(app)

def register_user(username: str, password: str, email: str):
    response = client.post("/auth/register", json={"username": username, "password": password, "email": email})
    assert response.status_code in (200, 201)
    return response.json()

def login_user(username: str, password: str):
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]

def test_upload_submission():
    username = "user1"
    password = "pass1"
    email = "user1@example.com"
    delete_username(username)
    register_user(username, password, email)
    token = login_user(username, password)

    with patch("app.utils.file.check_input_stat", return_value=(True, None)), \
         patch("app.service.db.supabase.SupabaseBucketService.upload_file_from_bytes", return_value=None):
        files = {
            "python_file": ("player.py", b"print('hello')", "text/plain"),
            "packages_file": ("requirements.txt", b"", "text/plain"),
        }
        response = client.post("/submission/upload", files=files, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        data = response.json()
        assert "submission_id" in data
        assert data["message"] == "Uploaded files successfully"

def test_list_submissions():
    username = "user1"
    password = "pass1"
    email = "user1@example.com"
    delete_username(username)
    register_user(username, password, email)
    token = login_user(username, password)

    with patch("app.utils.file.check_input_stat", return_value=(True, None)), \
         patch("app.service.db.supabase.SupabaseBucketService.upload_file_from_bytes", return_value=None):
        files = {
            "python_file": ("player.py", b"print('hello')", "text/plain"),
            "packages_file": ("requirements.txt", b"", "text/plain"),
        }
        client.post("/submission/upload", files=files, headers={"Authorization": f"Bearer {token}"})

    response = client.get("/submission/list", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    data = response.json()
    assert "files" in data
    assert len(data["files"]) == 1
    assert "id" in data["files"][0]

def test_delete_own_submission():
    username = "user1"
    password = "pass1"
    email = "user1@example.com"
    delete_username(username)
    register_user(username, password, email)
    token = login_user(username, password)

    with patch("app.utils.file.check_input_stat", return_value=(True, None)), \
         patch("app.service.db.supabase.SupabaseBucketService.upload_file_from_bytes", return_value=None):
        files = {
            "python_file": ("player.py", b"print('hello')", "text/plain"),
            "packages_file": ("requirements.txt", b"", "text/plain"),
        }
        response = client.post("/submission/upload/", files=files, headers={"Authorization": f"Bearer {token}"})
        submission_id = response.json()["submission_id"]

    with patch("app.service.db.supabase.SupabaseBucketService.delete_file", return_value=None):
        response = client.delete(f"/submission/{submission_id}", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json()["message"] == "File deleted successfully"

def test_cannot_delete_other_submission():
    username1 = "user1"
    username2 = "user2"
    password1 = "pass1"
    password2 = "pass2"
    email1 = "user1@example.com"
    email2 = "user2@example.com"
    delete_username(username1)
    delete_username(username2)
    register_user(username1, password1, email1)
    register_user(username2, password2, email2)
    token1 = login_user(username1, password1)
    token2 = login_user(username2, password2)

    with patch("app.utils.file.check_input_stat", return_value=(True, None)), \
         patch("app.service.db.supabase.SupabaseBucketService.upload_file_from_bytes", return_value=None):
        files = {
            "python_file": ("player.py", b"print('hello')", "text/plain"),
            "packages_file": ("requirements.txt", b"", "text/plain"),
        }
        response = client.post("/submission/upload", files=files, headers={"Authorization": f"Bearer {token1}"})
        submission_id = response.json()["submission_id"]

    with patch("app.service.db.supabase.SupabaseBucketService.delete_file", return_value=None):
        response = client.delete(f"/submission/{submission_id}", headers={"Authorization": f"Bearer {token2}"})
        assert response.status_code == 200
        assert response.json()["message"] == "You are not allowed to delete this file"

def test_admin_delete_any_submission():
    username1 = "user1"
    username2 = "admin2"
    password1 = "pass1"
    password2 = "pass2"
    email1 = "user1@example.com"
    email2 = "admin2@example.com"
    delete_username(username1)
    delete_username(username2)
    register_user(username1, password1, email1)
    create_admin_user(username2, password2, email2)
    token1 = login_user(username1, password1)
    token2 = login_user(username2, password2)

    with patch("app.utils.file.check_input_stat", return_value=(True, None)), \
         patch("app.service.db.supabase.SupabaseBucketService.upload_file_from_bytes", return_value=None):
        files = {
            "python_file": ("player.py", b"print('hello')", "text/plain"),
            "packages_file": ("requirements.txt", b"", "text/plain"),
        }
        response = client.post("/submission/upload", files=files, headers={"Authorization": f"Bearer {token1}"})
        submission_id = response.json()["submission_id"]

    with patch("app.service.db.supabase.SupabaseBucketService.delete_file", return_value=None):
        response = client.delete(f"/submission/admin/delete/{submission_id}", headers={"Authorization": f"Bearer {token2}"})
        assert response.status_code == 200
        assert response.json()["message"] == "File deleted successfully"

def test_admin_get_all_submissions():
    username1 = "user1"
    username2 = "admin2"
    password1 = "pass1"
    password2 = "pass2"
    email1 = "user1@example.com"
    email2 = "admin2@example.com"
    delete_username(username1)
    delete_username(username2)
    register_user(username1, password1, email1)
    create_admin_user(username2, password2, email2)
    token1 = login_user(username1, password1)
    token2 = login_user(username2, password2)

    with patch("app.utils.file.check_input_stat", return_value=(True, None)), \
         patch("app.service.db.supabase.SupabaseBucketService.upload_file_from_bytes", return_value=None):
        files = {
            "python_file": ("player.py", b"print('hello')", "text/plain"),
            "packages_file": ("requirements.txt", b"", "text/plain"),
        }
        client.post("/submission/upload", files=files, headers={"Authorization": f"Bearer {token1}"})

    response = client.get("/submission/all", headers={"Authorization": f"Bearer {token2}"})
    assert response.status_code == 200
    data = response.json()
    assert "submissions" in data
    assert len(data["submissions"]) == 1
    assert data["submissions"][0]["username"] == username1

def test_user_cannot_get_all_submissions():
    username = "user1"
    password = "pass1"
    email = "user1@example.com"
    delete_username(username)
    register_user(username, password, email)
    token = login_user(username, password)

    response = client.get("/submission/all", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
    assert response.json()["detail"] == "Admin access required"

def test_upload_wrong_filename():
    username = "user1"
    password = "pass1"
    email = "user1@example.com"
    delete_username(username)
    register_user(username, password, email)
    token = login_user(username, password)

    files = {
        "python_file": ("wrong.py", b"print('hello')", "text/plain"),
        "packages_file": ("requirements.txt", b"", "text/plain"),
    }
    response = client.post("/submission/upload/", files=files, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 400
    assert "error" in response.json()
    assert response.json()["error"] == "Python file must be named player.py"