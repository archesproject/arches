import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { JSDOM } from "jsdom";

const load = createRequire(import.meta.url);

test("validation messages are translated and custom messages still take precedence", () => {
    const root = path.resolve(
        path.dirname(fileURLToPath(import.meta.url)),
        "../..",
    );
    const dom = new JSDOM(
        '<!doctype html><form><input name="name"><input name="code"></form>',
        { url: "http://localhost/" },
    );
    globalThis.window = dom.window;
    globalThis.document = dom.window.document;
    try {
        const $ = load("jquery");
        load("jquery-validation");
        const arches = {
            translations: {
                validationMessages: {
                    required: "Champ obligatoire",
                    minlength: "Au moins {0} caractères",
                },
            },
        };
        const source = fs.readFileSync(
            path.join(root, "arches/app/media/js/utils/jquery-validation.js"),
            "utf8",
        );
        vm.runInNewContext(source.replace(/^import .*;\s*$/gm, ""), {
            $,
            arches,
        });
        const validator = $("form").validate({
            ignore: [],
            rules: { name: { required: true, minlength: 3 }, code: "required" },
            messages: { code: { required: "custom" } },
        });
        assert.equal(validator.form(), false);
        assert.equal(validator.errorMap.name, "Champ obligatoire");
        assert.equal(validator.errorMap.code, "custom");
        $("input[name=name]").val("a");
        validator.form();
        assert.equal(validator.errorMap.name, "Au moins 3 caractères");
    } finally {
        dom.window.close();
        delete globalThis.window;
        delete globalThis.document;
    }
});
