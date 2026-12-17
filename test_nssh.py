import unittest

import nssh


def host(name, ip="10.0.0.1/24", status="active"):
    return {
        "name": name,
        "primary_ip": {"address": ip} if ip else None,
        "status": {"value": status},
    }


class FakeNetbox:
    """Minimaler NetBox-Ersatz: filtert wie die API nach name, name__ic und status."""

    def __init__(self, devices=(), vms=()):
        self.data = {nssh.ENDPOINTS[0]: list(devices), nssh.ENDPOINTS[1]: list(vms)}

    def __call__(self, endpoint, params):
        hosts = self.data[endpoint]
        if "name" in params:
            hosts = [h for h in hosts if h["name"] == params["name"]]
        if "name__ic" in params:
            hosts = [h for h in hosts if params["name__ic"].lower() in h["name"].lower()]
        if "status" in params:
            hosts = [h for h in hosts if h["status"]["value"] == params["status"]]
        return hosts[: params["limit"]]


class ParseArgsTest(unittest.TestCase):
    def test_hostname_only(self):
        self.assertEqual(nssh.parse_args(["web-01"]), (None, False, "web-01", []))

    def test_own_options_before_hostname(self):
        self.assertEqual(
            nssh.parse_args(["--all", "-u", "root", "web-01"]),
            ("root", True, "web-01", []),
        )

    def test_everything_after_hostname_goes_to_ssh(self):
        self.assertEqual(
            nssh.parse_args(["web-01", "-p", "2222", "--all", "-u", "x", "uptime"]),
            (None, False, "web-01", ["-p", "2222", "--all", "-u", "x", "uptime"]),
        )

    def test_attached_username(self):
        self.assertEqual(nssh.parse_args(["-uroot", "web-01"])[0], "root")

    def test_missing_hostname(self):
        with self.assertRaises(nssh.UsageError):
            nssh.parse_args(["--all"])

    def test_unknown_option_before_hostname(self):
        with self.assertRaises(nssh.UsageError):
            nssh.parse_args(["-p", "2222", "web-01"])


class ResolveTest(unittest.TestCase):
    def test_exact_device(self):
        netbox = FakeNetbox(devices=[host("web-01", "10.1.2.3/24")])
        self.assertEqual(nssh.resolve(netbox, "web-01", False), ("10.1.2.3", None))

    def test_exact_vm_ipv6(self):
        netbox = FakeNetbox(vms=[host("vm-01", "2001:db8::1/64")])
        self.assertEqual(nssh.resolve(netbox, "vm-01", False), ("2001:db8::1", None))

    def test_inactive_host_is_skipped_by_default(self):
        netbox = FakeNetbox(devices=[host("old-01", status="offline")])
        ip, message = nssh.resolve(netbox, "old-01", False)
        self.assertIsNone(ip)
        self.assertIn('Status "offline"', message)
        self.assertIn("--all", message)

    def test_inactive_host_with_all(self):
        netbox = FakeNetbox(devices=[host("old-01", "10.9.9.9/24", "offline")])
        self.assertEqual(nssh.resolve(netbox, "old-01", True), ("10.9.9.9", None))

    def test_similar_hosts_show_name_ip_status(self):
        netbox = FakeNetbox(
            devices=[host("web-01", "10.0.0.1/24"), host("web-02", None)],
            vms=[host("web-03", "10.0.0.3/24", "offline")],
        )
        ip, message = nssh.resolve(netbox, "web", False)
        self.assertIsNone(ip)
        self.assertRegex(message, r"web-01\s+10\.0\.0\.1\s+active")
        self.assertRegex(message, r"web-02\s+\(keine primäre IP\)\s+active")
        self.assertNotIn("web-03", message)

    def test_similar_hosts_with_all_include_inactive(self):
        netbox = FakeNetbox(vms=[host("web-03", "10.0.0.3/24", "offline")])
        _, message = nssh.resolve(netbox, "web", True)
        self.assertRegex(message, r"web-03\s+10\.0\.0\.3\s+offline")

    def test_not_found(self):
        ip, message = nssh.resolve(FakeNetbox(), "nix", False)
        self.assertIsNone(ip)
        self.assertIn("nicht in NetBox gefunden", message)


class AuthHeaderTest(unittest.TestCase):
    def test_v1_token(self):
        self.assertEqual(nssh.auth_header("abc123"), "Token abc123")

    def test_v2_token(self):
        self.assertEqual(nssh.auth_header("nbt_id.secret"), "Bearer nbt_id.secret")


if __name__ == "__main__":
    unittest.main()
