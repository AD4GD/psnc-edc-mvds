import importlib.machinery
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_loader("upgrade_deployment", importlib.machinery.SourceFileLoader("upgrade_deployment", str(HERE / "upgrade-deployment")))
ud = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ud)

FIXTURES = HERE / "test-fixtures/upgrade"
INSTRUCTION = HERE.parent / "instruction"
MAPPING = ud.load_map()
DOCKER_DIR = INSTRUCTION / "docker"
K8S_DIR = INSTRUCTION / "kubernetes"
PROFILES = INSTRUCTION / "profiles"


def docker_plan(variant, profile, **kwargs):
    return ud.plan_docker(FIXTURES / "docker" / variant, DOCKER_DIR, PROFILES, profile, kwargs.pop("image_tag", None), MAPPING, **kwargs)


def k8s_plan(variant, profile, image_tag=None):
    return ud.plan_kubernetes(FIXTURES / "kubernetes" / variant, K8S_DIR, PROFILES, profile, image_tag, MAPPING)


@unittest.skipUnless(DOCKER_DIR.is_dir(), "needs the repository layout")
class DockerUpgrade(unittest.TestCase):
    def test_variants_are_recognised(self):
        self.assertIn("SAGE-related", docker_plan("sage-related", "sage").report.variant)
        self.assertIn("CEADS-related", docker_plan("ceads-related", "ceads").report.variant)
        self.assertIn("develop", docker_plan("develop", "ceads").report.variant)

    def test_image_tag_is_forced_and_secrets_keep_their_values(self):
        for variant, profile in (("sage-related", "sage"), ("develop", "ceads"), ("ceads-related", "ceads")):
            with self.subTest(variant):
                plan = docker_plan(variant, profile)
                env = ud.parse_env(plan.files[".env"])
                self.assertEqual(ud.unquote(env["IMAGE_TAG"]), "latest")
                self.assertEqual(ud.unquote(env["KEYCLOAK_IMAGE_NAME"]), "identity-provider")
                old, _ = ud.read_old_env(FIXTURES / "docker" / variant, MAPPING["docker"]["old_files"])
                new = {}
                for name in (".env", "secrets/values.env", "secrets/vault.env"):
                    new.update(ud.parse_env(plan.files[name]))
                for key, value in old.items():
                    if key in new and key not in ("IMAGE_TAG", "ISSUER_DID", "FEDERATED_CATALOG_ADDRESS", "DATASPACE_HUB_URL"):
                        self.assertEqual(new[key], value, key)

    def test_ceads_related_secrets_move_from_env_to_values_env(self):
        plan = docker_plan("ceads-related", "ceads")
        values = ud.parse_env(plan.files["secrets/values.env"])
        old, _ = ud.read_old_env(FIXTURES / "docker/ceads-related", MAPPING["docker"]["old_files"])
        self.assertEqual(values["CONNECTOR_DB_PASSWORD"], old["CONNECTOR_DB_PASSWORD"])
        self.assertNotIn("CONNECTOR_DB_PASSWORD", ud.parse_env(plan.files[".env"]))
        self.assertNotIn("COMMON_DB_PASSWORD", plan.report.only_in_old)
        self.assertEqual(ud.parse_env(plan.files["secrets/vault.env"])["VAULT_ROOT_TOKEN"], old["VAULT_ROOT_TOKEN"])

    def test_catalog_proxy_settings_are_dropped(self):
        for variant, profile in (("sage-related", "sage"), ("develop", "ceads"), ("ceads-related", "ceads")):
            with self.subTest(variant):
                plan = docker_plan(variant, profile)
                new = {}
                for name in (".env", "secrets/values.env", "secrets/vault.env"):
                    new.update(ud.parse_env(plan.files[name]))
                self.assertFalse([key for key in new if "CATALOG_API_KEY" in key or "CATALOGPROXY" in key or "CATALOG_PROXY" in key])
                self.assertFalse([key for key in plan.report.only_in_old if "CATALOG" in key and "CLIENT_SECRET" not in key])
                self.assertNotIn("FEDERATED_CATALOG_ID", new)

    def test_profile_values_replace_angle_bracket_placeholders(self):
        env = ud.parse_env(docker_plan("develop", "ceads").files[".env"])
        self.assertIn("ceads", env["ISSUER_DID"])

    def test_an_older_sage_deployment_gets_the_ishare_credential_profile(self):
        self.assertEqual(ud.unquote(ud.parse_env(docker_plan("sage-related", "sage").files[".env"])["CREDENTIAL_PROFILE"]), "ishare")
        self.assertIn('credential_profile: "ishare"', k8s_plan("sage-related", "sage").files["vars/shared_vars.yaml"])

    def test_obsolete_pr_host_is_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(FIXTURES / "docker/sage-related", tmp, dirs_exist_ok=True)
            env_file = Path(tmp) / ".env"
            env_file.write_text(env_file.read_text().replace("pr-middleware.gdds.eu", "pr-middleware.62.3.175.232.nip.io"))
            plan = ud.plan_docker(tmp, DOCKER_DIR, PROFILES, "sage", None, MAPPING)
            self.assertIn("pr-middleware.gdds.eu", plan.files[".env"])
            self.assertTrue(any("nip.io" in item for item in plan.report.changed))

    def test_project_name_keeps_the_old_volumes(self):
        plan = docker_plan("sage-related", "sage")
        self.assertEqual(plan.project, "sage-related")
        self.assertIn("COMPOSE_PROJECT_NAME=sage-related", plan.files[".env"])
        self.assertEqual(docker_plan("sage-related", "sage", old_project="mystack").project, "mystack")

    def test_image_tag_override(self):
        self.assertEqual(ud.unquote(ud.parse_env(docker_plan("sage-related", "sage", image_tag="v0.11.0").files[".env"])["IMAGE_TAG"]), "v0.11.0")

    def test_default_profile_reports_what_must_be_filled(self):
        plan = docker_plan("sage-related", "default")
        self.assertTrue(any("iSHARE" in warning for warning in plan.report.warnings))
        self.assertIn("ISHARE_CLIENT_ID", plan.report.only_in_old)

    def test_old_directory_is_not_modified(self):
        before = {p: p.read_bytes() for p in (FIXTURES / "docker/sage-related").rglob("*") if p.is_file()}
        docker_plan("sage-related", "sage")
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_unknown_profile_and_empty_dir_fail(self):
        with self.assertRaises(ud.UpgradeError):
            docker_plan("sage-related", "nosuch")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ud.UpgradeError):
                ud.plan_docker(tmp, DOCKER_DIR, PROFILES, "sage", None, MAPPING)


@unittest.skipUnless(K8S_DIR.is_dir(), "needs the repository layout")
class KubernetesUpgrade(unittest.TestCase):
    def test_variants_are_recognised(self):
        self.assertIn("SAGE-related", k8s_plan("sage-related", "sage").report.variant)
        self.assertIn("CEADS-related", k8s_plan("ceads-related", "ceads").report.variant)
        self.assertIn("develop", k8s_plan("develop", "ceads").report.variant)

    def test_secret_prefix_follows_the_old_manifests(self):
        expected = {"sage-related": "{{ application }}-", "develop": "", "ceads-related": ""}
        for variant, profile in (("sage-related", "sage"), ("develop", "ceads"), ("ceads-related", "ceads")):
            with self.subTest(variant):
                plan = k8s_plan(variant, profile)
                self.assertIn(f'secrets_prefix: "{expected[variant]}"', plan.files["vars/shared_vars.yaml"])

    def test_openshift_routes_of_the_old_ceads_deployment_are_reported_not_kept(self):
        plan = k8s_plan("ceads-related", "ceads")
        self.assertNotIn("expose_with", plan.files["vars/shared_vars.yaml"])
        self.assertTrue(any("OpenShift Routes" in w for w in plan.report.warnings))

    def test_unknown_old_secret_naming_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(FIXTURES / "kubernetes/sage-related", tmp, dirs_exist_ok=True)
            (Path(tmp) / "secrets/connector.yaml").unlink()
            plan = ud.plan_kubernetes(tmp, K8S_DIR, PROFILES, "sage", None, MAPPING)
            self.assertTrue(any("cannot tell how the old Secrets were named" in w for w in plan.report.warnings))

    def test_tag_and_keycloak_image_are_the_profile_ones(self):
        for variant, profile in (("sage-related", "sage"), ("develop", "ceads"), ("ceads-related", "ceads")):
            with self.subTest(variant):
                shared = k8s_plan(variant, profile).files["vars/shared_vars.yaml"]
                self.assertIn('image_tag: "latest"', shared)
                self.assertIn("identity-provider:{{ image_tag }}", shared)
                self.assertNotIn("identity-provider-ishare", shared)

    def test_secret_values_are_kept(self):
        plan = k8s_plan("sage-related", "sage")
        old = (FIXTURES / "kubernetes/sage-related/vars/secrets.yaml").read_text()
        for line in old.splitlines():
            if ud.YAML_KEY.match(line) and "fake" in line:
                self.assertIn(line.strip(), [l.strip() for l in plan.files["vars/secrets.yaml"].splitlines()], line)

    def test_older_ceads_secrets_are_renamed(self):
        plan = k8s_plan("ceads-related", "ceads")
        old = (FIXTURES / "kubernetes/ceads-related/vars/secrets.yaml").read_text()
        old_values = dict(ud.flatten(ud.parse_yaml(old.splitlines())))
        secrets = plan.files["vars/secrets.yaml"]
        self.assertIn(f"connector_api_key: {old_values['secrets.connector.api_auth_key'].head}", secrets)
        self.assertIn(f"connector_db_password: {old_values['secrets.connector_db.postgres_password'].head}", secrets)
        self.assertIn(f"storage_secret_key: {old_values['secrets.storage.rustfs_secret_key'].head}", secrets)
        self.assertNotIn("connector_db_password: \"change-me", secrets)

    def test_catalog_proxy_settings_are_dropped(self):
        for variant, profile in (("ceads-related", "ceads"), ("sage-related", "sage"), ("develop", "default")):
            plan = k8s_plan(variant, profile)
            files = plan.files["vars/shared_vars.yaml"] + plan.files["vars/secrets.yaml"]
            self.assertNotIn("catalog_api_key", files)
            self.assertNotIn("catalogproxy", files)
            self.assertFalse([key for key in plan.report.only_in_old if "catalog" in key and "federated" not in key], variant)
        self.assertNotIn("federated_catalog_id", k8s_plan("ceads-related", "ceads").files["vars/shared_vars.yaml"])

    def test_removed_connector_auth_key_is_dropped(self):
        for variant, profile in (("ceads-related", "ceads"), ("sage-related", "sage"), ("develop", "ceads")):
            with self.subTest(variant):
                plan = k8s_plan(variant, profile)
                self.assertNotIn("web_http_auth_key", plan.files["vars/secrets.yaml"])
                self.assertNotIn("secrets.connector.web_http_auth_key", plan.report.only_in_old)
                for key in ("web_http_management_auth_key", "web_http_control_auth_key", "web_http_management_auth_audience",
                            "identity_hub_sts_public_key_id"):
                    self.assertNotIn(key, plan.files["vars/secrets.yaml"] + plan.files["vars/shared_vars.yaml"])
                    self.assertFalse([k for k in plan.report.only_in_old if key in k])

    def test_vault_secrets_are_copied(self):
        plan = k8s_plan("sage-related", "sage")
        self.assertEqual(plan.files["secrets/vault.secrets"], (FIXTURES / "kubernetes/sage-related/secrets/vault.secrets").read_text())

    def test_image_tag_override(self):
        self.assertIn('image_tag: "v0.11.0"', k8s_plan("sage-related", "sage", "v0.11.0").files["vars/shared_vars.yaml"])

    def test_merged_files_are_valid_yaml(self):
        python = ud.find_yaml_python()
        if python is None:
            self.skipTest("no PyYAML")
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            for variant, profile in (("sage-related", "sage"), ("develop", "ceads"), ("ceads-related", "ceads")):
                ud.write_tree(Path(tmp) / variant, k8s_plan(variant, profile).files)
                code = "import sys,yaml\nfor f in sys.argv[1:]:\n    yaml.safe_load(open(f))\n"
                result = subprocess.run([python, "-c", code, str(Path(tmp) / variant / "vars/shared_vars.yaml"), str(Path(tmp) / variant / "vars/secrets.yaml")],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_secrets_prefix_of_a_deployment_with_profiles_is_kept(self):
        for prefix in ("", "{{ application }}-"):
            with self.subTest(prefix), tempfile.TemporaryDirectory() as tmp:
                old = Path(tmp)
                k8s_init(old, "ceads")
                shared = old / "vars/shared_vars.yaml"
                shared.write_text(shared.read_text().replace('secrets_prefix: "{{ application }}-"', f'secrets_prefix: "{prefix}"'))
                (old / "secrets").mkdir()
                shutil.copy(K8S_DIR / "secrets/connector.yaml", old / "secrets/connector.yaml")
                plan = ud.plan_kubernetes(old, K8S_DIR, PROFILES, None, None, MAPPING)
                self.assertIn(f'secrets_prefix: "{prefix}"', plan.files["vars/shared_vars.yaml"])


@unittest.skipUnless(DOCKER_DIR.is_dir(), "needs the repository layout")
class VariantDetection(unittest.TestCase):
    def test_deployments_with_profiles_are_not_taken_for_legacy_layouts(self):
        for profile in ("default", "ceads", "sage"):
            with self.subTest(profile), tempfile.TemporaryDirectory() as tmp:
                old = Path(tmp)
                (old / "secrets").mkdir()
                (old / ".env").write_text((DOCKER_DIR / ".env.example").read_text() + (PROFILES / profile / "profile.env").read_text())
                shutil.copy(DOCKER_DIR / "secrets/values.env.example", old / "secrets/values.env")
                (old / "vars").mkdir()
                (old / "vars/shared_vars.yaml").write_text((K8S_DIR / "vars/shared_vars.base.yaml").read_text() + (PROFILES / profile / "shared_vars.yaml").read_text())
                shutil.copy(K8S_DIR / "vars/secrets.yaml.example", old / "vars/secrets.yaml")
                docker = ud.plan_docker(old, DOCKER_DIR, PROFILES, profile, None, MAPPING).report.variant
                k8s = ud.plan_kubernetes(old, K8S_DIR, PROFILES, profile, None, MAPPING).report.variant
                self.assertIn("instruction with profiles", docker)
                self.assertIn("instruction with profiles", k8s)

    def test_legacy_kubernetes_layouts(self):
        for variant, expected in (("sage-related", "SAGE-related"), ("ceads-related", "CEADS-related"), ("develop", "develop")):
            with self.subTest(variant):
                self.assertIn(expected, k8s_plan(variant, "ceads").report.variant)


def docker_init(directory, profile, drop=(), issuer=None):
    """The .env that "make init PROFILE=<profile>" writes, without the keys in drop."""
    lines = ((DOCKER_DIR / ".env.example").read_text() + (PROFILES / profile / "profile.env").read_text()).splitlines()
    if issuer:
        lines.append(f"ISSUER_DID={issuer}")
    (directory / ".env").write_text("\n".join(l for l in lines if l.split("=")[0] not in drop) + "\n")
    (directory / "secrets").mkdir(exist_ok=True)
    for name in ("values", "vault"):
        shutil.copy(DOCKER_DIR / f"secrets/{name}.env.example", directory / f"secrets/{name}.env")


def k8s_init(directory, profile, drop=(), issuer=None):
    lines = ((K8S_DIR / "vars/shared_vars.base.yaml").read_text() + (PROFILES / profile / "shared_vars.yaml").read_text()).splitlines()
    if issuer:
        lines = [f'issuer_did: "{issuer}"' if l.startswith("issuer_did:") else l for l in lines]
    (directory / "vars").mkdir(exist_ok=True)
    (directory / "vars/shared_vars.yaml").write_text("\n".join(l for l in lines if l.split(":")[0] not in drop) + "\n")
    shutil.copy(K8S_DIR / "vars/secrets.yaml.example", directory / "vars/secrets.yaml")


@unittest.skipUnless(DOCKER_DIR.is_dir(), "needs the repository layout")
class ProfileSelection(unittest.TestCase):
    def plans(self, profile, requested=None, drop=(), issuer=None):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp)
            docker_init(old, profile, drop, issuer)
            k8s_init(old, profile, drop, issuer)
            return (ud.plan_docker(old, DOCKER_DIR, PROFILES, requested, None, MAPPING),
                    ud.plan_kubernetes(old, K8S_DIR, PROFILES, requested, None, MAPPING))

    def test_recorded_profile_is_used(self):
        for profile in ("default", "ceads", "sage"):
            for plan in self.plans(profile):
                with self.subTest(profile):
                    self.assertEqual(plan.profile, profile)
                    self.assertIn(f"profile: {profile} (recorded in the old files)", plan.report.notes)

    def test_profile_is_recognised_by_issuer_did(self):
        for profile in ("ceads", "sage"):
            for plan in self.plans(profile, drop=("DEPLOYMENT_PROFILE", "deployment_profile")):
                with self.subTest(profile):
                    self.assertEqual(plan.profile, profile)
                    self.assertIn(f"profile: {profile} (recognised by its issuer DID)", plan.report.notes)

    def test_unknown_issuer_falls_back_to_default_with_a_warning(self):
        for issuer in (None, "did:web:data-space-hub.other.example"):
            for plan in self.plans("default", drop=("DEPLOYMENT_PROFILE", "deployment_profile"), issuer=issuer):
                with self.subTest(issuer):
                    self.assertEqual(plan.profile, "default")
                    self.assertTrue(any("cannot tell which profile" in w for w in plan.report.warnings))

    def test_explicit_profile_overrides_and_is_reported(self):
        docker, k8s = self.plans("ceads", requested="sage")
        self.assertIn("profile changed: ceads -> sage", docker.report.warnings)
        self.assertIn("profile changed: ceads -> sage", k8s.report.warnings)
        self.assertEqual(ud.unquote(ud.parse_env(docker.files[".env"])["DEPLOYMENT_PROFILE"]), "sage")
        self.assertIn('deployment_profile: "sage"', k8s.files["vars/shared_vars.yaml"])

    def test_old_deployment_without_recorded_profile_gets_it(self):
        docker, k8s = self.plans("sage", drop=("DEPLOYMENT_PROFILE", "deployment_profile"))
        self.assertEqual(ud.unquote(ud.parse_env(docker.files[".env"])["DEPLOYMENT_PROFILE"]), "sage")
        self.assertIn('deployment_profile: "sage"', k8s.files["vars/shared_vars.yaml"])

    def test_docker_upgrades_in_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            for name in (".env.example", "secrets/values.env.example", "secrets/vault.env.example"):
                (here / name).parent.mkdir(exist_ok=True)
                shutil.copy(DOCKER_DIR / name, here / name)
            docker_init(here, "ceads")
            before = (here / ".env").read_text()
            plan = ud.plan_docker(here, here, PROFILES, None, None, MAPPING)
            self.assertEqual(plan.profile, "ceads")
            self.assertEqual((here / ".env").read_text(), before)
            self.assertFalse(plan.report.only_in_old)

    def test_secrets_left_in_the_example_by_git_stash_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            k8s_init(here, "ceads")
            secrets = here / "vars/secrets.yaml"
            secrets.write_text(secrets.read_text().replace("change-me", "mine"))
            secrets.rename(here / "vars/secrets.yaml.example")
            with self.assertRaisesRegex(ud.UpgradeError, "git stash pop"):
                ud.plan_kubernetes(here, here, PROFILES, None, None, MAPPING)

    def test_kubernetes_upgrades_in_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            for name in ("vars/shared_vars.base.yaml", "vars/secrets.yaml.example", "secrets/connector.yaml"):
                (here / name).parent.mkdir(exist_ok=True)
                shutil.copy(K8S_DIR / name, here / name)
            k8s_init(here, "ceads")
            secrets = here / "vars/secrets.yaml"
            secrets.write_text(secrets.read_text().replace("change-me-connector-db-password", "mine"))
            before = secrets.read_text()
            plan = ud.plan_kubernetes(here, here, PROFILES, None, None, MAPPING)
            self.assertEqual(plan.profile, "ceads")
            self.assertEqual(plan.files["vars/secrets.yaml"], before)
            self.assertIn('secrets_prefix: "{{ application }}-"', plan.files["vars/shared_vars.yaml"])
            self.assertFalse(plan.report.only_in_old)


class YamlOverlay(unittest.TestCase):
    def merge(self, template, old, forced=(), sets=None, renames=None):
        report = ud.Report()
        index = dict(ud.flatten(ud.parse_yaml(old.splitlines())))
        mapping = {"forced": list(forced), "renames": renames or {}}
        text = ud.merge_yaml(template, index, mapping, {}, report, set(), "t", sets or {})
        return text, report

    def test_scalar_block_and_list_values_are_taken_from_old(self):
        template = "a: 1\nb: |\n  new\nc:\n  - x\nd:\n  e: 1\n"
        old = "a: 2\nb: |\n  old1\n  old2\nc:\n  - y\n  - z\nd:\n  e: 3\n"
        text, _ = self.merge(template, old)
        self.assertEqual(text, old)

    def test_new_keys_stay_and_comments_survive(self):
        text, report = self.merge("# note\na: 1\nb: 2  # why\n", "a: 5\n")
        self.assertEqual(text, "# note\na: 5\nb: 2  # why\n")
        self.assertIn("t: b", report.new)

    def test_forced_and_set_win(self):
        text, _ = self.merge("a: 1\nb: 2\n", "a: 9\nb: 9\n", forced=["a"], sets={"b": '""'})
        self.assertEqual(text, 'a: 1\nb: ""\n')

    def test_placeholders_in_old_are_not_used(self):
        text, report = self.merge("a: real\n", "a: CHANGE_ME_X\n")
        self.assertEqual(text, "a: real\n")

    def test_indent_difference_is_handled(self):
        text, _ = self.merge("m:\n    k: 1\n", "m:\n  k: 2\n")
        self.assertEqual(text, "m:\n    k: 2\n")


class Helpers(unittest.TestCase):
    def test_masking_hides_secret_values_only(self):
        self.assertEqual(ud.mask_line("edc.vault.hashicorp.token=abc"), "edc.vault.hashicorp.token=<masked>")
        self.assertEqual(ud.mask_line("edc.hostname=example.org"), "edc.hostname=example.org")
        self.assertEqual(ud.mask_line("  api_key: abc"), "  api_key: <masked>")

    def test_placeholders(self):
        for value in ("CHANGE_ME_X", "change-me-1", "<issuer-did>", '"<url>"'):
            self.assertTrue(ud.is_placeholder(value), value)
        for value in ("did:web:x", "PROVIDED_BY_DATA_SPACE", ""):
            self.assertFalse(ud.is_placeholder(value), value)

    def test_project_name_normalisation(self):
        self.assertEqual(ud.normalize_project("My Docker.Dir"), "mydockerdir")


if __name__ == "__main__":
    unittest.main()
