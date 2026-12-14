import os
from collections.abc import Iterator
from typing import TypedDict

os.environ.setdefault("DB_ADDR", "localhost")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_PASSWORD", "test")
os.environ.setdefault("DB_NAME", "test")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import user_backend.db.session as session_module
from user_backend.__main__ import app
from user_backend.models.base import Base
from user_backend.models.user import User

USERS_URL = "/api/v1/users"


class UserInfo(TypedDict):
    id: int
    name: str
    age: int
    male: bool


# Существующие в БД пользователи
users: list[UserInfo] = [
    {
        "id": 1,
        "name": "Ivan Ivanov",
        "age": 25,
        "male": True,
    },
    {
        "id": 2,
        "name": "Petr Petrov",
        "age": 30,
        "male": True,
    },
]


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_session_maker = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )
    Base.metadata.create_all(test_engine)

    with test_session_maker() as db:
        db.add_all(
            [
                User(
                    id=user["id"],
                    name=user["name"],
                    age=user["age"],
                    male=user["male"],
                )
                for user in users
            ]
        )
        db.commit()

    monkeypatch.setattr(session_module, "engine", test_engine)
    monkeypatch.setattr(session_module, "_session", test_session_maker)

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        Base.metadata.drop_all(test_engine)
        test_engine.dispose()


def test_get_existed_user(client: TestClient) -> None:
    """Получение существующего пользователя"""
    response = client.get(f"{USERS_URL}/{users[0]['id']}")
    assert response.status_code == 200
    assert response.json() == users[0]


def test_get_unexisted_user(client: TestClient) -> None:
    """Получение несуществующего пользователя"""
    response = client.get(f"{USERS_URL}/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}


def test_get_all_users(client: TestClient) -> None:
    """Получение списка всех пользователей"""
    response = client.get(f"{USERS_URL}/")
    assert response.status_code == 200
    assert response.json() == users


def test_create_user(client: TestClient) -> None:
    """Создание нового пользователя"""
    data = {"name": "Anna Smirnova", "age": 22, "male": False}
    response = client.post(f"{USERS_URL}/", json=data)
    assert response.status_code == 201
    user_id = response.json()
    assert type(user_id) is int
    assert user_id not in {user["id"] for user in users}

    created = client.get(f"{USERS_URL}/{user_id}")
    assert created.status_code == 200
    assert created.json() == {"id": user_id, **data}


def test_create_user_default_male(client: TestClient) -> None:
    """Создание пользователя со значением поля male по умолчанию"""
    data = {"name": "Sergey Sokolov", "age": 28}
    response = client.post(f"{USERS_URL}/", json=data)
    assert response.status_code == 201
    user_id = response.json()
    assert type(user_id) is int

    created = client.get(f"{USERS_URL}/{user_id}")
    assert created.status_code == 200
    assert created.json() == {"id": user_id, **data, "male": True}


def test_update_user(client: TestClient) -> None:
    """Обновление данных существующего пользователя"""
    existing = users[0]
    data = {"name": "Ivan Sidorov", "age": 26}
    response = client.put(f"{USERS_URL}/{existing['id']}", json=data)
    assert response.status_code == 204
    assert response.content == b""

    updated = client.get(f"{USERS_URL}/{existing['id']}")
    assert updated.status_code == 200
    assert updated.json() == {
        "id": existing["id"],
        "name": data["name"],
        "age": data["age"],
        "male": existing["male"],
    }


def test_update_unexisted_user(client: TestClient) -> None:
    """Обновление несуществующего пользователя"""
    response = client.put(f"{USERS_URL}/999", json={"name": "Ghost"})
    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}


def test_delete_user(client: TestClient) -> None:
    """Удаление существующего пользователя"""
    user_id = users[1]["id"]
    response = client.delete(USERS_URL, params={"user_id": user_id})
    assert response.status_code == 204
    assert response.content == b""

    deleted = client.get(f"{USERS_URL}/{user_id}")
    assert deleted.status_code == 404
    assert deleted.json() == {"detail": "User not found"}


def test_delete_unexisted_user(client: TestClient) -> None:
    """Удаление несуществующего пользователя"""
    response = client.delete(USERS_URL, params={"user_id": 999})
    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}
