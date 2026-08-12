import "server-only";

import { getMessages, getTranslations } from "next-intl/server";
import { buildLocalizedCopy } from "./copy-core";

export async function getLocalizedCopy() {
  const messages = await getMessages();
  const translate = await getTranslations("copy");
  return buildLocalizedCopy(messages.copy, (key, values) => translate(key, values));
}
