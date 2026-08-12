import { DIALECT_GROUP_DATA } from "../contracts/dialects";

// Central copy for the donation flows. Each entry's title/description is
// THE single source of truth: the cards on / and /contribute AND the
// matching donation page's <DonationPageHeader> render the same entry,
// so the two surfaces cannot drift (product requirement: strictly
// identical). Strings only - icons, images, and paths compose in
// lib/donation-cards.js.
//
// No "use client" here or in any lib/copy/ module: server page.js files
// import these for their `metadata` exports.

export const donationCopy = {
  donateText: {
    title: "Донирај текст",
    description:
      "Прикачи сопствен авторски текст во кој било формат: PDF, Word или фотографии. Ние ги преземаме и ги вклучуваме во корпусот.",
    cta: "Започни",
  },
  donateAudio: {
    title: "Донирај глас",
    description:
      "Прочитај краток македонски текст на глас. Твојата снимка помага технологијата подобро да го разбира нашиот говор.",
    cta: "Започни",
  },
  checkText: {
    title: "Провери текст",
    description:
      "Помогни да ги провериме и по потреба коригираме текстовите од нашиот корпус.",
    cta: "Започни",
  },
  ocr: {
    title: "Донирај и провери текст",
    description:
      "Прикачи скениран документ. Системот ќе го прочита текстот, а ти само ќе ги поправиш грешките и ќе го преземеш како дигитален PDF.",
    cta: "Започни",
  },
  donateHandwriting: {
    title: "Донирај ракопис",
    description:
      "Помогни старите писма, белешки и ракописни документи да станат читливи, пребарливи и зачувани за идните генерации.",
    cta: "Започни",
  },
  contactIdea: {
    title: "Имате друга идеја како да помогнете?",
    description:
      "Имаш поинаква идеја или предлог за донација? Контактирај нѐ и ќе најдеме заедничко решение.",
    cta: "Контактирај нѐ",
  },
  checkDonations: {
    title: "Проверете донирани содржини",
    description: "Помогни да ги провериме донациите на заедницата.",
    cta: "Дознај повеќе",
  },
};

// Micro-copy shared across the donation flows themselves.
export const donationFlowCopy = {
  showVideoTutorial: "Прикажи видео упатство",
  videoTutorialTitles: {
    donateAudio: "Видео упатство - аудио донација",
    donateHandwriting: "Видео упатство - ракописна донација",
    donateText: "Видео упатство - текстуална донација",
    ocr: "Видео упатство - скенирање документи",
  },
  useOurText: "Користи наш текст",
  useOwnText: "Користи сопствен текст",
  submitSuccess: "Донацијата е успешно испратена. Ви благодариме!",
  submitFailed: "Поднесувањето не успеа. Обидете се повторно.",
  // Shown as a persistent card (not a toast) when an anonymous donor hits the
  // daily cap. The cap is per-network, so a shared connection may share it.
  anonLimit: {
    title: "Достигнат дневен лимит за анонимни донации",
    body:
      "Како анонимен корисник може да донирате најмногу двапати на ден. " +
      "Регистрирајте се за да продолжите да донирате без ограничување. " +
      "Напомена: лимитот се брои по мрежа, па ако споделувате интернет " +
      "конекција, лимитот може да биде заеднички.",
    register: "Регистрација",
    login: "Најава",
    close: "Затвори",
  },
  // Macedonian plural for "file(s)" / "page(s)" / "image(s)".
  fileWord: (n) => (n === 1 ? "датотека" : "датотеки"),
  pageWord: (n) => (n === 1 ? "страница" : "страници"),
};

// ReadingTextCard (components/RenderText) - the "read this text" card
// shared by the audio and handwriting flows.
export const readingTextCopy = {
  heading: "Прочитајте го овој текст",
  handwritingHeading: "Напишете го овој текст.",
  thanks: "Ви благодариме за одвоеното време.",
  loading: "Се вчитува...",
  empty: "Текстот ќе се појави овде.",
  pointsNote: (points) =>
    `Со донирање на овој текст ќе добиете ${points} поени.`,
  bookExcerpt: (book) => `Овој текст е исечок од „${book}“.`,
  wordCount: (n) => `${n} зборови`,
  // Repurposed as aria-labels: the controls now render zoom-out / zoom-in
  // icons instead of text (see RenderControls / ProvideText).
  decreaseFont: "Намали фонт",
  increaseFont: "Зголеми фонт",
  copy: "Копирај",
  changeText: "Промени текст",
};

// AudioRecorder + waveform.
export const audioRecorderCopy = {
  heading: "Сними аудио",
  speakClearly: "Ве молиме да зборувате чисто и природно.",
  // Phone-only hint shown in the sticky bottom bar (idle), above speakClearly.
  startHint: "За да започнете со снимање, притиснете „Започни“.",
  recording: "Се снима...",
  ready: "Спремно",
  preparing: "Се подготвува…",
  errors: {
    micDenied:
      "Пристапот до микрофонот е одбиен. Дозволете пристап и обидете се повторно.",
    noMic: "Не е пронајден микрофон.",
    recordUnsupported: "Снимањето не е поддржано на овој прелистувач.",
  },
  start: "Започни",
  stop: "Стоп",
  reset: "Ресетирај",
  playbackPlaceholder: "Вашето аудио ќе биде достапно тука.",
  submit: "Испрати аудио",
  submitting: "Се испраќа…",
  waveformIdle: "Тука ќе може да го следите вашиот тон.",
  waveformWaiting: "Се уште нема снимка",
};

// Self-text mode (ProvideTextGate / ProvideTextFile), shared by the
// audio and handwriting flows.
export const provideTextCopy = {
  heading: "Внесете го вашиот текст",
  subheading: "Изберете како сакате да го споделите текстот.",
  modeQuestion: "Како сакате да го споделите текстот?",
  writeMode: "Напиши",
  uploadMode: "Прикачи",
  changeMode: "Промени начин",
  writeHeading: "Внесете го вашиот текст овде.",
  writeHint: "Напишете го текстот кој сакате да го донирате.",
  textareaPlaceholder: "Внесете текст овде...",
  fileHeading: "Прикачи документ со текстот",
  fileHint: "PDF со текстуален слој или скенирана слика на оригиналот.",
  remove: "Отстрани",
  formats:
    "Прифатени формати: Документ (PDF) или слика (JPG, PNG). Најмногу 50 MB.",
};

// Handwriting image upload (DonateHandwriting/FileUpload).
export const handwritingUploadCopy = {
  noImagesAlert: "Ве молиме прикачете барем една слика пред да поднесете.",
  heading: "Прикачи слика од ракопис",
  remove: "Отстрани",
  removeFile: (name) => `Отстрани ${name}`,
  send: "Испрати",
  sending: "Се испраќа…",
  selectedImages: "Избрани слики:",
  formats: "Прифатени формати: Слика (JPG, PNG)",
  chooseFile: "Одбери датотека",
  noFileChosen: "Немате одбрано датотека",
  filesSelected: (n) => `${n} датотеки`,
};

// Raw-text donation page internals (components/DonateText/DonateText.jsx).
export const donateTextCopy = {
  unsupportedFormat: (list) => `Неподдржан формат: ${list}`,
  tooManyFiles: (max) => `Можете да приложите најмногу ${max} датотеки.`,
  totalTooBig: (limit) =>
    `Вкупната големина не може да биде поголема од ${limit}.`,
  received: "Донацијата е примена. Благодариме!",
  sent: "Донацијата е испратена.",
  sentSummary: (n, fileWord) =>
    `Прикачени се ${n} ${fileWord}. Ќе ги прегледаме и ќе ги додадеме во корпусот.`,
  earnedPoints: (n) => `Заработивте ${n} поени за оваа донација.`,
  donateMore: "Донирај уште",
  uploading: "Се прикачува...",
  slowUploadNote:
    "Големи донации преку бавна врска можат да траат неколку минути.",
  dropHint: "Прикачи датотека(и)",
  acceptedFormats: "PDF, JPG, PNG, TIFF и DOC/DOCX",
  formats: (list) => `Прифатени формати: ${list}.`,
  limits: (maxCount, maxSize) =>
    `Наеднаш може да се прикачат најмногу ${maxCount} датотеки со вкупна големина до ${maxSize}.`,
  pointsNote: "Најавените корисници добиваат 10 поени за секоја страница текст.",
  submit: "Испрати донација",
  submitting: "Се испраќа…",
  removeFile: (name) => `Отстрани ${name}`,
};

// Shared OCR-editor surface copy (OCRViewer, SVGOverlay, CheckScanned
// editor). One vocabulary for both the /ocr and /check-text editors.
export const editorCopy = {
  ocrEditor: "Режим за корекција",
  originalDocument: "Оригинален документ",
  preview: "Преглед",
  edit: "Уреди",
  remove: "Избриши",
  add: "＋ Додај",
  editModeBadge: "Режим на уредување",
  previewModeBadge: "Режим на преглед",
  editingBadge: "Уредување",
  viewOnlyBadge: "Само преглед",
  editText: "Уреди текст",
  cancel: "Откажи",
  save: "Зачувај",
  // Word only - the editors render the arrow themselves and hide this
  // label on phones (arrow-only pagination).
  prev: "Претходна",
  next: "Следна",
  pageLabel: "Страница",
  pageOf: (current, total) => `Страница ${current} од ${total}`,
  ofTotal: (total) => `од ${total}`,
  preparingPreview: "Се подготвува преглед на документот…",
  noFile: "Нема прикачено датотека.",
  loadingPage: "Се вчитува страницата…",
  wordGone: "Зборот веќе не постои; промените не се зачувани.",
  // Touch-only "add box" flow (coarse pointers). The desktop drag-to-draw
  // path has no on-screen controls, so these are mobile-only strings.
  tapToAddHint: "Допрете за да поставите ново поле.",
  moveBox: "Помести",
  resizeBox: "Промени големина",
  confirmBox: "Потврди и внеси текст",
  // View picker (the „Избери преглед" button + dialog), shared by both editors.
  viewPicker: {
    button: "Избери преглед",
    heading: "Избери преглед",
    description:
      "Изберете како да го прегледувате и уредувате документот.",
    close: "Затвори",
    views: {
      document: {
        title: "Документ",
        description: "Оригиналниот документ што го прикачивте, без обележувања.",
      },
      boxes: {
        title: "Полиња за корекција",
        description:
          "Уредувајте го препознаениот текст во полиња врз документот; можете да додавате и бришете полиња.",
      },
      text: {
        title: "Обичен текст",
        description:
          "Целиот препознаен текст како обичен текст - брзо исправување на грешки во зборовите.",
      },
      split: {
        title: "Поделен приказ",
        description: "Документот лево, обичниот текст за уредување десно.",
      },
    },
  },
  // Plain-text view notices.
  textView: {
    editOnlyHint:
      "Овде можете да го измените само постоечкиот текст. За додавање или бришење на зборови користете го приказот со полиња.",
    structureRejected:
      "Додавањето или бришењето текст не е возможно овде - користете го приказот со полиња.",
    lineBreaksNote:
      "Распоредот приближно го следи документот; празнините и преломите се само за прегледност и не се зачувуваат.",
  },
};

// /ocr page internals (components/OCR/OCRPage.jsx).
export const ocrPageCopy = {
  rateLimited: (message) => `Премногу барања: ${message}`,
  rateLimitedGeneric:
    "Премногу барања. Почекајте малку и обидете се повторно.",
  scanFailed: "Скенирањето не успеа. Обидете се повторно.",
  uploadFailed: "Грешка при прикачување на датотека.",
  cancelNotPossible: "Откажување не е возможно во моментов.",
  sessionExpired: "Рокот за работа со овој документ е истечен. Прикачете нов.",
  sessionLoadFailed: "Неуспешно вчитување на сесијата.",
  changesSaved: "Промените се зачувани успешно!",
  saveFailed: "Грешка при зачувување на промените.",
  fileProcessed: "Датотеката е успешно обработена и преземена!",
  finalizeFailed: "Грешка при финализација на документот.",
  filesSummary: (n) => `${n} датотеки прикачени`,
  scanJob: (jobId) => `Скенирање ${jobId}`,
  scan: "Скенирање",
  resumedSession: "Продолжена сесија",
  documentProcessed: "Документот е обработен.",
  earnedPoints: (n) => `Заработивте ${n} поени за оваа донација.`,
  downloadStarted:
    "Преземањето започна автоматски. Ако нешто тргнало наопаку, преземете го повторно.",
  downloadAgain: "Преземи повторно",
  startNewScan: "Започни ново скенирање",
  uploading: "Се прикачува...",
  slowUploadNote:
    "Големи документи преку бавна врска може да траат неколку минути.",
  cancelUpload: "Откажи прикачување",
  uploadHeading: "Прикачете документ за обработка",
  dropHint: "Кликнете или повлечете документ овде",
  chooseFile: "Избери датотека",
  formats: "Прифатени формати: Документ (PDF) или слика (JPG, PNG)",
  emailNote: "Доколку сте најавени, ќе добиете email кога обработката ќе заврши.",
  pointsNote: "Најавените корисници добиваат 10 поени за секоја страница од прикачениот документ.",
  scanning: "Системот го скенира текстот...",
  scannedPercent: (percent) => `Скенирано: ${percent}%`,
  processing: "Се обработува...",
  update: "Ажурирај",
  updateLoginOnly: "Оваа функционалност е достапна само за најавени корисници",
  generating: "Се генерира…",
  finish: "Заврши",
  autosaving: "Се зачувува…",
  autosaved: "Зачувано",
  sessionExpiredRelogin:
    "Сесијата истече. Најавете се повторно - вашите промени се зачувани тука.",
};

// /check-text page internals (components/CheckScanned/CheckScanned.jsx).
export const checkScannedCopy = {
  pageLoadFailed: "Не можам да ја вчитам страницата.",
  claimGone: "Оваа проверка веќе не е активна.",
  claimLoadFailed: "Не можам да ја вчитам проверката.",
  changesSaved: "Промените се зачувани.",
  submitted: "Проверката е испратена. Благодариме!",
  cancelConfirm: "Ќе ги откажеш страниците. Дали си сигурен?",
  taskNote: (count) =>
    `Ќе Ви бидат доделени ${count} страници од еден документ. За секоја проверена страница добивате по 1 поен.`,
  loading: "Се вчитува…",
  startCheck: "Започни",
  submittedTitle: "Проверката е испратена.",
  pointsSummary: (points, n, pageWord) =>
    `Заработи ${points} поени за ${n} ${pageWord}.`,
  startNewCheck: "Започни нова проверка",
  documentFallback: "Документ",
  pageOfWithNumber: (current, total, pageNumber) =>
    `Страница ${current} од ${total} (бр. ${pageNumber})`,
  cancelling: "Се откажува…",
  cancel: "Откажи",
  saving: "Зачувува…",
  save: "Зачувај",
  autosaving: "Се зачувува…",
  autosaved: "Зачувано",
  sessionExpiredRelogin:
    "Сесијата истече. Најавете се повторно - вашите промени се зачувани тука.",
  submitting: "Се испраќа…",
  finish: "Заврши",
  pageAlt: (pageNumber) => `Страница ${pageNumber}`,
};

// Pre-donation dialogs (components/LoadDialogs).
export const dialogAuthCopy = {
  heading: "Добредојде!",
  intro: "Пред да продолжиш, дали сакаш да се најавиш или регистрираш? Регистрираните корисници уживаат во следните предности:",
  perks: [
    "Освојувај поени за секоја донација",
    "Натпреварувај се на ранг листата",
    "Можност да ги прегледаш сите свои претходни донации",
  ],
  continueAnonymously: "Продолжи анонимно",
  login: "Најави се",
  register: "Регистрирај се",
};

export const dialogConsentCopy = {
  heading: "Пред да продолжиш",
  // The <a> links to /terms and /privacy are stitched around these
  // fragments in DialogConsent.jsx.
  bodyBeforeTerms: "Со користење на оваа платформа се согласуваш со нашите",
  termsLink: "услови за користење",
  bodyBetween:
    "и дозволуваш собирање и обработка на твоите податоци во согласност со нашата",
  privacyLink: "политика за приватност",
  decline: "Не се согласувам",
  accept: "Се согласувам",
};

export const dialogVideoCopy = {
  defaultTitle: "Видео упатство",
  close: "Затвори",
  unavailable: "Видеото не е достапно.",
};

export const dialogDonationMetaCopy = {
  heading: "Уште малку информации",
  subheading: "Овие детали ни помагаат да го разбереме потеклото на текстот.",
  standardQuestion: "Дали содржината на текстот е на стандарден македонски јазик?",
  standardYes: "Да",
  standardNo: "Не",
  dialectLabel: "Дијалект",
  dialectFallback: "Непознат",
  digitalSourceNote:
    "Документот прикачен како извор на текст е во дигитален формат (на пр. дигитален PDF).",
  cancel: "Откажи",
  confirm: "Потврди и испрати",
};

// Mirror of `Dialect.choices` in the backend (donations/choices.py).
// Grouped on the FE for UX - the BE stores only the leaf value.
// When extending: add the value here AND on the backend.
const DIALECT_GROUP_LABELS = {
  unknown: null,
  northWest: "Северно - Западна",
  northEast: "Северно - Источна",
  westCentral: "Западно - Централна",
  westAndNorthwest: "Западно - Западна и северозападна",
  eastAndSouthEast: "Источно и јужно - Источна",
  eastAndSouthSouthwest: "Источно и јужно - Југозападна",
  eastAndSouthSoutheast: "Источно и јужно - Југоисточна",
};

const DIALECT_OPTION_LABELS = {
  unknown: "Непознат",
  tetovski: "Тетовски (Долнополошки)",
  vratnicki: "Вратнички",
  skopskocrnogorski: "Скопскоцрногорски",
  kumanovski: "Кумановски",
  kratovski: "Кратовски",
  krivopalanecki: "Кривопаланечки",
  ovcepolski: "Овчеполски",
  prilepsko_bitolski: "Прилепско-битолски",
  kicevsko_porecki: "Кичевско-поречки",
  skopsko_veleski: "Скопско-велешки",
  gostivarski: "Гостиварски (Горнополошки)",
  goranski: "Горански",
  rekanski: "Рекански",
  galicki: "Галички",
  debarski: "Дебарски",
  drimkolsko_golobrdski: "Дримколско-голобрдски",
  vevcansko_radoski: "Вевчанско-радошки",
  struski: "Струшки",
  ohridski: "Охридски",
  gornoprespanski: "Горнопреспански",
  dolnoprespanski: "Долнопреспански",
  tikvesko_mariovski: "Тиквешко-мариовски",
  stipsko_kocanski: "Штипско-кочански",
  strumicki: "Струмички",
  malesevsko_pirinski: "Малешевско-пирински",
  nestramsko_kostenarski: "Нестрамско-костенарски",
  goricki: "Горички (Корчански)",
  kosturski: "Костурски",
  solunsko_vodenski: "Солунско-воденски",
  sersko_dramsko: "Серско-драмско-лагадинско-неврокопски",
};

export const DIALECT_GROUPS = DIALECT_GROUP_DATA.map((group) => ({
  label: DIALECT_GROUP_LABELS[group.id],
  options: group.values.map((value) => ({ value, label: DIALECT_OPTION_LABELS[value] })),
}));

// Flat code → Macedonian label lookup built from DIALECT_GROUPS, for
// rendering a stored dialect value (e.g. profile submission details)
// without echoing the raw API code like "unknown". Returns "-" for an
// absent or unrecognised value.
const DIALECT_LABELS = {
  // "standard" is collected via the overlay's yes/no gate, not the dropdown,
  // so it isn't in DIALECT_GROUPS - add its label here for rendering.
  standard: "Стандарден македонски јазик",
  ...Object.fromEntries(
    DIALECT_GROUPS.flatMap((group) => group.options).map((o) => [o.value, o.label])
  ),
};

export const dialectCopy = {
  standard: "Стандарден македонски јазик",
  empty: "-",
};

export function dialectLabel(code) {
  if (!code) return dialectCopy.empty;
  if (code === "standard") return dialectCopy.standard;
  return DIALECT_LABELS[code] ?? dialectCopy.empty;
}

// Intro block shared verbatim between the home page's "how to donate"
// section and the top of /contribute.
export const contributeIntroCopy = {
  paragraphs: [
    "Секој труд, есеј, семинарска работа, дипломска, магистерска, докторска дисертација или авторски текст што стои зачуван на вашиот компјутер може да има нова вредност. Со негово споделување, помагате да се создадат дигитални ресурси што ќе го зачуваат, развиваат и промовираат македонскиот јазик.",
    "Прикачете ги вашите материјали како PDF или обичен текст и придонесете кон поголема дигитална застапеност на македонскиот јазик.",
  ],
  closing: "Донирајте денес. Секој збор значи.",
};

export const contributePageCopy = {
  title: "Изберете како сакате да придонесете",
};
