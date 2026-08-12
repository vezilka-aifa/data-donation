/**
 * Render React Email components to static HTML and write them into the Django
 * templates directory at vezilka-be/authorization/templates/authorization/emails.
 *
 * The HTML embeds Django template tags (e.g. `{{ confirm_url }}`) via
 * sentinel placeholders that React renders verbatim. Django's standard
 * template engine substitutes them at runtime when the backend sends the email.
 *
 * Usage: `npm run render-emails`
 */

import React from "react";
import { render } from "@react-email/render";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import ConfirmEmail from "./ConfirmEmail.jsx";
import PasswordReset from "./PasswordReset.jsx";
import WelcomeWithCancel from "./WelcomeWithCancel.jsx";

const __dirname = dirname(fileURLToPath(import.meta.url));
const OUT_DIR = resolve(
  __dirname,
  "../../vezilka-be/authorization/templates/authorization/emails"
);

// Sentinels are unlikely to appear in real content; we render React with these
// strings, then post-process the HTML to replace them with Django template
// tags. This is the cleanest way to embed `{{ var }}` and `{% if x %}` into
// HTML produced by React (which would otherwise escape the braces).
const SENTINELS = {
  FIRST_NAME: "__FIRST_NAME_VALUE__",
  // Conditional wrapping for the optional first-name greeting. We wrap the
  // " {{ first_name }}" segment in a Django {% if first_name %}...{% endif %}
  // by rendering with a sentinel-bracketed value the post-processor knows.
  CONFIRM_URL: "__CONFIRM_URL_VALUE__",
  RESET_URL: "__RESET_URL_VALUE__",
  CANCEL_URL: "__CANCEL_URL_VALUE__",
};

function applyDjangoTags(html, replacements) {
  let result = html;
  for (const [sentinel, djangoTag] of Object.entries(replacements)) {
    result = result.split(sentinel).join(djangoTag);
  }
  return result;
}

/**
 * The first-name greeting is optional - the plaintext template uses
 * `{% if first_name %} {{ first_name }}{% endif %}`. We can't render
 * conditional Django tags directly from React, so we render with the sentinel
 * value and post-process to wrap it in the conditional.
 *
 * The React component renders `Здраво{firstName ? ` ${firstName}` : ""}!`.
 * We pass the sentinel as firstName and post-process the resulting
 * ` __FIRST_NAME_VALUE__` substring (note the leading space) into
 * `{% if first_name %} {{ first_name }}{% endif %}`.
 */
const FIRST_NAME_SENTINEL_WITH_SPACE = " " + SENTINELS.FIRST_NAME;
const FIRST_NAME_DJANGO_BLOCK =
  "{% if first_name %} {{ first_name }}{% endif %}";

async function renderToFile(componentJsx, outName) {
  const html = await render(componentJsx, { pretty: true });
  let processed = html
    .split(FIRST_NAME_SENTINEL_WITH_SPACE)
    .join(FIRST_NAME_DJANGO_BLOCK);
  processed = applyDjangoTags(processed, {
    [SENTINELS.CONFIRM_URL]: "{{ confirm_url }}",
    [SENTINELS.RESET_URL]: "{{ reset_url }}",
    [SENTINELS.CANCEL_URL]: "{{ cancel_url }}",
  });

  // Default Django autoescape (ON) is correct for HTML emails: it escapes
  // any user-controlled values like first_name, and `&` becoming `&amp;` in
  // href attributes is correct HTML - browsers decode it back when the link
  // is followed. Do NOT wrap the whole template in {% autoescape off %} or
  // user-controlled strings render raw and become an XSS vector.
  const outPath = resolve(OUT_DIR, outName);
  await mkdir(dirname(outPath), { recursive: true });
  await writeFile(outPath, processed + "\n", "utf8");
  return outPath;
}

async function main() {
  const written = [];
  written.push(
    await renderToFile(
      <ConfirmEmail
        firstName={SENTINELS.FIRST_NAME}
        confirmUrl={SENTINELS.CONFIRM_URL}
      />,
      "confirm_email_body.html"
    )
  );
  written.push(
    await renderToFile(
      <PasswordReset
        firstName={SENTINELS.FIRST_NAME}
        resetUrl={SENTINELS.RESET_URL}
      />,
      "password_reset_body.html"
    )
  );
  written.push(
    await renderToFile(
      <WelcomeWithCancel
        firstName={SENTINELS.FIRST_NAME}
        cancelUrl={SENTINELS.CANCEL_URL}
      />,
      "welcome_with_cancel_body.html"
    )
  );

  for (const path of written) {
    console.log(`wrote ${path}`);
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
