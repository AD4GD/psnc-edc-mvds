import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
INSTRUCTION = HERE.parent / "instruction"
SAGE_CONNECTOR = HERE.parent / "vars/edc-connector-instances-bst2-sage-paas/edwin-connector-vars.yaml"

TRUST = "edc.iam.trustedissuer."
MEMBERSHIP = "edc.iam.dcp.scopes.membership.value"
POLICY = ("psnc.policy.credential.profile", "psnc.policy.dataspace.id", "psnc.policy.catalog.role")


@unittest.skipUnless(INSTRUCTION.is_dir(), "needs the repository layout")
class CredentialProfile(unittest.TestCase):
    def render(self, profile, extra=""):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text("\n".join([(INSTRUCTION / "docker/.env.example").read_text(), (INSTRUCTION / f"profiles/{profile}/profile.env").read_text(), extra]))
            done = subprocess.run([HERE / "render-service-config", "--env", env, "--out", tmp], capture_output=True, text=True)
            if done.returncode:
                raise RuntimeError(done.stderr)
            lines = (Path(tmp) / "connector.properties").read_text().splitlines()
            return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))

    def test_sage_participants_use_the_credentials_of_our_sage_connectors(self):
        ours = dict(re.findall(r"^  ([A-Z_]+): (.+)$", SAGE_CONNECTOR.read_text(), re.M))
        rendered = self.render("sage")
        for key in (MEMBERSHIP, *POLICY, TRUST + "ishare.id"):
            self.assertEqual(rendered[key], ours[key.upper().replace(".", "_")], key)
        for alias in ("hub", "ishare"):
            types = re.findall(r"'(\w+Credential)'", ours[f"EDC_IAM_TRUSTEDISSUER_{alias.upper()}_SUPPORTEDTYPES"])
            self.assertEqual(sorted(json.loads(rendered[f"{TRUST}{alias}.supportedtypes"])), sorted(types), alias)

    def test_the_other_profiles_take_every_credential_from_the_hub(self):
        for profile in ("default", "ceads"):
            with self.subTest(profile):
                rendered = self.render(profile)
                self.assertTrue(rendered[MEMBERSHIP].endswith(":MembershipCredential:read"))
                self.assertEqual([rendered[key] for key in POLICY], ["dsh", "", ""])
                self.assertIn("MembershipCredential", json.loads(rendered[TRUST + "hub.supportedtypes"]))
                self.assertNotIn(TRUST + "ishare.id", rendered)

    def test_schemas_are_named_only_for_trusted_types(self):
        for profile in ("ceads", "sage"):
            rendered = self.render(profile)
            for key in [k for k in rendered if k.startswith(TRUST) and k.endswith(".properties")]:
                schemas = json.loads(rendered[key])["schemaUrls"]
                self.assertLessEqual(set(schemas), set(json.loads(rendered[key.replace(".properties", ".supportedtypes")])))

    def test_a_profile_that_could_not_work_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "must be dsh or ishare"):
            self.render("default", "CREDENTIAL_PROFILE=other")
        with self.assertRaisesRegex(RuntimeError, "ISHARE_VC_ISSUER_DID is required"):
            self.render("default", "CREDENTIAL_PROFILE=ishare")


if __name__ == "__main__":
    unittest.main()
