import { describe, expect, it } from "vitest";
import { createTranslator } from "next-intl";
import messages from "../messages/mk.json";
import { buildLocalizedCopy } from "./copy-core";
import * as auth from "../lib/copy/auth";
import * as common from "../lib/copy/common";
import * as donations from "../lib/copy/donations";
import * as errors from "../lib/copy/errors";
import * as extension from "../lib/copy/extension";
import * as groups from "../lib/copy/groups";
import * as home from "../lib/copy/home";
import * as legal from "../lib/copy/legal";
import * as legalNotice from "../lib/copy/legal-notice";
import * as locale from "../lib/copy/locale";
import * as meta from "../lib/copy/meta";
import * as onboarding from "../lib/copy/onboarding";
import * as organizations from "../lib/copy/organizations";
import * as pages from "../lib/copy/pages";
import * as profile from "../lib/copy/profile";
import * as review from "../lib/copy/review";
import * as validation from "../lib/copy/validation";

const legacy = Object.assign(
  {},
  auth,
  common,
  donations,
  errors,
  extension,
  groups,
  home,
  legal,
  legalNotice,
  locale,
  meta,
  onboarding,
  organizations,
  pages,
  profile,
  review,
  validation,
);

const boundaries = [0, 1, 2, 10, 11, 21, 101, 1000];
const specialScenarios = {
  dialectLabel: [[null], ["standard"], ["unknown"], ["tetovski"], ["invalid"]],
  reviewQuestionsFor: [
    ["audio"],
    ["audio", { includePii: true }],
    ["handwritten"],
    ["raw_text", { includePii: true }],
    ["invalid"],
  ],
};

function parameterNames(fn) {
  const source = fn.toString();
  const match = source.match(/^(?:function\s*[^\(]*\(([^)]*)\)|\(?\s*([^=()]*)\s*\)?\s*=>)/);
  return (match?.[1] ?? match?.[2] ?? "")
    .split(",")
    .map((part) => part.trim().replace(/\s*=.*$/, ""))
    .filter((part) => /^[A-Za-z_$][\w$]*$/.test(part));
}

function scenariosFor(fn, path) {
  if (specialScenarios[path]) return specialScenarios[path];
  const names = parameterNames(fn);
  const source = fn.toString();
  const comparedName = names.find((name) =>
    new RegExp(`\\b${name}\\s*===\\s*1\\b`).test(source),
  );
  const defaults = [2, 3, "пример"];
  if (!comparedName) return [defaults.slice(0, Math.max(fn.length, 1))];
  const index = names.indexOf(comparedName);
  return boundaries.map((value) => {
    const args = defaults.slice(0, Math.max(fn.length, index + 1));
    args[index] = value;
    return args;
  });
}

function compare(legacyValue, localizedValue, path = "") {
  if (typeof legacyValue === "function") {
    expect(typeof localizedValue, path).toBe("function");
    for (const args of scenariosFor(legacyValue, path)) {
      expect(localizedValue(...args), `${path}(${JSON.stringify(args)})`).toEqual(
        legacyValue(...args),
      );
    }
    return;
  }
  if (Array.isArray(legacyValue)) {
    expect(Array.isArray(localizedValue), path).toBe(true);
    expect(localizedValue.length, path).toBe(legacyValue.length);
    legacyValue.forEach((item, index) =>
      compare(item, localizedValue[index], `${path}.${index}`));
    return;
  }
  if (legacyValue && typeof legacyValue === "object") {
    expect(Object.keys(localizedValue).sort(), path).toEqual(Object.keys(legacyValue).sort());
    for (const [key, item] of Object.entries(legacyValue)) {
      compare(item, localizedValue[key], path ? `${path}.${key}` : key);
    }
    return;
  }
  expect(localizedValue, path).toBe(legacyValue);
}

describe("Macedonian next-intl copy adapter", () => {
  it("preserves every legacy leaf and helper output exactly", () => {
    const translate = createTranslator({ locale: "mk", messages, namespace: "copy" });
    const localized = buildLocalizedCopy(
      messages.copy,
      (key, values) => translate(key, values),
    );
    compare(legacy, localized);
  });
});
