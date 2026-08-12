// SEO title/description per route, consumed by each page.js via
// buildPageMetadata (lib/seoMetadata.js). Donation routes reuse the
// card copy from donations.js so SERP/OG copy always matches the
// on-page header and card. Routes not yet listed still build their
// metadata inline - they move here as their copy migrates.

import { donationCopy } from "./donations";
import { extensionCopy } from "./extension";
import { privacyCopy, termsCopy } from "./legal";
import {
  aboutCopy,
  contactCopy,
  leaderboardCopy,
  partnersCopy,
} from "./pages";
import {
  checkYourEmailCopy,
  confirmEmailCopy,
  emailSetupCopy,
  forgotPasswordCopy,
  resetPasswordCopy,
} from "./auth";

export const pageMeta = {
  "/g/[id]": {
    title: "Група",
  },
  "/o/[id]": {
    title: "Организација",
  },
  "/u/[username]": {
    title: "Профил",
  },
  "/connect-extension": {
    title: extensionCopy.metaTitle,
    description: extensionCopy.metaDescription,
  },
  "/donate-text": {
    title: donationCopy.donateText.title,
    description: donationCopy.donateText.description,
  },
  "/donate-audio": {
    title: donationCopy.donateAudio.title,
    description: donationCopy.donateAudio.description,
  },
  "/check-text": {
    title: donationCopy.checkText.title,
    description: donationCopy.checkText.description,
  },
  "/ocr": {
    title: donationCopy.ocr.title,
    description: donationCopy.ocr.description,
  },
  "/donate-handwriting": {
    title: donationCopy.donateHandwriting.title,
    description: donationCopy.donateHandwriting.description,
  },
  "/contribute": {
    title: "Придонесете",
    description:
      "Седум начини да помогнете во зачувувањето на македонскиот јазик - донирајте текст, аудио снимки, ракописи или скенирани документи, или помогнете во нивната проверка.",
  },
  "/login": {
    title: "Најава",
    description:
      "Најавете се на Везилка за да продолжите да донирате и да ги следите вашите донации.",
  },
  "/register": {
    title: "Регистрација",
    description:
      "Создајте сметка на Везилка и станете дел од заедницата која го чува македонскиот јазик.",
  },
  "/forgot-password": {
    title: "Заборавена лозинка",
    description: forgotPasswordCopy.subtitle,
  },
  "/reset-password": {
    title: resetPasswordCopy.title,
    description: resetPasswordCopy.subtitle,
  },
  "/check-your-email": {
    title: checkYourEmailCopy.title,
    description: checkYourEmailCopy.subtitle,
  },
  "/confirm-email": {
    title: confirmEmailCopy.title,
    description:
      "Потврдете ја вашата е-пошта за да ја активирате сметката на Везилка.",
  },
  "/complete-signup": {
    title: emailSetupCopy.welcomeTitle,
    description: emailSetupCopy.welcomeIntro,
  },
  "/profile": {
    title: "Профил",
    description: "Вашите донации, поени и поставки на сметката.",
  },
  "/profile/add-email": {
    title: emailSetupCopy.settingsTitle,
    description: emailSetupCopy.settingsIntro,
  },
  "/about": {
    title: aboutCopy.title,
    description:
      "Везилка е заедничка иницијатива за зачувување на македонскиот јазик во дигиталната ера преку дигитализација на текстови, ракописи и аудио снимки.",
  },
  "/mission": {
    title: "Мисија",
    description:
      "Зошто Везилка постои - за зачувување на македонскиот јазик во дигиталната ера и негова достапност во современите јазични технологии.",
  },
  "/partners": {
    title: partnersCopy.title,
    description:
      "Институтите, универзитетите и организациите што соработуваат со Везилка во зачувувањето на македонскиот јазик.",
  },
  "/contact": {
    title: contactCopy.title,
    description:
      "Контактирајте го тимот на Везилка - прашања, предлози и партнерства за зачувувањето на македонскиот јазик.",
  },
  "/check-donations": {
    title: donationCopy.checkDonations.title,
    description:
      "Помагање во проверка на донирани содржини - заедничка модерација која ги дополнува админ-проверките.",
  },
  "/tutorial": {
    title: "Упатство",
    description:
      "Како да донирате текст, ракопис или аудио снимки на Везилка - чекор по чекор водич за нови корисници.",
  },
  "/terms": {
    title: termsCopy.title,
    description:
      "Услови за користење на платформата Везилка за донации на текст, ракопис и аудио снимки на македонски јазик.",
  },
  "/privacy": {
    title: "Политика на приватност",
    description:
      "Како Везилка ги собира, обработува и заштитува личните податоци на корисниците и донаторите.",
  },
  "/leaderboard": {
    title: leaderboardCopy.title,
    description:
      "Лидерска табла на најдобрите донатори на македонски јазик - донирајте за да се појавите.",
  },
};
