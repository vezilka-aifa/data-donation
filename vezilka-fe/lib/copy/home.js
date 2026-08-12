// Home page copy. The "how to donate" section's paragraphs/closing are
// shared verbatim with /contribute and live in donations.js
// (contributeIntroCopy); only the home-specific strings are here.

export const homeCopy = {
  hero: {
    title:
      "Да го зачуваме македонскиот јазик - за нас, нашите деца и нашата иднина",
    subtitle:
      "Македонскиот јазик живее во книгите, ракописите, писмата, дијалектите и говорот на нашиот народ. Со Везилка, секој може да помогне тие богатства да станат достапни во дигиталниот свет.",
    ctaPrimary: "ДОНИРАЈ",
    ctaSecondary: "Дознај повеќе",
  },
  // Keys match STAT_TIERS in components/HomePage/HomePage.jsx (which in
  // turn mirror the BE /api/stats/home/ response shape).
  stats: {
    contributors: "Луѓе што донирале",
    digitized_pages: "Донирани страници текст",
    documents: "Донирани документи",
    audio_recordings: "Донирани гласовни снимки",
    words_read: "Прочитани зборови",
  },
  howTo: {
    title: "Како можете да донирате?",
  },
  finalCta: {
    title: "Секој збор е важен. Секоја донација е вредна.",
    body: "Стани дел од заедницата која го чува македонскиот јазик. Твојата донација ќе биде наследство за следните генерации.",
    button: "Приклучи се сега",
  },
};
