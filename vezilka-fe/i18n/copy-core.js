import { COPY_FUNCTION_SPECS } from "./copy-function-specs";

function clone(value) {
  if (Array.isArray(value)) return value.map(clone);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [key, clone(item)]),
    );
  }
  return value;
}

function setAtPath(target, path, value) {
  const parts = path.split(".");
  const leaf = parts.pop();
  let cursor = target;
  for (const part of parts) {
    cursor = cursor[part];
    if (!cursor) throw new Error(`Missing copy function parent: ${path}`);
  }
  cursor[leaf] = value;
}

export function buildLocalizedCopy(rawCopy, translate) {
  const copy = clone(rawCopy);

  for (const [path, invoke] of Object.entries(COPY_FUNCTION_SPECS)) {
    setAtPath(copy, path, (...values) =>
      invoke((variables) => translate(path, variables), values));
  }

  copy.dialectLabel = (code) => {
    if (!code) return copy.dialectCopy.empty;
    if (code === "standard") return copy.dialectCopy.standard;
    for (const group of copy.DIALECT_GROUPS) {
      const option = group.options.find((item) => item.value === code);
      if (option) return option.label;
    }
    return copy.dialectCopy.empty;
  };

  copy.reviewQuestionsFor = (type, { includePii = false } = {}) => {
    const questions = [
      ...copy.reviewCopy.questions.common,
      ...(copy.reviewCopy.questions[type] || []),
    ];
    if (includePii) {
      questions.push(...(copy.reviewCopy.informationalQuestions[type] || []));
    }
    return questions;
  };

  return copy;
}
