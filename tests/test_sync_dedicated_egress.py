import copy
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.sync_dedicated_egress import (
    DEFAULT_URL,
    RuleListError,
    activation_commands,
    fetch_text,
    migrate_legacy_labels,
    parse_rule_list,
    update_sing_box_config,
    update_xray_config,
)


SAMPLE_RULES = """\
# Disabled OpenAI route
# DOMAIN-SUFFIX,openai.com
# DOMAIN-SUFFIX,chatgpt.com

DOMAIN-SUFFIX,proxy-seller.com
DOMAIN,gemini.google.com
DOMAIN,login.live.com
"""


class FetchTests(unittest.TestCase):
    @patch("scripts.sync_dedicated_egress.urllib.request.urlopen")
    @patch("scripts.sync_dedicated_egress.subprocess.run")
    def test_canonical_fetch_uses_the_current_immutable_revision(self, run, urlopen):
        revision = "a" * 40
        run.return_value.returncode = 0
        run.return_value.stdout = revision + "\trefs/heads/main\n"
        response = urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b"DOMAIN,gemini.google.com\n"

        self.assertEqual(fetch_text(DEFAULT_URL), "DOMAIN,gemini.google.com\n")
        self.assertEqual(urlopen.call_args.args[0].full_url, DEFAULT_URL.replace("/main/", f"/{revision}/"))

        run.return_value.stdout = "previous\trefs/heads/main\n"
        urlopen.reset_mock()
        with self.assertRaisesRegex(RuleListError, "canonical rules revision"):
            fetch_text(DEFAULT_URL)
        urlopen.assert_not_called()


class ParseRuleListTests(unittest.TestCase):
    def test_comments_are_ignored(self):
        rules = parse_rule_list(SAMPLE_RULES)

        self.assertEqual(
            rules,
            [
                ("DOMAIN-SUFFIX", "proxy-seller.com"),
                ("DOMAIN", "gemini.google.com"),
                ("DOMAIN", "login.live.com"),
            ],
        )

    def test_duplicate_active_rules_are_rejected(self):
        with self.assertRaisesRegex(RuleListError, "duplicate"):
            parse_rule_list("DOMAIN,example.com\nDOMAIN,example.com\n")

    def test_unsupported_rule_type_is_rejected(self):
        with self.assertRaisesRegex(RuleListError, "unsupported"):
            parse_rule_list("DOMAIN-KEYWORD,example\n")

    def test_repository_list_has_expected_active_and_disabled_boundaries(self):
        source = (
            Path(__file__).resolve().parents[1] / "dedicated-egress.list"
        ).read_text(encoding="utf-8")
        active = parse_rule_list(source)
        disabled_openai = [
            line
            for line in source.splitlines()
            if line.startswith("# DOMAIN")
        ]

        self.assertEqual(len(active), 60)
        self.assertEqual(len(disabled_openai), 20)
        self.assertIn(("DOMAIN", "labs.google"), active)
        self.assertIn(("DOMAIN", "labs.google.com"), active)
        self.assertIn(("DOMAIN", "aisandbox-pa.googleapis.com"), active)
        self.assertIn(("DOMAIN", "flow.google"), active)
        self.assertIn(("DOMAIN", "flow.google.com"), active)
        self.assertIn(("DOMAIN", "flow-content.google"), active)
        self.assertIn(("DOMAIN", "daily-cloudcode-pa.googleapis.com"), active)
        self.assertIn(("DOMAIN", "aicode.googleapis.com"), active)
        self.assertIn(("DOMAIN", "jetski-webchannel.googleapis.com"), active)
        self.assertIn(("DOMAIN", "geminiweb-pa.clients6.google.com"), active)
        self.assertFalse(
            any("openai" in domain or "chatgpt" in domain for _, domain in active)
        )


class RendererTests(unittest.TestCase):
    def setUp(self):
        self.rules = parse_rule_list(SAMPLE_RULES)

    def test_transport_specific_outbounds_receive_the_same_canonical_rules(self):
        outbounds = [{"tag": "dedicated-egress-tcp"}, {"tag": "dedicated-egress"}]
        xray_rules = [
            {"inboundTag": ["dedicated-egress-health"], "outboundTag": "dedicated-egress-tcp"},
            {"domain": [], "network": "tcp", "outboundTag": "dedicated-egress-tcp"},
            {"domain": [], "outboundTag": "dedicated-egress"},
        ]
        sing_rules = [
            {"inbound": ["dedicated-egress-health"], "outbound": "dedicated-egress-tcp"},
            {"domain": [], "network": "tcp", "outbound": "dedicated-egress-tcp"},
            {"domain_suffix": [], "network": "tcp", "outbound": "dedicated-egress-tcp"},
            {"domain": [], "outbound": "dedicated-egress"},
            {"domain_suffix": [], "outbound": "dedicated-egress"},
        ]

        update_xray_config({"outbounds": outbounds, "routing": {"rules": xray_rules}}, self.rules)
        update_sing_box_config({"outbounds": outbounds, "route": {"rules": sing_rules}}, self.rules)

        self.assertEqual(xray_rules[1]["domain"], xray_rules[2]["domain"])
        self.assertNotIn("domain", xray_rules[0])
        self.assertEqual(sing_rules[1]["domain"], sing_rules[3]["domain"])
        self.assertEqual(sing_rules[2]["domain_suffix"], sing_rules[4]["domain_suffix"])
        self.assertNotIn("domain", sing_rules[0])

    def test_notebook_sites_render_as_exact_dedicated_domains(self):
        source = (
            Path(__file__).resolve().parents[1] / "dedicated-egress.list"
        ).read_text(encoding="utf-8")
        rules = parse_rule_list(source)
        xray = {
            "routing": {
                "rules": [{"domain": [], "outboundTag": "dedicated-egress"}]
            }
        }
        sing_box = {
            "route": {
                "rules": [
                    {"domain": [], "outbound": "dedicated-egress"},
                    {"domain_suffix": [], "outbound": "dedicated-egress"},
                ]
            }
        }

        update_xray_config(xray, rules)
        update_sing_box_config(sing_box, rules)

        for host in (
            "notebook.google",
            "notebook.google.com",
            "notebooklm.google",
            "notebooklm.google.com",
        ):
            with self.subTest(host=host):
                self.assertIn("full:" + host, xray["routing"]["rules"][0]["domain"])
                self.assertIn(host, sing_box["route"]["rules"][0]["domain"])
        for suffix in ("google", "google.com", "googleapis.com"):
            self.assertNotIn(("DOMAIN-SUFFIX", suffix), rules)

    def test_claude_families_render_as_suffixes_on_both_servers(self):
        source = (Path(__file__).resolve().parents[1] / "dedicated-egress.list").read_text()
        rules = parse_rule_list(source)
        families = {"anthropic.com", "claude.ai", "claude.com", "claude.app",
                    "claudeusercontent.com", "claudemcpcontent.com", "claudemcpclient.com",
                    "clau.de", "ant.dev", "anthropic.team", "antspace.dev",
                    "chatbotclaude.com", "claude.dev", "claude.new", "claude.site",
                    "claudeacademy.com", "claudepages.dev", "claudestudio.com",
                    "modelcontextprotocol.io"}
        xray = {"routing": {"rules": [{"domain": [], "outboundTag": "dedicated-egress"}]}}
        sing_box = {"route": {"rules": [
            {"domain": [], "outbound": "dedicated-egress"},
            {"domain_suffix": [], "outbound": "dedicated-egress"}]}}
        update_xray_config(xray, rules)
        update_sing_box_config(sing_box, rules)
        for family in families:
            with self.subTest(family=family):
                self.assertIn(("DOMAIN-SUFFIX", family), rules)
                self.assertIn("domain:" + family, xray["routing"]["rules"][0]["domain"])
                self.assertIn(family, sing_box["route"]["rules"][1]["domain_suffix"])
        for host in ("anthropic.com.cdn.cloudflare.net", "servd-anthropic-website.b-cdn.net",
                     "anthropic.auth0.com", "anthropic-com.ghost.io", "cdn.growthbook.io",
                     "cdn.usefathom.com"):
            self.assertIn(("DOMAIN", host), rules)
            self.assertIn("full:" + host, xray["routing"]["rules"][0]["domain"])
            self.assertIn(host, sing_box["route"]["rules"][0]["domain"])
        for shared in ("cloudflare.com", "googleapis.com", "sentry.io", "githubusercontent.com"):
            self.assertNotIn(("DOMAIN-SUFFIX", shared), rules)

    def test_xray_rule_is_replaced(self):
        config = {
            "routing": {
                "rules": [
                    {
                        "inboundTag": ["dedicated-egress-health"],
                        "outboundTag": "dedicated-egress",
                    },
                    {
                        "domain": ["full:stale.example"],
                        "outboundTag": "dedicated-egress",
                    },
                ]
            }
        }

        update_xray_config(config, self.rules)

        self.assertEqual(
            config["routing"]["rules"][1]["domain"],
            [
                "domain:proxy-seller.com",
                "full:gemini.google.com",
                "full:login.live.com",
            ],
        )

    def test_sing_box_exact_and_suffix_rules_are_replaced(self):
        config = {
            "route": {
                "rules": [
                    {
                        "domain_suffix": ["stale.example"],
                        "outbound": "dedicated-egress",
                    },
                    {
                        "domain": ["stale.example"],
                        "outbound": "dedicated-egress",
                    },
                ]
            }
        }

        update_sing_box_config(config, self.rules)

        self.assertEqual(
            config["route"]["rules"][0]["domain_suffix"],
            ["proxy-seller.com"],
        )
        self.assertEqual(
            config["route"]["rules"][1]["domain"],
            ["gemini.google.com", "login.live.com"],
        )

    def test_ambiguous_dedicated_rules_are_rejected(self):
        config = {
            "route": {
                "rules": [
                    {"domain": ["one.example"], "outbound": "dedicated-egress"},
                    {"domain": ["two.example"], "outbound": "dedicated-egress"},
                    {
                        "domain_suffix": ["example"],
                        "outbound": "dedicated-egress",
                    },
                ]
            }
        }

        with self.assertRaisesRegex(RuleListError, "exact-domain"):
            update_sing_box_config(config, self.rules)


class MigrationTests(unittest.TestCase):
    def test_legacy_labels_are_renamed_recursively(self):
        config = {
            "outbounds": [
                {"tag": "openai-egress", "type": "socks"},
                {"tag": "openai-direct", "type": "direct"},
            ],
            "route": {
                "rules": [
                    {
                        "inbound": ["openai-split-health"],
                        "outbound": "openai-egress",
                    }
                ],
                "final": "openai-direct",
            },
        }
        original = copy.deepcopy(config)

        migrated = migrate_legacy_labels(config)

        self.assertEqual(original["outbounds"][0]["tag"], "openai-egress")
        self.assertEqual(migrated["outbounds"][0]["tag"], "dedicated-egress")
        self.assertEqual(migrated["outbounds"][1]["tag"], "default-egress")
        self.assertEqual(
            migrated["route"]["rules"][0]["inbound"],
            ["dedicated-egress-health"],
        )
        self.assertEqual(migrated["route"]["final"], "default-egress")


class ActivationTests(unittest.TestCase):
    def test_both_cores_use_restart_after_config_change(self):
        self.assertEqual(
            activation_commands(
                xray_changed=True,
                sing_box_changed=True,
                xray_service="xray.service",
                sing_box_service="sing-box.service",
            ),
            [
                ["systemctl", "restart", "xray.service"],
                ["systemctl", "restart", "sing-box.service"],
            ],
        )


if __name__ == "__main__":
    unittest.main()
