from dataclasses import replace
from unittest.mock import Mock

import pytest
from helpers.agent_config import fake_llm_provider_definition

from skiller.application.agent.llmodel.llm_client_resolve_factory import LLMClientResolveFactory
from skiller.domain.agent.llm.client_resolver import LLMClientResolver

pytestmark = pytest.mark.unit


def test_factory_replaces_only_the_client_whose_configuration_changed() -> None:
    provider = fake_llm_provider_definition()
    other = replace(provider, name="other")
    changed = replace(provider, timeout_seconds=provider.timeout_seconds + 1)
    resolver = Mock(spec=LLMClientResolver)
    resolver.resolve.side_effect = [Mock(), Mock(), Mock()]
    factory = LLMClientResolveFactory(client_resolver=resolver)

    first = factory.resolve(provider)
    second = factory.resolve(other)
    assert factory.resolve(replace(provider)) is first
    assert factory.resolve(changed) is not first
    assert factory.resolve(other) is second
