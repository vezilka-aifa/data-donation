import {
  INFORMATIONAL_REVIEW_QUESTION_IDS,
  REVIEW_QUESTION_IDS,
} from "../contracts/review-questions";

const REVIEW_QUESTION_LABELS = {
  common: {
    macedonian: "Дали содржината е на македонски јазик?",
    contains_nsfw: "Дали оваа донација содржи навредлива или непримерна содржина?",
  },
  audio: {
    matches_text: "Дали снимката одговара на текстот?",
    good_quality: "Дали квалитетот на снимката е добар (јасна и разбирлива)?",
  },
  handwritten: {
    matches_source: "Дали внесениот текст одговара на ракописот/изворот?",
    legible: "Дали сликата е читлива и јасна?",
  },
  raw_text: {
    legible: "Дали документот е читлив?",
    genuine: "Дали е вистински текстуален документ (не спам/неважечко)?",
  },
};

const INFORMATIONAL_REVIEW_QUESTION_LABELS = {
  raw_text: {
    contains_personal_data: "Дали текстот содржи лични податоци? (пр. матичен број)",
  },
};

function questionsWithLabels(idsByType, labelsByType, type) {
  return idsByType[type].map((id) => ({ id, label: labelsByType[type][id] }));
}

// Copy for the community donation-review flow (/check-donations). Strings only,
// server-safe (no "use client").

export const reviewCopy = {
  title: "Провери донации",
  intro:
    "Помогни да ги провериме донациите на заедницата. За секоја проверка добиваш 35% од поените на донацијата.",

  // Anonymous gate.
  authRequired:
    "Проверката на донации е достапна само за најавени корисници. Најави се или регистрирај се за да започнеш.",
  login: "Најава",
  register: "Регистрација",

  // Type picker.
  pickType: "Што сакаш да провериш?",
  types: {
    audio: "Аудио",
    handwritten: "Ракописи",
    raw_text: "Текст",
  },

  loading: "Се вчитува…",
  noMore: "Нема повеќе донации за проверка во моментов. Се гледаме наскоро!",
  mediaLoading: "Се вчитува содржината…",

  sourceHeading: "Текст",
  donorAudioHeading: "Снимка",
  donorTextHeading: "Внесен текст",
  imagesHeading: "Ракопис",
  imageItem: (n) => `Ракопис ${n}`,
  filesHeading: "Документ",
  sourceFileHeading: "Изворен текст",
  // One document per review. Donor filenames are anonymized (privacy) - show
  // the extension only.
  documentName: (ext) => `Документ${ext || ""}`,
  openFile: "Отвори",
  openInNewTab: "Отвори во нов таб",
  previewUnavailable: "Прегледот не е достапен за овој формат.",
  previewMobilePdf: "Прегледот на PDF не е достапен на телефон.",

  questionsHeading: "Прашања",
  yes: "Да",
  no: "Не",
  submit: "Испрати оценка",
  submitting: "Се испраќа…",
  answerAll: "Одговори на сите прашања.",
  prospectivePoints: (n) => `+${n} поени за проверка`,
  thanks: "Благодариме! Оценката е зачувана.",
  // Shown when the donation was already decided by other reviewers before this
  // review landed - the reviewer still keeps their points.
  thanksAlreadyDecided:
    "Оваа донација веќе беше оценета од заедницата, но твоите поени се зачувани. Благодариме!",

  // Shown (non-intrusive note) telling the reviewer whether the donation was
  // made by an anonymous or a registered user. Identity is never exposed.
  donorAnonymous: "Донацијата е направена од анонимен корисник.",
  donorRegistered: "Донацијата е направена од регистриран корисник.",

  // Shown inline when the reviewer hits the review rate limit (429).
  rateLimited:
    "Го достигнавте лимитот за прегледување на донации. Направете кратка пауза и продолжете подоцна. Ви благодариме за придонесот!",

  // Yes/no questions. `common` apply to every type; the per-type list is
  // appended. The decision is derived from these answers (no separate vote).
  // SYNC INVARIANT: these ids must match the backend source of truth in
  // donations/review_questions.py (REVIEW_QUESTIONS) - labels live only here.
  questions: {
    common: questionsWithLabels(REVIEW_QUESTION_IDS, REVIEW_QUESTION_LABELS, "common"),
    audio: questionsWithLabels(REVIEW_QUESTION_IDS, REVIEW_QUESTION_LABELS, "audio"),
    handwritten: questionsWithLabels(REVIEW_QUESTION_IDS, REVIEW_QUESTION_LABELS, "handwritten"),
    raw_text: questionsWithLabels(REVIEW_QUESTION_IDS, REVIEW_QUESTION_LABELS, "raw_text"),
  },

  // Informational questions: collected + stored but NOT scored (they don't
  // affect accept/reject). Appended only when the review payload says to
  // (collect_pii_question), so older donations are never asked. SYNC INVARIANT:
  // these ids must match the backend INFORMATIONAL_QUESTIONS in
  // donations/review_questions.py.
  informationalQuestions: {
    raw_text: questionsWithLabels(
      INFORMATIONAL_REVIEW_QUESTION_IDS,
      INFORMATIONAL_REVIEW_QUESTION_LABELS,
      "raw_text",
    ),
  },
};

export function reviewQuestionsFor(type, { includePii = false } = {}) {
  const questions = [
    ...reviewCopy.questions.common,
    ...(reviewCopy.questions[type] || []),
  ];
  if (includePii) {
    questions.push(...(reviewCopy.informationalQuestions[type] || []));
  }
  return questions;
}
