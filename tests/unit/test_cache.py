"""Tests for cache service. Runs without Redis (tests graceful degradation)."""

import pytest

from app.core.cache import CacheService, _make_key


def test_make_key_simple():
    key = _make_key("search", "ICD10CM", "heart attack")
    assert key == "search:ICD10CM:heart attack"


def test_make_key_long_hashes():
    """Keys longer than 200 chars get hashed."""
    parts = ["x" * 50 for _ in range(10)]
    key = _make_key("search", *parts)
    assert key.startswith("search:")
    assert len(key) < 200


def test_cache_key_methods():
    svc = CacheService()

    search_key = svc.search_key("ICD10CM", "heart", billable_only=True)
    assert "ICD10CM" in search_key
    assert "heart" in search_key

    code_key = svc.code_key("ICD10CM", "I21.09")
    assert "ICD10CM" in code_key
    assert "I21.09" in code_key

    code_key_v = svc.code_key("ICD10CM", "I21.09", "FY2025")
    assert "FY2025" in code_key_v

    tree_key = svc.tree_key("ICD10CM", "I21")
    assert "tree" in tree_key


@pytest.mark.asyncio
async def test_cache_get_returns_none_without_redis():
    """Without Redis, get always returns None."""
    svc = CacheService()
    result = await svc.get("test:key")
    assert result is None


@pytest.mark.asyncio
async def test_cache_set_no_error_without_redis():
    """Without Redis, set doesn't raise."""
    svc = CacheService()
    await svc.set("test:key", {"data": "value"})


@pytest.mark.asyncio
async def test_cache_delete_no_error_without_redis():
    """Without Redis, delete doesn't raise."""
    svc = CacheService()
    await svc.delete("test:key")
