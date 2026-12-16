import { build } from "esbuild";
import { cpSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import assert from "node:assert/strict";

const read = path => readFileSync(path, "utf8");
const pkg = JSON.parse(read("upstream/package.json"));
assert.equal(pkg.name, "siri-llm");
const pinned = JSON.parse(read("package.json")).dependencies;
for (const [name, spec] of Object.entries({ ...pkg.dependencies, ...pkg.devDependencies }))
  assert.equal(spec.replace(/^\^/, ""), pinned[name], "Review upstream dependency " + name);

rmSync(".build", { recursive: true, force: true });
cpSync("upstream/src", ".build", { recursive: true });
function patch(file, edits) {
  const path = ".build/" + file;
  let source = read(path);
  for (const [before, after] of edits) {
    assert.equal(source.split(before).length, 2, "Review upstream change in " + file + ": " + before);
    source = source.replace(before, () => after);
  }
  writeFileSync(path, source);
}
patch("main.mjs", [
  ['import { loadArgs } from "./settings.mjs";', 'import { args as astraArgs } from "../patches/astra.mjs";'],
  ["const args = loadArgs();", "const args = astraArgs;"],
]);
patch("providers.mjs", [
  ['arg: "OpenAI",\n\t\tformat: "openai"', 'arg: "OpenAI",\n\t\tformat: "responses"'],
]);
patch("llm.mjs", [
  ['import { USER_AGENT }', 'import { searchOptions, cite, send } from "../patches/astra.mjs";\nimport { USER_AGENT }'],
  ["store: false, instructions: system,", "store: false, ...searchOptions(system),"],
  ['if (tools?.length) body.tools = tools.map(t => ({ type: "function", name: t.name, description: t.description, parameters: t.parameters }));',
   'if (tools?.length) body.tools.push(...tools.map(t => ({ type: "function", name: t.name, description: t.description, parameters: t.parameters })));'],
  ['part.type === "output_text" || part.type === "text")\n\t\t.map(part => part.text ?? "")',
   'part.type === "output_text" || part.type === "text")\n\t\t.map(cite)'],
  ["response = await fetchWithRetry({ url: request.url,", "response = await send(fetchWithRetry, { url: request.url,"],
]);
await build({
  entryPoints: [".build/request.entry.mjs"], outfile: "dist/siri-astra.js",
  bundle: true, platform: "browser", format: "iife", target: "es2022", minify: true,
  legalComments: "none", tsconfigRaw: { compilerOptions: { alwaysStrict: true } },
  banner: { js: "/*! Modified for Astra. See siri-llm/upstream/NOTICE.\n" + read("upstream/LICENSE").replaceAll("*/", "* /") + "*/" },
});
