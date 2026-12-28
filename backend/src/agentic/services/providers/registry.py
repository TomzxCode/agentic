"""Registry of issue and pull request providers."""

from __future__ import annotations

from typing import Any

from . import refs
from .azure_devops import AzureDevOpsProvider
from .base import ItemRef, Provider, ProviderError, ProviderUnsupported, RemoteRef
from .bitbucket import BitbucketProvider
from .gitea import GiteaProvider
from .github import GitHubProvider
from .gitlab import GitLabProvider
from .jira import JiraProvider
from .linear import LinearProvider

_PROVIDERS: dict[str, Provider] = {
    provider.name: provider
    for provider in (
        GitHubProvider(),
        GitLabProvider(),
        GiteaProvider(),
        BitbucketProvider(),
        AzureDevOpsProvider(),
        JiraProvider(),
        LinearProvider(),
    )
}


def get_provider(name: str) -> Provider:
    provider = _PROVIDERS.get((name or "").strip().lower())
    if provider is None:
        raise ProviderError(f"Unknown provider: {name}")
    return provider


def all_providers() -> tuple[Provider, ...]:
    return tuple(_PROVIDERS.values())


def provider_hosts(provider_name: str) -> tuple[str, ...]:
    return refs.provider_hosts(provider_name)


def require_capability(provider: Provider, capability: str) -> None:
    if capability not in provider.capabilities:
        raise ProviderUnsupported(f"{provider.name} does not support {capability}")


def provider_for_url(url: str | None) -> tuple[Provider, ItemRef] | None:
    ref = refs.parse_item_url(url or "")
    if ref is None:
        return None
    try:
        provider = get_provider(ref.provider)
    except ProviderError:
        return None
    return provider, ref


def parse_remote_url(remote_url: str | None) -> RemoteRef | None:
    return refs.parse_remote(remote_url)


def fetch_item_by_url(url: str | None) -> dict[str, Any] | None:
    resolved = provider_for_url(url)
    if resolved is None:
        return None
    provider, ref = resolved
    return provider.fetch_item(ref)
