import arches
import os
import re
import shutil

from django.core.management.base import BaseCommand
from django.utils.translation import gettext as _
from arches.app.models.system_settings import settings


class Command(BaseCommand):  # pragma: no cover
    """
    Command for migrating projects between versions

    """

    def handle(self, *args, **options):
        answer = input(
            _(
                "This operation will upgrade your project to version 8.2\n"
                "This will replace the following files in your project:\n"
                "  - .github/dependabot.yml\n"
                "  - eslint.config.mjs\n"
                "  - vitest.config.mts\n"
                "This will also delete your project's entire webpack/ directory and recreate it "
                "from scratch, including:\n"
                "  - webpack/webpack-utils/build-filepath-lookup.js\n"
                "  - webpack/webpack-utils/patch-vue-compiler-sfc-type-resolution.js\n"
                "  - webpack/webpack.common.js\n"
                "  - webpack/webpack.config.dev.js\n"
                "  - webpack/webpack.config.prod.js\n"
                "Any other files you've added under webpack/ will be lost.\n"
                "This will also delete your project's entire vitest-utils/ directory and "
                "recreate it from scratch, including:\n"
                "  - vitest-utils/project-node-modules-fallback.ts\n"
                "Any other files you've added under vitest-utils/ will be lost.\n"
                "Continue? "
            )
        )

        if answer.lower() in ["y", "yes"]:
            self.update_to_v8_1()
            self.update_to_v8_2()
        else:
            self.stdout.write(_("Operation aborted."))

    def update_to_v8_2(self):
        self.stdout.write(_("Updating project to version 8.2..."))

        project_root = os.path.join(settings.APP_ROOT, "..")

        # Updates webpack config files
        if os.path.isdir(os.path.join(settings.APP_ROOT, "..", "webpack")):
            self.stdout.write(_("Removing previous webpack directory..."))
            shutil.rmtree(
                os.path.join(settings.APP_ROOT, "..", "webpack"), ignore_errors=True
            )
            self.stdout.write(_("Done!"))

        self.stdout.write(_("Creating updated webpack directory at project root..."))
        shutil.copytree(
            os.path.join(settings.ROOT_DIR, "install", "arches-templates", "webpack"),
            os.path.join(settings.APP_ROOT, "..", "webpack"),
        )
        self.stdout.write(_("Done!"))

        self._update_vitest_configuration(project_root)
        self._update_ci_workflow(project_root)
        self._add_translation_template_checks(project_root)
        self._exclude_spec_files_from_frontend_translations(project_root)

        self.stdout.write(_("Project successfully updated to version 8.2"))

    def _update_vitest_configuration(self, project_root):
        self.stdout.write(_("Updating vitest.config.mts..."))
        shutil.copy2(
            os.path.join(
                settings.ROOT_DIR, "install", "arches-templates", "vitest.config.mts"
            ),
            os.path.join(project_root, "vitest.config.mts"),
        )
        self.stdout.write(_("Done!"))

        vitest_utils_path = os.path.join(project_root, "vitest-utils")
        if os.path.isdir(vitest_utils_path):
            self.stdout.write(_("Removing previous vitest-utils directory..."))
            shutil.rmtree(vitest_utils_path, ignore_errors=True)
            self.stdout.write(_("Done!"))

        self.stdout.write(
            _("Creating updated vitest-utils directory at project root...")
        )
        shutil.copytree(
            os.path.join(
                settings.ROOT_DIR, "install", "arches-templates", "vitest-utils"
            ),
            vitest_utils_path,
        )
        self.stdout.write(_("Done!"))

    def _update_ci_workflow(self, project_root):
        workflow_path = os.path.join(project_root, ".github", "workflows", "main.yml")
        if not os.path.exists(workflow_path):
            self.stdout.write(_(".github/workflows/main.yml not found, skipping..."))
            return

        self.stdout.write(_("Updating CI Python version matrix..."))

        with open(workflow_path) as f:
            content = f.read()

        content = re.sub(
            r'(python-version:\s*\[)[^\]]*"3\.11"[^\]]*\]',
            'python-version: ["3.12", "3.13", "3.14"]',
            content,
        )
        content = re.sub(
            "image: postgis/postgis:14-3.4",
            "image: postgis/postgis:18-3.6",
            content,
        )

        with open(workflow_path, "w") as f:
            f.write(content)

        self.stdout.write(_("Done!"))

    def _add_translation_template_checks(self, project_root):
        action_relative_path = os.path.join(
            ".github", "actions", "build-and-test-branch", "action.yml"
        )
        action_path = os.path.join(project_root, action_relative_path)
        if not os.path.exists(action_path):
            self.stdout.write(f"{action_relative_path} not found, skipping...")
            return

        self.stdout.write(
            f"Adding translation template checks to {action_relative_path}..."
        )

        with open(action_path) as f:
            content = f.read()
        with open(
            os.path.join(
                settings.ROOT_DIR, "install", "arches-templates", action_relative_path
            )
        ) as f:
            template_content = f.read()

        content, substitution_count = re.subn(
            r"^(\s*sudo apt-get install (?!.*\bgettext\b).*?)[ \t]*$",
            r"\1 gettext",
            content,
            count=1,
            flags=re.MULTILINE,
        )
        if substitution_count:
            self.stdout.write("Added gettext to the apt-get install line")
        elif not re.search(r"apt-get install .*\bgettext\b", content):
            self.stdout.write(
                "apt-get install line not found, add gettext to your system "
                "dependencies yourself"
            )

        for step_name, following_step_name in [
            (
                "Check the frontend translation template is current",
                "Check backend formatting with black",
            ),
            (
                "Check the backend translation template is current",
                "Ensure previous Python coverage data is erased",
            ),
        ]:
            content = self._insert_action_step(
                content, template_content, step_name, following_step_name
            )

        with open(action_path, "w") as f:
            f.write(content)

        self.stdout.write("Done!")

    def _insert_action_step(
        self, content, template_content, step_name, following_step_name
    ):
        if f"- name: {step_name}\n" in content:
            self.stdout.write(f'"{step_name}" step already present, skipping...')
            return content

        following_step = f"    - name: {following_step_name}\n"
        if content.count(following_step) != 1:
            self.stdout.write(
                f'"{following_step_name}" step not found, skipping "{step_name}". '
                "Copy it from arches/install/arches-templates/.github/actions/"
                "build-and-test-branch/action.yml yourself."
            )
            return content

        step = re.search(
            rf"^    - name: {re.escape(step_name)}\n(?:(?!    - name: ).*\n)*",
            template_content,
            flags=re.MULTILINE,
        ).group(0)
        self.stdout.write(f'Added "{step_name}" step')
        return content.replace(following_step, step + following_step)

    def _exclude_spec_files_from_frontend_translations(self, project_root):
        gettext_config_path = os.path.join(project_root, "gettext.config.js")
        if not os.path.exists(gettext_config_path):
            self.stdout.write("gettext.config.js not found, skipping...")
            return

        with open(gettext_config_path) as f:
            content = f.read()

        empty_exclude = "exclude: [],"
        if content.count(empty_exclude) != 1:
            self.stdout.write(
                "gettext.config.js already excludes files from extraction, skipping. "
                'Add "**/*.spec.ts" to its exclude list yourself if needed.'
            )
            return

        self.stdout.write(
            "Excluding spec files from frontend translation extraction..."
        )
        with open(gettext_config_path, "w") as f:
            f.write(content.replace(empty_exclude, 'exclude: ["**/*.spec.ts"],'))
        self.stdout.write("Done!")

    def update_to_v8_1(self):
        self.stdout.write(_("Updating project to version 8.1..."))

        # Replaces eslint.config.mjs
        self.stdout.write(_("Updating eslint.config.mjs..."))

        if os.path.exists(os.path.join(settings.APP_ROOT, "..", "eslint.config.mjs")):
            os.remove(os.path.join(settings.APP_ROOT, "..", "eslint.config.mjs"))

        shutil.copy2(
            os.path.join(
                settings.ROOT_DIR, "install", "arches-templates", "eslint.config.mjs"
            ),
            os.path.join(settings.APP_ROOT, "..", "eslint.config.mjs"),
        )
        self.stdout.write(_("Done!"))

        # Adds .github/dependabot.yml
        self.stdout.write(_("Copying .github/dependabot.yml to project..."))
        shutil.copy(
            os.path.join(
                settings.ROOT_DIR,
                "install",
                "arches-templates",
                ".github",
                "dependabot.yml",
            ),
            os.path.join(settings.APP_ROOT, "..", ".github", "dependabot.yml"),
        )
        self.stdout.write(_("Done!"))

        # Updates webpack config files
        if os.path.isdir(os.path.join(settings.APP_ROOT, "..", "webpack")):
            self.stdout.write(_("Removing previous webpack directory..."))
            shutil.rmtree(
                os.path.join(settings.APP_ROOT, "..", "webpack"), ignore_errors=True
            )
            self.stdout.write(_("Done!"))

        self.stdout.write(_("Creating updated webpack directory at project root..."))
        shutil.copytree(
            os.path.join(settings.ROOT_DIR, "install", "arches-templates", "webpack"),
            os.path.join(settings.APP_ROOT, "..", "webpack"),
        )

        self.stdout.write(_("Project successfully updated to version 8.1"))
