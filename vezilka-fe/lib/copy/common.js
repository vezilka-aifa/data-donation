// Site-chrome copy: navbar, footer, bug-report widget, and strings that
// repeat across surfaces. Part of the lib/copy/ map - see donations.js
// for the conventions (strings only, no "use client", server-safe).
//
// NOT in scope here: emails/ - the React-Email templates render through
// a separate pipeline (`npm run render-emails`) and keep their copy
// inline by design.

export const siteCopy = {
  name: "Везилка",
  logoAlt: "Везилка лого",
  // Root metadata (app/layout.js). Per-page titles slot into the
  // template; pages without their own metadata fall back to these.
  defaultTitle: "Везилка - Зачувување на македонскиот јазик",
  titleTemplate: "%s - Везилка",
  description:
    "Помогнете да го зачуваме македонскиот јазик за идните генерации преку дигитализација на текстови, ракописи и аудио снимки.",
};

// Generic UI-primitive strings (components/ui/).
export const uiCopy = {
  dropdownPlaceholder: "Изберете…",
};

// Municipality display copy is shared by onboarding and profile settings.
// Municipality names themselves are backend wire values and stay in
// lib/municipalities.js; only this synthetic option is translated.
export const municipalityCopy = {
  outsideMacedonia: "Живеам надвор од Македонија",
};

export const paginationCopy = {
  prev: "Претходна",
  next: "Следна",
  pageOf: (page, total) => `Страница ${page} од ${total}`,
};

export const navCopy = {
  // Order is the rendered navbar order (desktop and mobile).
  items: [
    { label: "Дома", path: "/" },
    { label: "Донирај", path: "/contribute" },
    { label: "Ранг листа", path: "/leaderboard" },
    { label: "Упатство", path: "/tutorial" },
    { label: "За нас", path: "/about" },
    { label: "Контакт", path: "/contact" },
  ],
  profile: "Профил",
  logout: "Одјави се",
  login: "Најави се",
  register: "Регистрирај се",
  openMenu: "Отвори мени",
  closeMenu: "Затвори мени",
};

export const footerCopy = {
  tagline:
    "Заедно го градиме најголемиот дигитален архив на македонскиот јазик.",
  platform: {
    heading: "Платформа",
    links: [
      { label: "Цел", path: "/mission" },
      { label: "Донирај", path: "/contribute" },
      { label: "Ранг листа", path: "/leaderboard" },
    ],
  },
  information: {
    heading: "Информации",
    links: [
      { label: "За нас", path: "/about" },
      { label: "Партнери", path: "/partners" },
      { label: "Контакт", path: "/contact" },
    ],
  },
  legal: {
    heading: "Правни страници",
    links: [
      { label: "Услови за користење", path: "/terms" },
      { label: "Политика за приватност", path: "/privacy" },
    ],
  },
  // Funding / programme logos rendered as a centered, fixed-height row
  // below the footer columns, following the Везилка lockup. Black variants
  // for the light footer background; order is fixed. width/height are the
  // intrinsic pixel sizes so next/image keeps each logo's aspect ratio
  // while the CSS pins them all to one height.
  funders: [
    { src: "/images/ai_factories_black.png", alt: "AI Factories", width: 1254, height: 1254 },
    { src: "/images/eurohpc_black.png", alt: "EuroHPC", width: 1600, height: 696 },
    { src: "/images/eu_cofunded_black.png", alt: "Co-funded by the European Union", width: 2172, height: 724 },
  ],
  // EU / EuroHPC funding disclaimer shown under the funder logos.
  fundingNotice:
    "Кофинансирано од Европската Унија. Изразените ставови и мислења се само на авторот(ите) и не мора да ги одразуваат ставовите на Европската Унија или на EuroHPC. Ниту Европската Унија ниту EuroHPC не можат да се сметаат за одговорни за нив.",
  // Year is hard-coded on purpose - see the #177 comment in footer.jsx.
  copyright:
    "© 2026 Везилка · Факултет за информатички науки и компјутерско инженерство · Универзитет „Св. Кирил и Методиј“ во Скопје",
};

export const bugReportCopy = {
  fab: "Пријави грешка",
  heading: "Пријави грешка или дај предлог",
  close: "Затвори",
  nameLabel: "Име и презиме",
  namePlaceholder: "Име и презиме",
  emailLabel: "Е-пошта",
  emailPlaceholder: "user@example.com",
  messageLabel: "Опис",
  messagePlaceholder: "Што се случи? / Што предлагате?",
  submit: "Испрати",
  submitting: "Се испраќа...",
  footnote: "Пораката ќе пристигне до тимот на Везилка.",
  successTitle: "Ви благодариме!",
  successBody: "Пораката е примена. Ќе ѝ посветиме внимание.",
  errorRateLimit: "Премногу обиди. Обидете се повторно подоцна.",
  errorGeneric: "Грешка. Обидете се повторно.",
  errorNetwork: "Мрежна грешка.",
};
