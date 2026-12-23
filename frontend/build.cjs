// npm ci && npm run build
const fs = require("node:fs");
const path = require("node:path");
const esbuild = require("esbuild");

const bundle = esbuild.buildSync({
  entryPoints: [path.join(__dirname, "panel.js")],
  bundle: true,
  format: "iife",
  write: false,
  minify: true,
  legalComments: "inline",
  metafile: true,
});
const packages = new Set();
for (const input of Object.keys(bundle.metafile.inputs)) {
  const match = input.match(/node_modules\/((?:@[^/]+\/)?[^/]+)/);
  if (match) packages.add(match[1]);
}
console.log("Bundled packages", [...packages].sort());
const source = fs
  .readFileSync(path.join(__dirname, "panel.html"), "utf8")
  .replace(/@@([a-z0-9-]+)@@/g, (_, asset) => {
    const png = fs.readFileSync(
      path.join(__dirname, "../assets", asset + ".png"),
    );
    return "data:image/png;base64," + png.toString("base64");
  });
fs.writeFileSync(
  path.join(__dirname, "../plugin/board.html"),
  source.replace("/* EMBED_APP */", () =>
    bundle.outputFiles[0].text.replace(/<\/script/gi, "<\\/script"),
  ),
);
