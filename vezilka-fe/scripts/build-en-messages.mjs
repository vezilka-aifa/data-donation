import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { parse } from "@formatjs/icu-messageformat-parser";
import { EN_FUNCTION_MESSAGES } from "../i18n/copy-function-specs.js";

const root = process.cwd();
const mk = JSON.parse(await readFile(resolve(root, "messages/mk.json"), "utf8"));
const overrides = JSON.parse(
  await readFile(resolve(root, "messages/en-overrides.json"), "utf8"),
);
const en = structuredClone(mk);

const sourceOverrides = overrides.source || {};
const pathOverrides = overrides.path || overrides;

function lookup(target, path) {
  return path.split(".").reduce((value, part) => value?.[part], target);
}

function setAtPath(target, path, value) {
  const parts = path.split(".");
  const leaf = parts.pop();
  let cursor = target;
  for (const part of parts) {
    if (!cursor || !Object.hasOwn(cursor, part)) throw new Error(`Unknown message path: ${path}`);
    cursor = cursor[part];
  }
  if (!Object.hasOwn(cursor, leaf)) throw new Error(`Unknown message path: ${path}`);
  cursor[leaf] = value;
}

function visitStrings(value, visitor, path = []) {
  if (Array.isArray(value)) {
    value.forEach((item, index) => visitStrings(item, visitor, [...path, index]));
    return;
  }
  if (value && typeof value === "object") {
    Object.entries(value).forEach(([key, item]) =>
      visitStrings(item, visitor, [...path, key]),
    );
    return;
  }
  if (typeof value === "string") visitor(value, path);
}

const knownSources = new Set();
visitStrings(mk.copy, (value) => knownSources.add(value));

for (const [source, translation] of Object.entries(sourceOverrides)) {
  if (typeof translation !== "string") {
    throw new Error(`English source override must be a string: ${source}`);
  }
  if (!knownSources.has(source)) {
    throw new Error(`English source override does not match Macedonian copy: ${source}`);
  }
}

visitStrings(mk.copy, (source, path) => {
  if (Object.hasOwn(sourceOverrides, source)) {
    setAtPath(en.copy, path.join("."), sourceOverrides[source]);
  }
});

for (const [path, message] of Object.entries(EN_FUNCTION_MESSAGES)) {
  setAtPath(en.copy, path, message);
}

for (const [path, value] of Object.entries(pathOverrides)) {
  if (typeof value !== "string") throw new Error(`English override must be a string: ${path}`);
  if (value.includes("—")) throw new Error(`English override contains an em dash: ${path}`);
  const source = lookup(mk.copy, path);
  if (typeof source !== "string") throw new Error(`Override does not target a string: ${path}`);
  setAtPath(en.copy, path, value);
}

const missing = [];
visitStrings(en.copy, (value, path) => {
  const messagePath = path.join(".");
  if (value.includes("—")) throw new Error(`English message contains an em dash: ${messagePath}`);
  if (/[А-Яа-яЀ-ӿ]/u.test(value)) missing.push(messagePath);
  try {
    parse(value);
  } catch (error) {
    throw new Error(`Invalid ICU message at ${messagePath}: ${error.message}`);
  }
});

if (missing.length > 0) {
  process.stdout.write(`Missing English translations (${missing.length}):\n${missing.join("\n")}\n`);
  if (process.env.ALLOW_INCOMPLETE !== "true") {
    throw new Error("English catalog is incomplete");
  }
}

await writeFile(
  resolve(root, "messages/en.json"),
  `${JSON.stringify(en, null, 2)}\n`,
  "utf8",
);
