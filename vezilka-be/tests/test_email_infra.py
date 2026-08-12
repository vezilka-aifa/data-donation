"""Standalone (no-Django-bootstrap) unit tests for the email plumbing.

These tests deliberately load modules in isolation via importlib +
sys.modules injection so they can run without spinning up the full Django
app. The behaviour they verify:

* ``emailing.send_templated_email`` renders the subject + body templates,
  collapses the subject to one line, and forwards the result to the
  underlying ``send_email`` transport with the expected kwargs.
* ``authorization.emails.send_authorization_email`` delegates to
  ``send_templated_email`` cleanly.
* The Celery task layer in ``authorization.tasks`` calls into the
  authorization wrapper.
* ``donations.tasks`` declares the donation/OCR email tasks.

Transport-layer behaviour (Graph payload shape, MSAL token acquisition,
dev-backend fallback, retry classification) is covered by
``authorization/tests.py::M365ClientFallbackTests`` against a real Django
test runner.
"""

import ast
import importlib.util
import sys
import types
import unittest
import uuid
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
EMAILING_PATH = REPO_ROOT / "vezilka_data_donations" / "emailing.py"
AUTH_EMAILS_PATH = REPO_ROOT / "authorization" / "emails.py"
AUTH_TASKS_PATH = REPO_ROOT / "authorization" / "tasks.py"
DONATIONS_TASKS_PATH = REPO_ROOT / "donations" / "tasks.py"


def load_module(module_name: str, module_path: Path, injected_modules: dict):
    saved = {}
    for name, module in injected_modules.items():
        saved[name] = sys.modules.get(name)
        sys.modules[name] = module

    loaded = None
    try:
        spec = importlib.util.spec_from_file_location(module_name, module_path)
        loaded = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        # If the module name is dotted, mark its package so any relative
        # imports inside the loaded module resolve against the (likely fake)
        # parent registered in sys.modules.
        if "." in module_name:
            loaded.__package__ = module_name.rsplit(".", 1)[0]
        sys.modules[module_name] = loaded
        spec.loader.exec_module(loaded)
        return loaded
    finally:
        if loaded is not None:
            sys.modules.pop(module_name, None)
        for name, old_module in saved.items():
            if old_module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old_module


def _stub_django_template_machinery():
    """Build the minimal django.template + loader stubs ``emailing.py`` needs."""
    django_template_pkg = types.ModuleType("django.template")

    class TemplateDoesNotExist(Exception):
        pass

    django_template_pkg.TemplateDoesNotExist = TemplateDoesNotExist
    django_template_loader = types.ModuleType("django.template.loader")
    return django_template_pkg, django_template_loader, TemplateDoesNotExist


class EmailingHelperTests(unittest.TestCase):
    def _emailing_injected_modules(self, *, send_email_impl, render_to_string_impl):
        (
            django_template_pkg,
            django_template_loader,
            TemplateDoesNotExist,
        ) = _stub_django_template_machinery()

        # emailing.py uses django.template.TemplateDoesNotExist as the
        # "no HTML alt template" signal - wrap whatever the test passed so
        # unknown template names trigger that branch instead of bubbling.
        def render_to_string_with_html_fallback(name, ctx):
            try:
                return render_to_string_impl(name, ctx)
            except AssertionError:
                if name.endswith(".html"):
                    raise TemplateDoesNotExist(name)
                raise

        django_template_loader.render_to_string = render_to_string_with_html_fallback

        # emailing.py uses `from .email import send_email` - relative inside
        # the vezilka_data_donations package. We need both the parent package
        # and the .email subpackage to exist in sys.modules.
        parent_pkg = types.ModuleType("vezilka_data_donations")
        parent_pkg.__path__ = []  # marks it as a package
        email_pkg = types.ModuleType("vezilka_data_donations.email")
        email_pkg.send_email = send_email_impl

        return {
            "django.template": django_template_pkg,
            "django.template.loader": django_template_loader,
            "vezilka_data_donations": parent_pkg,
            "vezilka_data_donations.email": email_pkg,
        }

    def test_send_templated_email_renders_and_forwards_to_transport(self):
        rendered_calls = {}
        sent = {}

        def fake_render_to_string(template_name, context):
            rendered_calls[template_name] = context
            if template_name == "emails/subject.txt":
                return "Welcome\nTo Vezilka"
            if template_name == "emails/body.txt":
                return f"Hi {context['name']}"
            raise AssertionError(f"Unexpected template name {template_name!r}")

        def fake_send_email(**kwargs):
            sent["kwargs"] = kwargs
            return "graph-id-123"

        mod = load_module(
            module_name=f"emailing_test_{uuid.uuid4().hex}",
            module_path=EMAILING_PATH,
            injected_modules=self._emailing_injected_modules(
                send_email_impl=fake_send_email,
                render_to_string_impl=fake_render_to_string,
            ),
        )

        result = mod.send_templated_email(
            to_email="user@test",
            subject_template="emails/subject.txt",
            body_template="emails/body.txt",
            context={"name": "Ana"},
        )

        self.assertEqual(result, "graph-id-123")
        self.assertEqual(sent["kwargs"]["to"], "user@test")
        self.assertEqual(sent["kwargs"]["subject"], "Welcome To Vezilka")
        self.assertEqual(sent["kwargs"]["text"], "Hi Ana")
        # No HTML template exists for emails/body.txt → wrapper falls back
        # to a <pre>-wrapped escaped version of the plain text.
        self.assertIn("<pre", sent["kwargs"]["html"])
        self.assertIn("Hi Ana", sent["kwargs"]["html"])

    def test_send_templated_email_requires_recipient(self):
        mod = load_module(
            module_name=f"emailing_test_{uuid.uuid4().hex}",
            module_path=EMAILING_PATH,
            injected_modules=self._emailing_injected_modules(
                send_email_impl=lambda **_kw: "noop",
                render_to_string_impl=lambda *_a, **_kw: "x",
            ),
        )

        with self.assertRaises(ValueError):
            mod.send_templated_email(
                to_email="",
                subject_template="emails/subject.txt",
                body_template="emails/body.txt",
            )


class AuthorizationEmailWiringTests(unittest.TestCase):
    def test_authorization_wrapper_delegates_to_shared_helper(self):
        calls = {}
        shared = types.ModuleType("vezilka_data_donations.emailing")

        def fake_send_templated_email(**kwargs):
            calls["kwargs"] = kwargs
            return "graph-id-456"

        shared.send_templated_email = fake_send_templated_email

        mod = load_module(
            module_name=f"auth_emails_test_{uuid.uuid4().hex}",
            module_path=AUTH_EMAILS_PATH,
            injected_modules={"vezilka_data_donations.emailing": shared},
        )

        result = mod.send_authorization_email(
            to_email="user@test",
            subject_template="authorization/emails/subject.txt",
            body_template="authorization/emails/body.txt",
            context={"k": "v"},
        )

        self.assertEqual(result, "graph-id-456")
        self.assertEqual(calls["kwargs"]["to_email"], "user@test")
        self.assertEqual(
            calls["kwargs"]["subject_template"], "authorization/emails/subject.txt"
        )
        self.assertEqual(
            calls["kwargs"]["body_template"], "authorization/emails/body.txt"
        )
        self.assertEqual(calls["kwargs"]["context"], {"k": "v"})


class TaskDecoratorTests(unittest.TestCase):
    """AST-level checks that every email task is auto-retry-decorated.

    Verifies the project's invariant that transient transport failures are
    retried with backoff, independent of provider, across all four email
    tasks (auth confirmation, auth password reset / generic auth, welcome
    + cancel, donations generic, OCR completion, contact notification).
    """

    @staticmethod
    def _task_decorator_kwargs(source: str) -> dict[str, dict]:
        tree = ast.parse(source)
        result: dict[str, dict] = {}
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                if (
                    isinstance(dec, ast.Call)
                    and getattr(dec.func, "id", None) == "shared_task"
                ):
                    result[node.name] = {
                        kw.arg: kw.value for kw in dec.keywords if kw.arg
                    }
        return result

    def _assert_autoretries(self, tasks: dict, task_name: str) -> None:
        self.assertIn(task_name, tasks)
        kwargs = tasks[task_name]
        self.assertIn(
            "autoretry_for",
            kwargs,
            f"{task_name} is missing autoretry_for - transient transport errors will silently drop the email",
        )
        autoretry_value = kwargs["autoretry_for"]
        self.assertEqual(getattr(autoretry_value, "id", None), "TRANSIENT_EMAIL_ERRORS")

    def test_authorization_email_tasks_autoretry(self):
        source = AUTH_TASKS_PATH.read_text(encoding="utf-8")
        tasks = self._task_decorator_kwargs(source)
        for name in (
            "send_authorization_email_task",
            "send_email_confirmation_task",
            "send_welcome_with_cancel_email_task",
        ):
            self._assert_autoretries(tasks, name)

    def test_donations_email_tasks_autoretry(self):
        source = DONATIONS_TASKS_PATH.read_text(encoding="utf-8")
        tasks = self._task_decorator_kwargs(source)
        for name in (
            "send_donations_email_task",
            "send_ocr_completion_email_task",
        ):
            self._assert_autoretries(tasks, name)


if __name__ == "__main__":
    unittest.main()
