/* eslint-disable */

const fs = require("fs");
const os = require("os");
const Path = require("path");

const {
    CORE_VENDOR_ASSETS,
    resolveVendorAssets,
    readExtraAssets,
} = require("./vendor-assets");

describe("CORE_VENDOR_ASSETS", () => {
    test("every required entry exists in node_modules", () => {
        const nodeModulesPath = Path.resolve(
            __dirname,
            "..",
            "..",
            "node_modules",
        );
        const required = CORE_VENDOR_ASSETS.filter(
            (asset) => typeof asset === "string",
        );
        const { missing, files } = resolveVendorAssets(
            nodeModulesPath,
            required,
        );

        expect(missing).toEqual([]);
        expect(files.length).toBeGreaterThanOrEqual(required.length);
    });
});

describe("resolveVendorAssets", () => {
    let root;

    beforeAll(() => {
        root = fs.mkdtempSync(Path.join(os.tmpdir(), "vendor-assets-"));
        fs.mkdirSync(Path.join(root, "pkg", "fonts", "sub"), {
            recursive: true,
        });
        fs.writeFileSync(Path.join(root, "pkg", "a.js"), "");
        fs.writeFileSync(Path.join(root, "pkg", "fonts", "sub", "f.woff"), "");
        fs.writeFileSync(
            Path.join(root, "package.json"),
            JSON.stringify({ staticNodeModules: ["pkg/a.js"] }),
        );
    });

    afterAll(() => fs.rmSync(root, { recursive: true, force: true }));

    test("expands directories, reports missing and skips optional", () => {
        const result = resolveVendorAssets(root, [
            "pkg/a.js",
            "pkg/fonts/",
            "pkg/nope.js",
            { path: "other/x.js", optional: true },
        ]);

        expect(result.files.map((file) => file.target).sort()).toEqual([
            "pkg/a.js",
            "pkg/fonts/sub/f.woff",
        ]);
        expect(result.missing).toEqual(["pkg/nope.js"]);
        expect(result.skipped).toEqual(["other/x.js"]);
    });

    test("readExtraAssets reads staticNodeModules from package roots", () => {
        expect(readExtraAssets([root, Path.join(root, "none")])).toEqual([
            "pkg/a.js",
        ]);
    });
});
