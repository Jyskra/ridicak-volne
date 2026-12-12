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
  "assets/signs.css",
  "assets/signs.mjs",
  "assets/sign-study.mjs",
  "assets/sign-quiz.mjs",
  "assets/sign-scenes.mjs",
  "data/signs.json",
  "assets/atkinson-hyperlegible-next.ttf",
  "assets/atkinson-OFL.txt",
  "assets/app.mjs",
  "assets/availability.mjs",
  "assets/icons.mjs",
  "assets/drive.svg",
  "assets/sign-road.svg",
  "icons/logo.svg",
  "assets/exam.mjs",
  "assets/storage.mjs",
  "assets/study.mjs",
  "assets/views.mjs",
  "assets/plus-jakarta-sans-latin-ext-wght-normal.woff2",
  "assets/plus-jakarta-sans-latin-wght-normal.woff2",
  "assets/jakarta-OFL.txt",
  "assets/lucide-license.txt",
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
const catalogue = JSON.parse(catalogueFile);
const dataset = prepareCatalogue(practice, catalogue);
if (!catalogue) throw new Error("Missing public catalogue");
const canonical = (_, value) =>
  value && typeof value === "object" && !Array.isArray(value)
    ? Object.fromEntries(
        Object.keys(value)
          .sort()
          .map((key) => [key, value[key]]),
      )
    : value;
const digest = createHash("sha256").update(JSON.stringify(catalogue.questions, canonical)).digest("hex");
if (catalogue.version !== `catalogue-${catalogue.officialRelease}-${digest.slice(0, 16)}`) {
  throw new Error("Catalogue version does not match contents");
}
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
const signs = JSON.parse(files[paths.indexOf("data/signs.json")]);
for (const sign of signs.cards) {
  for (const art of sign.art) {
    if (!/^signs\/[A-Z]+\d+[a-z]?(?:-\d+)?\.webp$/.test(art.path)) throw new Error("Invalid sign asset");
    const path = "data/" + art.path;
    const file = await readFile(join(input, path));
    if (createHash("sha256").update(file).digest("hex") !== art.sha256) throw new Error(path);
    paths.push(path);
    files.push(file);
  }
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
const cachedPaths = publishedPaths
  .filter((path) => path !== "_headers" && !lazyPaths.has(path))
  .map((path) => "./" + path);
const integrity = Object.fromEntries(
  publishedPaths
    .map((path, i) => ["./" + path, "sha256-" + createHash("sha256").update(files[i]).digest("base64")])
    .filter(([path]) => !path.startsWith("./media/")),
);
integrity["./"] = integrity["./index.html"];
const worker = template
  .replace("__BUILD_INTEGRITY__", JSON.stringify(integrity))
  .replace("__BUILD_HASH__", version)
  .replace("__BUILD_FILES__", JSON.stringify(["./", ...cachedPaths]))
  .replace("__BUILD_MEDIA__", JSON.stringify(lazyMedia.map((path) => "./" + path)));
await writeFile(join(output, "sw.js"), worker);
const { catalogue: total, regular, video } = dataset.questionCounts;
console.log(`Built ${version} with ${total} catalogue entries (${regular} regular, ${video} video exercises) in dist`);
