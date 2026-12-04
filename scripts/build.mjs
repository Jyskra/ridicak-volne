import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { validateDataset } from "../web/assets/model.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const input = join(root, "web");
const output = join(root, "dist");
const paths = [
  "index.html",
  "assets/app.css",
  "assets/app.mjs",
  "assets/model.mjs",
  "assets/releases.mjs",
  "data/practice.json",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "manifest.webmanifest",
  "_headers",
];

const files = await Promise.all(paths.map((path) => readFile(join(input, path))));
const dataset = validateDataset(JSON.parse(files[paths.indexOf("data/practice.json")]));
const images = new Map();
for (const question of dataset.questions) {
  for (const { image } of [question, ...question.choices]) {
    if (image) images.set(image.src.slice(2), image.sha256);
  }
}
for (const [path, expectedHash] of images) {
  const file = await readFile(join(input, path));
  if (createHash("sha256").update(file).digest("hex") !== expectedHash) {
    throw new Error(`Question image has changed: ${path}`);
  }
  paths.push(path);
  files.push(file);
}
const template = await readFile(join(input, "sw.template.js"), "utf8");
const hash = createHash("sha256");
for (const file of files) hash.update(file);
hash.update(template);
const version = hash.digest("hex").slice(0, 16);
const releasePath = `releases/${version}`;
const publishedPaths = paths.map((path) =>
  path.startsWith("assets/") || path.startsWith("data/") ? `${releasePath}/${path}` : path,
);
const index = paths.indexOf("index.html");
files[index] = Buffer.from(files[index].toString("utf8").replaceAll("./assets/", `./${releasePath}/assets/`));

for (const [index, path] of publishedPaths.entries()) {
  const target = join(output, path);
  await mkdir(dirname(target), { recursive: true });
  await writeFile(target, files[index]);
}
const cachedPaths = publishedPaths.filter((path) => path !== "_headers").map((path) => "./" + path);
const worker = template
  .replace("__BUILD_HASH__", version)
  .replace("__BUILD_FILES__", JSON.stringify(["./", ...cachedPaths]));
await writeFile(join(output, "sw.js"), worker);
console.log(`Built ${version} with ${dataset.questions.length} verified preview questions in dist`);
