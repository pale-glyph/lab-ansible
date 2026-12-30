#!/usr/bin/python
"""Read-only, fail-closed preview of independently fingerprinted K3s metadata."""

import base64
import binascii
import hashlib
import hmac
import ipaddress
import json
import re
import subprocess


ISSUER = "https://oidc.paleglyph.com"
JWKS_URI = ISSUER + "/openid/v1/jwks"
MAX_SIZE = 1024 * 1024
PRIVATE_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
KUBECTL = ["/usr/local/bin/k3s", "kubectl", "--kubeconfig", "/etc/rancher/k3s/k3s.yaml"]
ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin", "HOME": "/root"}


def fail(message):
    raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail("duplicate JSON field")
        result[key] = value
    return result


def parse_document(data):
    if not data or len(data) > MAX_SIZE:
        fail("document is empty or too large")
    try:
        return json.loads(data, object_pairs_hook=unique_object, parse_constant=lambda _: fail("invalid JSON value"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        fail("invalid JSON")


def public_integer(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        fail("invalid RSA public parameter")
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, binascii.Error):
        fail("invalid RSA public parameter")
    if not raw or raw[0] == 0 or base64.urlsafe_b64encode(raw).rstrip(b"=").decode() != value:
        fail("non-canonical RSA public parameter")
    return int.from_bytes(raw, "big")


def validate(discovery_bytes, jwks_bytes, expected_discovery, expected_jwks):
    discovery = parse_document(discovery_bytes)
    keys_doc = parse_document(jwks_bytes)
    fields = {
        "issuer", "jwks_uri", "response_types_supported", "subject_types_supported",
        "id_token_signing_alg_values_supported",
    }
    if not isinstance(discovery, dict) or set(discovery) != fields:
        fail("unexpected discovery fields")
    if discovery["issuer"] != ISSUER or discovery["jwks_uri"] != JWKS_URI:
        fail("unexpected issuer or JWKS URI")
    if (discovery["response_types_supported"] != ["id_token"]
            or discovery["subject_types_supported"] != ["public"]
            or discovery["id_token_signing_alg_values_supported"] != ["RS256"]):
        fail("unexpected discovery capabilities")
    if not isinstance(keys_doc, dict) or set(keys_doc) != {"keys"}:
        fail("unexpected JWKS fields")
    keys = keys_doc["keys"]
    if not isinstance(keys, list) or not keys:
        fail("empty or invalid keyset")
    kids = set()
    for key in keys:
        if not isinstance(key, dict) or set(key) != {"kty", "use", "kid", "alg", "n", "e"}:
            fail("unexpected key fields")
        kid = key["kid"]
        if (key["kty"] != "RSA" or key["use"] != "sig" or key["alg"] != "RS256"
                or not isinstance(kid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", kid)
                or kid in kids):
            fail("unexpected or duplicate key identity")
        kids.add(kid)
        modulus, exponent = public_integer(key["n"]), public_integer(key["e"])
        if modulus.bit_length() < 2048 or modulus % 2 == 0 or exponent < 3 or exponent % 2 == 0:
            fail("invalid RSA public key")
    digests = tuple(hashlib.sha256(data).hexdigest() for data in (discovery_bytes, jwks_bytes))
    for digest, expected in zip(digests, (expected_discovery, expected_jwks)):
        if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
            fail("missing trusted digest")
        if not hmac.compare_digest(digest, expected):
            fail("metadata differs from independently trusted digest")
    return digests


def run_local(command):
    try:
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=True,
            env=ENV,
        )
    except (OSError, subprocess.SubprocessError):
        fail("local Kubernetes metadata request failed")
    return result.stdout


def validate_local_address(value):
    try:
        address = ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError:
        fail("reviewed address must be an IPv4 literal")
    if str(address) != value or not any(address in network for network in PRIVATE_NETWORKS):
        fail("reviewed address must be an RFC1918 IPv4 literal")
    addresses = parse_document(run_local(["/usr/sbin/ip", "-j", "-4", "address", "show"]))
    if not isinstance(addresses, list) or not any(
        entry.get("family") == "inet" and entry.get("local") == value
        for interface in addresses if isinstance(interface, dict)
        for entry in interface.get("addr_info", []) if isinstance(entry, dict)
    ):
        fail("reviewed address is not assigned locally")
    routes = parse_document(run_local(["/usr/sbin/ip", "-j", "-4", "route", "get", value]))
    if (not isinstance(routes, list) or len(routes) != 1 or not isinstance(routes[0], dict)
            or routes[0].get("type") != "local" or routes[0].get("dst") != value):
        fail("reviewed address does not resolve to a local route")


def validate_kubeconfig(data, address):
    config = parse_document(data)
    if not isinstance(config, dict):
        fail("invalid local kubeconfig")
    clusters, users = config.get("clusters"), config.get("users")
    if (not isinstance(clusters, list) or len(clusters) != 1 or not isinstance(clusters[0], dict)
            or not isinstance(users, list) or len(users) != 1 or not isinstance(users[0], dict)):
        fail("unexpected local kubeconfig")
    cluster, user = clusters[0].get("cluster"), users[0].get("user")
    if (not isinstance(cluster, dict) or set(cluster) != {"server", "certificate-authority-data"}
            or not cluster["certificate-authority-data"]
            or cluster["server"] not in ("https://127.0.0.1:6443", f"https://{address}:6443")):
        fail("unsupported kubeconfig cluster or TLS settings")
    if (not isinstance(user, dict) or set(user) != {"client-certificate-data", "client-key-data"}
            or not all(user.values())):
        fail("unsupported kubeconfig authentication")


def read_local(address, path):
    if path not in ("/.well-known/openid-configuration", "/openid/v1/jwks"):
        fail("unsupported metadata path")
    return run_local(
        KUBECTL + ["--server", f"https://{address}:6443", "--insecure-skip-tls-verify=false",
                   "get", "--raw", path]
    )


def main():
    from ansible.module_utils.basic import AnsibleModule

    module = AnsibleModule(
        argument_spec={
            "local_ipv4": {"type": "str", "required": True},
            "discovery_sha256": {"type": "str", "required": True},
            "jwks_sha256": {"type": "str", "required": True},
        },
        supports_check_mode=False,
    )
    try:
        address = module.params["local_ipv4"]
        validate_local_address(address)
        validate_kubeconfig(run_local(KUBECTL + ["config", "view", "--minify", "-o", "json"]), address)
        discovery = read_local(address, "/.well-known/openid-configuration")
        jwks = read_local(address, "/openid/v1/jwks")
        hashes = validate(discovery, jwks, module.params["discovery_sha256"], module.params["jwks_sha256"])
    except ValueError as exc:
        module.fail_json(msg=str(exc))
    module.exit_json(changed=False, discovery_sha256=hashes[0], jwks_sha256=hashes[1])


if __name__ == "__main__":
    main()
