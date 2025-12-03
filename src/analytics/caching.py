"""Caching utilities for analytics layer.

Provides LRU caching decorators for analytics functions, including
a special decorator for functions that take dict[int, RepoData] as
their first argument.
"""

from collections.abc import Callable
from functools import lru_cache, wraps
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])

# Registry of cached functions for global cache clearing
_cache_registry: list[Callable[..., Any]] = []


def make_cohort_key(cohort_data: dict) -> tuple:
    """Create hashable key from cohort_data dict.

    Args:
        cohort_data: Dict mapping repo_id to RepoData

    Returns:
        Tuple of sorted (repo_id, repo_data) pairs
    """
    return tuple(sorted(cohort_data.items()))


def cohort_cached(maxsize: int = 16) -> Callable[[F], F]:
    """Decorator for functions taking cohort_data dict as first arg.

    Converts the unhashable dict to a hashable tuple for caching.
    The RepoData objects are hashable (frozen dataclass with __hash__).

    Args:
        maxsize: Maximum number of cached results

    Returns:
        Decorated function with LRU caching
    """

    def decorator(func: F) -> F:
        @lru_cache(maxsize=maxsize)
        def cached_impl(cohort_key: tuple, *args: Any, **kwargs: Any) -> Any:
            cohort_data = dict(cohort_key)
            return func(cohort_data, *args, **kwargs)

        @wraps(func)
        def wrapper(cohort_data: dict, *args: Any, **kwargs: Any) -> Any:
            cohort_key = make_cohort_key(cohort_data)
            return cached_impl(cohort_key, *args, **kwargs)

        # Expose cache management methods
        wrapper.cache_info = cached_impl.cache_info  # type: ignore[attr-defined]
        wrapper.cache_clear = cached_impl.cache_clear  # type: ignore[attr-defined]

        # Register for global clearing
        _cache_registry.append(wrapper)

        return wrapper  # type: ignore[return-value]

    return decorator


def register_cache(func: Callable[..., Any]) -> None:
    """Register a cached function for global cache clearing.

    Args:
        func: Function decorated with @lru_cache
    """
    _cache_registry.append(func)


def clear_all_analytics_caches() -> None:
    """Clear all registered analytics caches."""
    for func in _cache_registry:
        if hasattr(func, "cache_clear"):
            func.cache_clear()


def get_cache_stats() -> dict[str, Any]:
    """Get cache statistics for all registered caches.

    Returns:
        Dict mapping function names to cache_info results
    """
    stats = {}
    for func in _cache_registry:
        if hasattr(func, "cache_info"):
            name = getattr(func, "__name__", str(func))
            stats[name] = func.cache_info()
    return stats
