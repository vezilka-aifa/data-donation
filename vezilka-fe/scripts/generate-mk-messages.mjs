import { writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import * as auth from "../lib/copy/auth.js";
import * as common from "../lib/copy/common.js";
import * as donations from "../lib/copy/donations.js";
import * as errors from "../lib/copy/errors.js";
import * as extension from "../lib/copy/extension.js";
import * as groups from "../lib/copy/groups.js";
import * as home from "../lib/copy/home.js";
import * as legal from "../lib/copy/legal.js";
import * as legalNotice from "../lib/copy/legal-notice.js";
import * as locale from "../lib/copy/locale.js";
import * as meta from "../lib/copy/meta.js";
import * as onboarding from "../lib/copy/onboarding.js";
import * as organizations from "../lib/copy/organizations.js";
import * as pages from "../lib/copy/pages.js";
import * as profile from "../lib/copy/profile.js";
import * as review from "../lib/copy/review.js";
import * as validation from "../lib/copy/validation.js";
import { MK_FUNCTION_MESSAGES } from "../i18n/copy-function-specs.js";

const modules = [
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
];

function serialize(value, path) {
  if (typeof value === "function") {
    if (path === "dialectLabel" || path === "reviewQuestionsFor") {
      return `__DERIVED_FUNCTION__:${path}`;
    }
    const message = MK_FUNCTION_MESSAGES[path];
    if (!message) throw new Error(`Missing Macedonian function message: ${path}`);
    return message;
  }
  if (Array.isArray(value)) {
    return value.map((item, index) => serialize(item, `${path}.${index}`));
  }
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [key, serialize(item, `${path}.${key}`)]),
    );
  }
  return value;
}

const exportsByName = {};
for (const copyModule of modules) {
  for (const [name, value] of Object.entries(copyModule)) {
    if (Object.hasOwn(exportsByName, name)) {
      throw new Error(`Duplicate copy export: ${name}`);
    }
    exportsByName[name] = serialize(value, name);
  }
}

const outputPath = resolve(process.cwd(), "messages/mk.json");
await writeFile(outputPath, `${JSON.stringify({ copy: exportsByName }, null, 2)}\n`, "utf8");
