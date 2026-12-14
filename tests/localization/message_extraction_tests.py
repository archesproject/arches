import argparse
import ast
import contextlib
import gettext
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from enum import Enum, unique
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("xgettext"), "xgettext is required")
class MessageExtractionTests(unittest.TestCase):
    def test_formatted_backend_messages_are_extractable(self):
        result = subprocess.run(
            [
                "xgettext",
                "--language=Python",
                "--keyword=_",
                "--keyword=_noop",
                "--keyword=gettext_lazy",
                "--no-wrap",
                "--output=-",
                "arches/app/etl_modules/base_import_module.py",
                "arches/app/datatypes/datatypes.py",
                "arches/settings.py",
                "arches/app/const.py",
                "arches/app/utils/password_validation.py",
                "arches/app/utils/file_validator.py",
                "arches/app/utils/skos.py",
                "arches/app/utils/data_management/resources/formats/format.py",
                "arches/app/utils/data_management/resources/formats/csvfile.py",
                "arches/app/utils/data_management/resources/formats/rdffile.py",
                "arches/app/utils/data_management/resources/importer.py",
                "arches/db/graph_migrations/operations/base.py",
                "arches/db/graph_migrations/operations/node.py",
                "arches/db/graph_migrations/operations/nodegroup.py",
                "arches/db/graph_migrations/operations/edge.py",
                "arches/db/graph_migrations/operations/card.py",
                "arches/db/graph_migrations/operations/widget.py",
                "arches/db/graph_migrations/operations/graph.py",
                "arches/db/graph_migrations/drift.py",
                "arches/management/commands/es_index_diff.py",
                "arches/management/commands/add_users.py",
                "arches/management/commands/graph.py",
                "arches/management/commands/makegraphmigrations.py",
                "arches/management/commands/load_jsonld.py",
                "arches/management/commands/packages.py",
                "arches/management/commands/utils.py",
                "arches/management/commands/showgraphmigrations.py",
                "arches/extensions/vue_components/management/commands/widget.py",
                "arches/extensions/vue_components/management/commands/validate.py",
                "arches/extensions/vue_components/utils/widget_synchronizer.py",
                "arches/extensions/controlled_lists/management/commands/controlled_lists.py",
                "arches/extensions/controlled_lists/management/commands/packages.py",
                "arches/extensions/querysets/querysets.py",
                "arches/extensions/querysets/utils/models.py",
                "arches/extensions/querysets/rest_framework/multipart_json_parser.py",
                "arches/extensions/controlled_lists/views.py",
                "arches/app/views/api/validator.py",
                "arches/install/arches_admin.py",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        for message in (
            "Invalid {} Format",
            "node",
            "Nodes with excess widgets",
            "Widgets without a mapping to an Arches Vue Components Vue component",
            "Linked Tile Not Found",
            "The SKOS file doesn't appear to have any Top Concepts defined.",
            "Image Reader",
            "Displays most image file types",
            "Multiple possible branches and no @type given: {value}",
            "{count} resource processed",
            "ERROR: There is no shapefile in this zipfile.",
            "Nodes with excess widgets",
            "Widgets without a mapping to an Arches Vue Components Vue component",
            "Be longer than {0} characters",
            "File type is not permitted: {extension}",
            "{0} of {1} resources saved",
            "No widget found with the name '{widget_name}'.",
            "Directory for the reports. Default: ./es_index_diff_<YYYYmmdd_HHMMSS>",
            "Shows all graph migrations for Arches applications.",
            "Cannot write graph migrations to {directory}.",
            "Not loading records > {size}kb",
            "Celery detected: Resource instances loading. Log in to arches to be notified on completion.",
            "are you sure you want to continue?",
            "Alter {kind} {pk} ({changed})",
            "{migration}: nodegroup {nodegroup} has {count} tile",
            "node",
            "Created mapping for widget '{widget}' with component: '{component}'",
            "The controlled list '{name}' already exists.",
            "Language with code {code} does not exist. Please create this language before importing these data.",
            "No nodes found for graph with slug: {slug}",
            "Node alias {alias} not found in nodes.",
            "Manage Arches-based Applications",
            "Operation cancelled.",
            "No overwrite option indicated. Please rerun command with '-ow' parameter.",
            "Graph {} already has a draft_graph. Skipping...",
            "{number_of_existing_users} test users already exist.  Do you wish to add {user_count} new test users to Arches? (y or n):",
            "File extension {extension}/{detected_extension} not allowed",
            "Missing 'json' part in multipart payload",
            "Invalid JSON in 'json' part: {error}",
            "items to validate can only be of the following types: {types} -- eg: {example}",
        ):
            with self.subTest(message=message):
                self.assertIn(f'msgid "{message}"', result.stdout)


@unittest.skipUnless(shutil.which("msgfmt"), "msgfmt is required")
class StandaloneInstallerTranslationTests(unittest.TestCase):
    def test_installer_uses_catalog_without_django_initialization(self):
        path = ROOT / "arches/install/arches_admin.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        start = next(
            i
            for i, node in enumerate(tree.body)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "_"
                for target in node.targets
            )
        )
        end = next(
            i for i, node in enumerate(tree.body) if isinstance(node, ast.ClassDef)
        )
        command = next(
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "command_startproject"
        )
        prompt = next(
            node.args[0].value
            for node in ast.walk(command)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_"
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value.startswith("The project directory will be renamed")
        )
        translations = {
            "Manage Arches-based Applications": "Translated description",
            "Create the scaffolding for a new Arches project": "Translated command",
            "Operation cancelled.": "Translated cancellation.",
            prompt: "Rename {name} to {directory}? See {url}",
        }

        with tempfile.TemporaryDirectory() as directory:
            locale = Path(directory) / "locale" / "zz" / "LC_MESSAGES"
            locale.mkdir(parents=True)
            entries = [
                'msgid ""\nmsgstr "Content-Type: text/plain; charset=UTF-8\\n"\n'
            ]
            entries.extend(
                f"msgid {json.dumps(message)}\nmsgstr {json.dumps(translation)}\n"
                for message, translation in translations.items()
            )
            subprocess.run(
                ["msgfmt", "-o", str(locale / "django.mo"), "-"],
                input="\n".join(entries),
                text=True,
                check=True,
            )
            module = ast.Module(body=tree.body[start:end] + [command], type_ignores=[])
            namespace = {
                "arches": SimpleNamespace(
                    __file__=str(Path(directory) / "__init__.py")
                ),
                "argparse": argparse,
                "gettext": gettext,
                "os": os,
                "sys": sys,
            }
            with patch.dict(os.environ, {"LANGUAGE": "zz"}):
                exec(compile(module, str(path), "exec"), namespace)

            parser = namespace["parser"]
            self.assertIn("Translated description", parser.format_help())
            self.assertIn("Translated command", parser.format_help())
            args = parser.parse_args(["startproject", "my_project"])
            with patch("builtins.input", return_value="n") as input_mock:
                output = io.StringIO()
                with contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
                    namespace["command_startproject"](args)
            self.assertIn(
                "Rename my_project to my-project?", input_mock.call_args.args[0]
            )
            self.assertIn("Translated cancellation.", output.getvalue())

            with patch.dict(os.environ, {"LANGUAGE": "missing_language"}):
                exec(compile(module, str(path), "exec"), namespace)
            self.assertIn(
                "Manage Arches-based Applications", namespace["parser"].format_help()
            )


class MultipartParserTranslationTests(unittest.TestCase):
    def test_errors_are_translated_and_missing_json_is_reported(self):
        path = (
            ROOT / "arches/extensions/querysets/rest_framework/multipart_json_parser.py"
        )
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        parser_class = next(
            node for node in tree.body if isinstance(node, ast.ClassDef)
        )

        class MultiPartParser:
            def parse(self, *args):
                return self.parsed

        class ParseError(Exception):
            def __init__(self, detail):
                self.detail = detail
                super().__init__(detail)

        namespace = {
            "MultiPartParser": MultiPartParser,
            "DataAndFiles": lambda data, files: (data, files),
            "ParseError": ParseError,
            "_": lambda message: "translated: " + message,
            "json": json,
        }
        exec(
            compile(
                ast.Module(body=[parser_class], type_ignores=[]), str(path), "exec"
            ),
            namespace,
        )
        parser = namespace["MultiPartJSONParser"]()
        for data, files, expected in (
            ({}, {}, "Missing 'json' part"),
            ({"json": "{"}, {}, "Invalid JSON"),
            ({"json": "[]"}, {}, "'json' part did not decode"),
        ):
            with self.subTest(data=data):
                parser.parsed = SimpleNamespace(data=data, files=files)
                with self.assertRaises(ParseError) as error:
                    parser.parse(None)
                self.assertIn("translated: " + expected, error.exception.detail)
        parser.parsed = SimpleNamespace(
            data={}, files={"json": io.BytesIO(b'{"id": 1}')}
        )
        self.assertEqual(parser.parse(None)[0], {"id": 1})


class ControlledListUploadTranslationTests(unittest.TestCase):
    def test_unrecognized_file_type_returns_translated_error(self):
        path = ROOT / "arches/extensions/controlled_lists/views.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        view = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "ListView"
        )
        post = next(
            node
            for node in view.body
            if isinstance(node, ast.FunctionDef) and node.name == "post"
        )
        post.decorator_list = []
        namespace = {
            "_": lambda message: "translated: " + message,
            "filetype": SimpleNamespace(guess=lambda file: None),
            "JSONErrorResponse": lambda **kwargs: kwargs,
            "HTTPStatus": HTTPStatus,
        }
        exec(
            compile(ast.Module(body=[post], type_ignores=[]), str(path), "exec"),
            namespace,
        )
        request = SimpleNamespace(
            FILES={"skosfile": SimpleNamespace(name="upload.txt")},
            POST={"overwrite_option": "append"},
        )
        response = namespace["post"](None, request)
        self.assertEqual(response["status"], HTTPStatus.BAD_REQUEST)
        self.assertEqual(
            response["message"],
            "translated: File extension txt/translated: unknown not allowed",
        )


class CommandHelpTests(unittest.TestCase):
    def test_command_descriptions_are_translated_when_requested(self):
        for name in (
            "es_index_diff",
            "makegraphmigrations",
            "migrategraphs",
            "resources",
            "showgraphmigrations",
            "validate",
            "whatisthis",
        ):
            with self.subTest(command=name):
                path = ROOT / "arches" / "management" / "commands" / f"{name}.py"
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
                command = next(
                    node
                    for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Command"
                )
                help_method = next(
                    node
                    for node in command.body
                    if isinstance(node, ast.FunctionDef) and node.name == "help"
                )
                namespace = {"_": lambda message: f"translated: {message}"}
                module = ast.Module(
                    body=[
                        ast.ClassDef(
                            name="Command",
                            bases=[],
                            keywords=[],
                            body=[help_method],
                            decorator_list=[],
                        )
                    ],
                    type_ignores=[],
                )
                exec(
                    compile(ast.fix_missing_locations(module), str(path), "exec"),
                    namespace,
                )
                description = namespace["Command"]().help
                self.assertIsInstance(description, str)
                self.assertIn(
                    "translated:",
                    argparse.ArgumentParser(description=description).format_help(),
                )


class MessageExtractionAliasTests(unittest.TestCase):
    def test_django_makemessages_extracts_noop_alias(self):
        path = ROOT / "arches/management/commands/makemessages.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        options = next(
            node
            for node in tree.body[1].body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "xgettext_options"
                for target in node.targets
            )
        )
        self.assertIn(
            "--keyword=_noop",
            [
                node.value
                for node in options.value.elts
                if isinstance(node, ast.Constant)
            ],
        )


class IntegrityCheckTranslationTests(unittest.TestCase):
    def test_descriptions_follow_the_active_translation(self):
        for path, code in (
            ("arches/app/const.py", 1016),
            ("arches/extensions/vue_components/management/commands/validate.py", 2001),
        ):
            with self.subTest(path=path):
                tree = ast.parse(
                    (ROOT / path).read_text(encoding="utf-8"), filename=path
                )
                descriptions = next(
                    node
                    for node in tree.body
                    if isinstance(node, ast.Assign)
                    and any(
                        isinstance(target, ast.Name)
                        and target.id == "IntegrityCheckDescriptions"
                        for target in node.targets
                    )
                )
                check = next(
                    node
                    for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "IntegrityCheck"
                )
                namespace = {
                    "Enum": Enum,
                    "unique": unique,
                    "_noop": lambda message: message,
                    "_": lambda message: f"first: {message}",
                }
                module = ast.Module(body=[descriptions, check], type_ignores=[])
                exec(compile(module, path, "exec"), namespace)
                value = namespace["IntegrityCheck"](code)
                self.assertTrue(str(value).startswith("first: "))
                namespace["_"] = lambda message: f"second: {message}"
                self.assertTrue(str(value).startswith("second: "))


class GraphOperationTranslationTests(unittest.TestCase):
    def test_description_translates_without_changing_migration_name(self):
        path = ROOT / "arches/db/graph_migrations/operations/base.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        operation = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "_AlterRowOperation"
        )
        methods = [
            node
            for node in operation.body
            if isinstance(node, ast.FunctionDef)
            and node.name in ("describe", "migration_name_fragment")
        ]
        module = ast.Module(
            body=[
                ast.ClassDef(
                    name="Operation",
                    bases=[],
                    keywords=[],
                    body=methods,
                    decorator_list=[],
                )
            ],
            type_ignores=[],
        )
        namespace = {
            "_": lambda message: f"translated: {message}",
            "_noop": lambda message: message,
            "_short": lambda value: str(value)[:8],
        }
        exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)
        operation = namespace["Operation"]()
        operation.verbose_name = "node"
        operation._pk = "123456789"
        operation.changes = {"alias": "test"}
        self.assertEqual(
            operation.describe(), "translated: Alter translated: node 123456789 (alias)"
        )
        self.assertEqual(operation.migration_name_fragment, "alter_node_12345678")
