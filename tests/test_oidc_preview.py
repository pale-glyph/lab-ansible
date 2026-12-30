import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1] / "roles/oidc_publish/library/oidc_preview.py"
spec = importlib.util.spec_from_file_location("oidc_preview", MODULE)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


def encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def dump(value):
    return json.dumps(value, separators=(",", ":")).encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.discovery = {
            "issuer": preview.ISSUER,
            "jwks_uri": preview.JWKS_URI,
            "response_types_supported": ["id_token"],
            "subject_types_supported": ["public"],
            "id_token_signing_alg_values_supported": ["RS256"],
        }
        self.jwks = {"keys": [{
            "kty": "RSA", "use": "sig", "kid": "fixture", "alg": "RS256",
            "n": encode(b"\x80" + b"\x00" * 254 + b"\x01"), "e": "AQAB",
        }]}
        self.discovery_bytes = dump(self.discovery)
        self.jwks_bytes = dump(self.jwks)

    def validate(self, discovery=None, jwks=None):
        return preview.validate(
            self.discovery_bytes if discovery is None else discovery,
            self.jwks_bytes if jwks is None else jwks,
            sha(self.discovery_bytes), sha(self.jwks_bytes),
        )

    def test_exact_trusted_documents(self):
        self.assertEqual(self.validate(), (sha(self.discovery_bytes), sha(self.jwks_bytes)))

    def test_unknown_changes_fail_even_if_schema_is_valid(self):
        self.jwks["keys"][0]["kid"] = "new-key"
        with self.assertRaisesRegex(ValueError, "trusted digest"):
            self.validate(jwks=dump(self.jwks))

    def test_wrong_issuer_and_unknown_fields_fail_before_hash_comparison(self):
        self.discovery["issuer"] = "https://example.invalid"
        with self.assertRaisesRegex(ValueError, "issuer"):
            self.validate(discovery=dump(self.discovery))
        self.discovery["issuer"] = preview.ISSUER
        self.discovery["extra"] = "unexpected"
        with self.assertRaisesRegex(ValueError, "discovery fields"):
            self.validate(discovery=dump(self.discovery))

    def test_private_and_duplicate_keys_are_rejected(self):
        self.jwks["keys"][0]["d"] = "private"
        with self.assertRaisesRegex(ValueError, "key fields"):
            self.validate(jwks=dump(self.jwks))
        del self.jwks["keys"][0]["d"]
        self.jwks["keys"].append(self.jwks["keys"][0].copy())
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            self.validate(jwks=dump(self.jwks))

    def test_empty_invalid_and_duplicate_json_are_rejected(self):
        for value in (b"", b'{"keys":[]}', b'{"keys":[],"keys":[]}'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.validate(jwks=value)

    def test_weak_and_malformed_public_parameters_are_rejected(self):
        for modulus in ("AQ", "!!!!", "AAE", ""):
            self.jwks["keys"][0]["n"] = modulus
            with self.subTest(modulus=modulus), self.assertRaises(ValueError):
                self.validate(jwks=dump(self.jwks))

    @patch.object(preview.subprocess, "run")
    def test_local_request_validates_tls_and_hides_errors(self, run):
        run.return_value.stdout = b"fixture"
        self.assertEqual(preview.read_local("10.2.3.4", "/openid/v1/jwks"), b"fixture")
        self.assertIn("https://10.2.3.4:6443", run.call_args.args[0])
        self.assertIn("--insecure-skip-tls-verify=false", run.call_args.args[0])
        self.assertNotIn("HTTPS_PROXY", run.call_args.kwargs["env"])
        run.side_effect = subprocess.CalledProcessError(1, ["k3s"], stderr=b"secret")
        with self.assertRaisesRegex(ValueError, "^local Kubernetes metadata request failed$"):
            preview.read_local("10.2.3.4", "/openid/v1/jwks")

    @patch.object(preview, "run_local")
    def test_requires_an_assigned_private_address_and_local_route(self, run):
        run.side_effect = [
            dump([{"addr_info": [{"family": "inet", "local": "10.2.3.4"}]}]),
            dump([{"type": "local", "dst": "10.2.3.4"}]),
        ]
        preview.validate_local_address("10.2.3.4")
        self.assertEqual(run.call_count, 2)

    @patch.object(preview, "run_local")
    def test_rejects_non_private_literals_and_hostnames_before_running_commands(self, run):
        for value in ("", "localhost", "127.0.0.1", "8.8.8.8", "169.254.1.1", "::1", "010.2.3.4"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                preview.validate_local_address(value)
        run.assert_not_called()

    @patch.object(preview, "run_local")
    def test_rejects_remote_or_nonlocal_route(self, run):
        run.return_value = dump([{"addr_info": [{"family": "inet", "local": "10.2.3.5"}]}])
        with self.assertRaisesRegex(ValueError, "not assigned locally"):
            preview.validate_local_address("10.2.3.4")
        run.side_effect = [
            dump([{"addr_info": [{"family": "inet", "local": "10.2.3.4"}]}]),
            dump([{"dst": "10.2.3.4", "dev": "eth0"}]),
        ]
        with self.assertRaisesRegex(ValueError, "local route"):
            preview.validate_local_address("10.2.3.4")

    def test_kubeconfig_rejects_proxy_insecure_tls_and_external_auth(self):
        cluster = {"server": "https://127.0.0.1:6443", "certificate-authority-data": "REDACTED"}
        user = {"client-certificate-data": "REDACTED", "client-key-data": "REDACTED"}
        config = {"clusters": [{"cluster": cluster}], "users": [{"user": user}]}
        preview.validate_kubeconfig(dump(config), "10.2.3.4")
        for field, value in (("proxy-url", "http://proxy"), ("insecure-skip-tls-verify", True),
                             ("tls-server-name", "remote.example")):
            cluster[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                preview.validate_kubeconfig(dump(config), "10.2.3.4")
            del cluster[field]
        cluster["server"] = "https://remote.example:6443"
        with self.assertRaises(ValueError):
            preview.validate_kubeconfig(dump(config), "10.2.3.4")
        cluster["server"] = "https://10.2.3.4:6443"
        user["exec"] = {"command": "external"}
        with self.assertRaises(ValueError):
            preview.validate_kubeconfig(dump(config), "10.2.3.4")


if __name__ == "__main__":
    unittest.main()
