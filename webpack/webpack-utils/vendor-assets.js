/* eslint-disable */

// Files the browser loads straight from node_modules (via `webpack_static` or
// RequireJS paths). They are copied into the webpack output at the same
// `node_modules/<path>` so only these files are ever collected as static files.
// A trailing "/" copies a whole directory. `optional` entries come from packages
// that applications (not core) install; they are skipped with a warning if absent.
// Projects and applications add entries via `staticNodeModules` in their package.json.
const CORE_VENDOR_ASSETS = [
    "normalize.css/normalize.css",
    "font-awesome/css/font-awesome.min.css",
    "font-awesome/fonts/",
    "primeicons/primeicons.css",
    "primeicons/fonts/",
    "jqtree/jqtree.css",
    "jqtree/jqtree-circle.png",
    "jquery/dist/jquery.min.js",
    "jqueryui/jquery-ui.min.js",
    "jquery-validation/dist/jquery.validate.min.js",
    "underscore/underscore-min.js",
    "knockout/build/output/knockout-latest.js",
    { path: "requirejs/require.js", optional: true },
    { path: "requirejs-text/text.js", optional: true },
    { path: "bootstrap/dist/js/bootstrap.min.js", optional: true },
];

const fs = require("fs");
const Path = require("path");

const PLUGIN_NAME = "VendorAssetsPlugin";

const readExtraAssets = (packageRoots) => {
    return packageRoots.flatMap((root) => {
        const packageJSONPath = Path.join(root, "package.json");
        if (!fs.existsSync(packageJSONPath)) {
            return [];
        }
        return (
            JSON.parse(fs.readFileSync(packageJSONPath, "utf-8"))
                .staticNodeModules || []
        );
    });
};

const listFiles = (directory) => {
    return fs
        .readdirSync(directory, { withFileTypes: true })
        .flatMap((entry) => {
            const fullPath = Path.join(directory, entry.name);
            return entry.isDirectory() ? listFiles(fullPath) : [fullPath];
        });
};

// Returns { files: [{ source, target }], missing: [], skipped: [] }
const resolveVendorAssets = (nodeModulesPath, assets) => {
    const result = { files: [], missing: [], skipped: [] };

    assets.forEach((asset) => {
        const { path: relativePath, optional } =
            typeof asset === "string" ? { path: asset } : asset;
        const source = Path.join(nodeModulesPath, relativePath);

        if (!fs.existsSync(source)) {
            (optional ? result.skipped : result.missing).push(relativePath);
        } else if (fs.statSync(source).isDirectory()) {
            listFiles(source).forEach((file) => {
                result.files.push({
                    source: file,
                    target: Path.relative(nodeModulesPath, file),
                });
            });
        } else {
            result.files.push({ source, target: relativePath });
        }
    });

    return result;
};

class VendorAssetsPlugin {
    constructor({ nodeModulesPath, assets }) {
        this.nodeModulesPath = nodeModulesPath;
        this.assets = assets;
    }

    apply(compiler) {
        const { webpack } = compiler;

        compiler.hooks.thisCompilation.tap(PLUGIN_NAME, (compilation) => {
            compilation.hooks.processAssets.tap(
                {
                    name: PLUGIN_NAME,
                    stage: webpack.Compilation.PROCESS_ASSETS_STAGE_ADDITIONAL,
                },
                () => {
                    const { files, missing, skipped } = resolveVendorAssets(
                        this.nodeModulesPath,
                        this.assets,
                    );

                    missing.forEach((relativePath) => {
                        compilation.errors.push(
                            new webpack.WebpackError(
                                `${PLUGIN_NAME}: node_modules/${relativePath} does not exist in ${this.nodeModulesPath}. ` +
                                    "Install the package or update the vendor asset list.",
                            ),
                        );
                    });
                    skipped.forEach((relativePath) => {
                        compilation.warnings.push(
                            new webpack.WebpackError(
                                `${PLUGIN_NAME}: optional node_modules/${relativePath} not installed; skipping.`,
                            ),
                        );
                    });

                    files.forEach(({ source, target }) => {
                        compilation.fileDependencies.add(source);
                        // `minimized` keeps Terser/CSS minimizers off already-built vendor files
                        compilation.emitAsset(
                            Path.posix.join(
                                "node_modules",
                                ...target.split(Path.sep),
                            ),
                            new webpack.sources.RawSource(
                                fs.readFileSync(source),
                            ),
                            { minimized: true },
                        );
                    });
                },
            );
        });
    }
}

module.exports = {
    CORE_VENDOR_ASSETS,
    VendorAssetsPlugin,
    readExtraAssets,
    resolveVendorAssets,
};
