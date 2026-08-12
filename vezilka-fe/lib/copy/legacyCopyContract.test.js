import { describe, expect, it } from "vitest";
import * as auth from "./auth";
import * as common from "./common";
import * as donations from "./donations";
import * as errors from "./errors";
import * as extension from "./extension";
import * as groups from "./groups";
import * as home from "./home";
import * as legal from "./legal";
import * as legalNotice from "./legal-notice";
import * as locale from "./locale";
import * as meta from "./meta";
import * as onboarding from "./onboarding";
import * as organizations from "./organizations";
import * as pages from "./pages";
import * as profile from "./profile";
import * as review from "./review";
import * as validation from "./validation";

const modules = {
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
};

const BOUNDARIES = [0, 1, 2, 10, 11, 21, 101];
const DEFAULT_ARGS = [2, 3, "пример"];

const specialScenarios = {
  "donations.dialectLabel": [
    [null],
    ["standard"],
    ["unknown"],
    ["tetovski"],
    ["not-a-real-code"],
  ],
  "review.reviewQuestionsFor": [
    ["audio"],
    ["audio", { includePii: true }],
    ["handwritten"],
    ["raw_text"],
    ["not-a-real-type"],
  ],
};

function parameterNames(fn) {
  const source = fn.toString();
  const match = source.match(/^(?:function\s*[^\(]*\(([^)]*)\)|\(?\s*([^=()]*)\s*\)?\s*=>)/);
  const raw = match?.[1] ?? match?.[2] ?? "";
  return raw
    .split(",")
    .map((part) => part.trim().replace(/\s*=.*$/, ""))
    .filter((part) => /^[A-Za-z_$][\w$]*$/.test(part));
}

function scenariosFor(fn, path) {
  if (specialScenarios[path]) return specialScenarios[path];

  const source = fn.toString();
  const names = parameterNames(fn);
  const comparedName = names.find((name) =>
    new RegExp(`\\b${name}\\s*===\\s*1\\b`).test(source),
  );
  if (!comparedName) return [DEFAULT_ARGS.slice(0, Math.max(fn.length, 1))];

  const boundaryIndex = names.indexOf(comparedName);
  return BOUNDARIES.map((boundary) => {
    const args = DEFAULT_ARGS.slice(0, Math.max(fn.length, boundaryIndex + 1));
    args[boundaryIndex] = boundary;
    return args;
  });
}

function capture(value, path) {
  if (typeof value === "function") {
    return {
      $function: scenariosFor(value, path).map((args) => ({
        args,
        result: capture(value(...args), `${path}.$result`),
      })),
    };
  }
  if (Array.isArray(value)) {
    return value.map((item, index) => capture(item, path ? `${path}.${index}` : String(index)));
  }
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [
        key,
        capture(item, path ? `${path}.${key}` : key),
      ]),
    );
  }
  return value;
}

describe("legacy Macedonian copy contract", () => {
  it("preserves every static leaf, collection, and copy helper output", () => {
    expect(capture(modules, "")).toMatchSnapshot();
  });
});
