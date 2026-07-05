"""
tests/conftest.py — BookClub

Shared pytest fixtures. Each test runs against a fresh in-memory SQLite
database so tests are isolated and never touch the real bookclub.db.
"""

import os
import sys

import pytest

# Make the project root importable when pytest is run from anywhere.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from extensions import db as _db
from models import User, Book, ReadingEvent


@pytest.fixture
def app():
    """A Flask app bound to a throwaway in-memory database."""
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        }
    )
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def db(app):
    """The SQLAlchemy handle, inside an active app context."""
    return _db


@pytest.fixture
def make_user(db):
    """Factory that creates and persists a User."""
    counter = {"n": 0}

    def _make(username=None):
        counter["n"] += 1
        name = username or f"user{counter['n']}"
        user = User(username=name, email=f"{name}@bookclub.test")
        db.session.add(user)
        db.session.commit()
        return user

    return _make


@pytest.fixture
def make_book(db, make_user):
    """Factory that creates and persists a Book."""
    def _make(title="A Book", pages=100, genre="sci-fi", added_by=None):
        if added_by is None:
            added_by = make_user().id
        book = Book(
            title=title, author="An Author", pages=pages, genre=genre, added_by=added_by
        )
        db.session.add(book)
        db.session.commit()
        return book

    return _make


@pytest.fixture
def finish_book(db, make_book):
    """
    Factory that records a finished ReadingEvent for a user.

    started_at / finished_at are passed explicitly so tests control the dates.
    """
    def _finish(user, started_at, finished_at, genre="sci-fi", pages=100, title="A Book"):
        book = make_book(title=title, pages=pages, genre=genre, added_by=user.id)
        event = ReadingEvent(
            user_id=user.id,
            book_id=book.id,
            started_at=started_at,
            finished_at=finished_at,
        )
        db.session.add(event)
        db.session.commit()
        return event

    return _finish
