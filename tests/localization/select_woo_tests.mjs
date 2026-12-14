import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { JSDOM } from "jsdom";

const load = createRequire(import.meta.url);

test("SelectWoo uses translated messages and respects explicit language options", () => {
    const root = path.resolve(
        path.dirname(fileURLToPath(import.meta.url)),
        "../..",
    );
    const dom = new JSDOM(
        '<!doctype html><html lang="fr"><body><select id="a"></select><select id="b"></select><select id="c" data-language="en"></select><select id="d" lang="en"></select><select id="e"></select></body></html>',
        { url: "http://localhost/" },
    );
    globalThis.window = dom.window;
    globalThis.document = dom.window.document;
    try {
        const $ = load("jquery");
        load(
            path.join(root, "arches/app/media/js/select-woo/selectWoo.full.js"),
        )(dom.window, $);
        const arches = {
            translations: {
                selectWooErrorLoading: "chargement impossible",
                selectWooInputTooLong: (count) => `supprimer ${count}`,
                selectWooInputTooShort: (count) => `ajouter ${count}`,
                selectWooLoadingMore: "chargement",
                selectWooMaximumSelected: (count) => `maximum ${count}`,
                selectWooNoResults: "aucun résultat",
                selectWooSearching: "recherche",
            },
        };
        const source = fs.readFileSync(
            path.join(root, "arches/app/media/js/utils/select-woo.js"),
            "utf8",
        );
        vm.runInNewContext(source.replace(/^import .*;\s*$/gm, ""), {
            $,
            arches,
        });

        $("#a").selectWoo();
        const messages = $("#a").data("select2").options.get("translations");
        assert.equal(messages.get("noResults")(), "aucun résultat");
        assert.equal(
            messages.get("inputTooLong")({ input: "abcd", maximum: 2 }),
            "supprimer 2",
        );
        assert.equal(
            messages.get("inputTooShort")({ input: "a", minimum: 4 }),
            "ajouter 3",
        );
        assert.equal(
            messages.get("maximumSelected")({ maximum: 5 }),
            "maximum 5",
        );
        assert.equal(messages.get("errorLoading")(), "chargement impossible");
        assert.equal(messages.get("loadingMore")(), "chargement");
        assert.equal(messages.get("searching")(), "recherche");
        assert.equal($("#a").select2("data").length, 0);
        $("#a").selectWoo("open");
        assert.equal(
            document.querySelector(".select2-results__message").textContent,
            "aucun résultat",
        );
        $("#a").selectWoo("close");

        $("#b").select2({ language: { noResults: () => "custom" } });
        const custom = $("#b").data("select2").options.get("translations");
        assert.equal(custom.get("noResults")(), "custom");
        $("#c, #d, #e").selectWoo();
        for (const id of ["c", "d"]) {
            const explicit = $(`#${id}`)
                .data("select2")
                .options.get("translations");
            assert.equal(explicit.get("noResults")(), "No results found");
        }
        assert.equal(
            $("#e")
                .data("select2")
                .options.get("translations")
                .get("noResults")(),
            "aucun résultat",
        );
        assert.ok($.fn.select2.amd);
        assert.ok($.fn.selectWoo.defaults);
    } finally {
        dom.window.close();
        delete globalThis.window;
        delete globalThis.document;
    }
});
