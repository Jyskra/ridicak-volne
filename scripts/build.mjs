import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { prepareCatalogue } from "../web/assets/model.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const input = join(root, "web");
const output = join(root, "dist");
const paths = [
  "index.html",
  "assets/app.css",
  "assets/atkinson-hyperlegible-next.ttf",
  "assets/atkinson-OFL.txt",
  "assets/app.mjs",
  "assets/explanations.mjs",
  "assets/model.mjs",
  "assets/releases.mjs",
  "data/practice.json",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "manifest.webmanifest",
  "_headers",
];

const files = await Promise.all(paths.map((path) => readFile(join(input, path))));
const practice = JSON.parse(files[paths.indexOf("data/practice.json")]);
const cataloguePath = "data/catalogue.json";
const catalogueFile = await readFile(join(input, cataloguePath)).catch((error) => {
  if (error.code === "ENOENT") return Buffer.from("null");
  throw error;
});
const dataset = prepareCatalogue(practice, JSON.parse(catalogueFile));
paths.push(cataloguePath);
files.push(catalogueFile);
const images = new Map();
const offlineImages = new Set();
for (const question of dataset.questions) {
  for (const { image } of [question, ...question.choices]) {
    if (!image) continue;
    images.set(image.src.slice(2), image.sha256);
    if (question.groups.includes("B")) offlineImages.add(image.src.slice(2));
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
const lazyMedia = [...images.keys()].filter((path) => !offlineImages.has(path));
const lazyPaths = new Set(lazyMedia);
const cachedPaths = publishedPaths.filter((path) => path !== "_headers" && !lazyPaths.has(path))
  .map((path) => "./" + path);
const worker = template
  .replace("__BUILD_HASH__", version)
  .replace("__BUILD_FILES__", JSON.stringify(["./", ...cachedPaths]))
  .replace("__BUILD_MEDIA__", JSON.stringify(lazyMedia.map((path) => "./" + path)));
await writeFile(join(output, "sw.js"), worker);
const { catalogue, regular, video } = dataset.questionCounts;
console.log(`Built ${version} with ${catalogue} catalogue entries (${regular} regular, ${video} video exercises) in dist`);
