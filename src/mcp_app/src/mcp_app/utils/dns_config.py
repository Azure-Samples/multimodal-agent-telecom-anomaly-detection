# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""DNS and SSL configuration utilities for corporate network compatibility.

This module provides DNS workarounds for local development environments where
corporate networks may block access to Azure ML endpoints and other external services.

Environment Variables:
    AZURE_ML_ENDPOINT_HOSTS: Comma-separated list of Azure ML endpoint hostnames
        that require custom DNS resolution via Google DNS.
        Example: "endpoint1.westus2.inference.ml.azure.com,endpoint2.westus2.inference.ml.azure.com"
        If not set, DNS workarounds will not target any specific endpoints.
"""

import logging
import os
import socket

import certifi
import dns.resolver
import urllib3

logger = logging.getLogger(__name__)

# Track if DNS workarounds have been applied
_workarounds_applied = False


def apply_corporate_network_workarounds() -> None:
    """Apply DNS and SSL workarounds for corporate network environments.

    This function should be called once at module initialization for services
    that need to access Azure ML endpoints or other external services that may
    be blocked by corporate DNS/firewalls.

    The workarounds are only applied in local development environments (detected
    by absence of WEBSITE_INSTANCE_ID environment variable). In Azure production,
    this function is a no-op.

    What it does:
        - Configures SSL certificates for corporate proxies
        - Configures Google DNS (8.8.8.8, 8.8.4.4) for DNS resolution
        - Monkey-patches socket.getaddrinfo to use Google DNS for endpoints
          specified in AZURE_ML_ENDPOINT_HOSTS environment variable

    Environment Variables:
        AZURE_ML_ENDPOINT_HOSTS: Comma-separated list of Azure ML endpoint hostnames.
            Example: "endpoint1.westus2.inference.ml.azure.com,endpoint2.inference.ml.azure.com"

    Note:
        This is safe to call multiple times - workarounds are only applied once.
    """
    global _workarounds_applied

    # Skip if already applied
    if _workarounds_applied:
        return

    # Detect if running in local development or Azure production
    # Azure Functions sets WEBSITE_INSTANCE_ID when running in Azure
    is_local_dev = os.getenv("WEBSITE_INSTANCE_ID") is None

    if not is_local_dev:
        logger.info("Azure production environment detected - skipping DNS/SSL workarounds")
        _workarounds_applied = True
        return

    logger.info("Local development environment detected - applying corporate network workarounds")

    # For Azure services (blob storage, ML endpoints), use default SSL certificates
    # Azure services work fine with standard certificates after 'az login'
    # No custom SSL certificate configuration needed
    logger.debug(f"Using default SSL certificates from certifi: {certifi.where()}")

    # Disable SSL warnings for corporate networks
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    # Configure DNS to use Google DNS servers (for corporate network compatibility)
    dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
    dns.resolver.default_resolver.nameservers = ['8.8.8.8', '8.8.4.4']
    dns.resolver.default_resolver.timeout = 10
    dns.resolver.default_resolver.lifetime = 10
    logger.info("Configured Google DNS (8.8.8.8, 8.8.4.4) for corporate network")

    # Define Azure ML endpoints that need custom DNS resolution
    # Read from environment variable - comma-separated list of hostnames
    # Example: AZURE_ML_ENDPOINT_HOSTS="endpoint1.westus2.inference.ml.azure.com,endpoint2.westus2.inference.ml.azure.com"
    endpoint_hosts_env = os.getenv('AZURE_ML_ENDPOINT_HOSTS', '')
    azure_ml_endpoints = [
        host.strip() for host in endpoint_hosts_env.split(',') if host.strip()
    ]

    if not azure_ml_endpoints:
        logger.debug("No Azure ML endpoint hosts configured via AZURE_ML_ENDPOINT_HOSTS - DNS workaround will not target any specific endpoints")

    # Monkey-patch socket.getaddrinfo to use custom DNS resolver for specific endpoints only
    original_getaddrinfo = socket.getaddrinfo

    def custom_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        """Custom DNS resolution using Google DNS for Azure ML endpoints only.

        This ensures we ONLY affect Azure ML endpoint calls, not other services
        like storage accounts, databases, or Azure management APIs.
        """
        # Only apply custom DNS to Azure ML endpoints
        if host not in azure_ml_endpoints:
            # Use standard DNS for everything else (storage, DB, Azure APIs, etc.)
            return original_getaddrinfo(host, port, family, type, proto, flags)

        # For Azure ML endpoints, use Google DNS
        try:
            answers = dns.resolver.resolve(host, 'A')
            ip = str(answers[0])
            logger.debug(f"Resolved {host} -> {ip} via Google DNS")
            # Return result in getaddrinfo format
            return [(socket.AF_INET, socket.SOCK_STREAM, proto, '', (ip, port))]
        except Exception as e:
            logger.warning(f"Google DNS resolution failed for {host}: {e}, falling back to standard DNS")
            # Fall back to original resolver
            return original_getaddrinfo(host, port, family, type, proto, flags)

    socket.getaddrinfo = custom_getaddrinfo
    logger.info(f"Applied custom DNS resolver for {len(azure_ml_endpoints)} Azure ML endpoints")

    _workarounds_applied = True
