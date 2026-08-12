// Profile-page copy: the user-info header, account-management dialogs,
// the submissions list and its detail overlays. Part of the lib/copy/
// map - see donations.js for the conventions (strings only, no
// "use client", server-safe). Status labels here pair with the badge
// classes that stay in components/Profile/Submissions/submissionStatus.js;
// shared fallback error messages live in errors.js (errorCopy.profile).

export const profileCopy = {
  checkingSession: "Се проверува сесија…",
  sessionExpired: "Сесијата истече. Најавете се повторно.",
  nav: {
    personal: "Лични податоци",
    organizations: "Организации",
    groups: "Групи",
    donations: "Донации",
  },
  underConstruction: "Во изработка.",
};

// Copy for the „Лични податоци" view (avatar, connected accounts inline panel,
// account fields + inline forms, points). Reuses userInfoCopy / accountDialogsCopy
// / connectedAccountsCopy for the actual form labels and provider strings.
export const personalDataCopy = {
  pictureHeading: "Профилна слика",
  connectedHeading: "Поврзани сметки",
  accountHeading: "Ваши податоци",
  pointsHeading: "Поени",
  changeAvatar: "Промени",
  fields: {
    email: "Е-пошта",
    username: "Корисничко име",
    firstName: "Име",
    lastName: "Презиме",
    municipality: "Општина",
  },
  empty: "-",
  municipalityPlaceholder: "Изберете општина",
  municipalitySave: "Зачувај",
  municipalitySaved: "Општината е зачувана.",
  points: {
    total: "Вкупно поени",
    pending: "Поени кои чекаат одобрување",
    audio: "Аудио",
    handwritten: "Ракописи",
    ocr: "Скенирани документи",
    scanned_text: "Корекции на скенирани",
    raw_text: "Дигитални текстови",
    review: "Проверки",
  },
  // Contribution heatmap (shared by /profile + public profile). Month view
  // with a month selector defaulting to the current month.
  heatmap: {
    heading: "Активност",
    currentStreak: "Тековна серија",
    daysWord: (n) => (n === 1 ? "ден" : "дена"),
    contributions: (n) => `${n} ${n === 1 ? "придонес" : "придонеси"}`,
    // Hover tooltip: "<date>, <#donations>".
    tooltip: (date, count) => `${date}, ${count} ${count === 1 ? "донација" : "донации"}`,
    monthTotal: (n) => `${n} ${n === 1 ? "донација" : "донации"} овој месец`,
    prevMonth: "Претходен месец",
    nextMonth: "Следен месец",
    months: [
      "Јануари", "Февруари", "Март", "Април", "Мај", "Јуни",
      "Јули", "Август", "Септември", "Октомври", "Ноември", "Декември",
    ],
    weekdays: ["Пон", "Вто", "Сре", "Чет", "Пет", "Саб", "Нед"],
  },
};

export const userInfoCopy = {
  greeting: (firstName) => `Добредојде, ${firstName ?? ""}!`,
  addEmail: "Додај е-пошта",
  setPassword: "Постави лозинка",
  changePassword: "Промени лозинка",
  changeUsername: "Промени корисничко име",
  connectedAccounts: "Поврзани сметки",
  changeAvatar: "Промени профилна слика",
  avatarAlt: (username) => `Профилна слика на ${username ?? "корисник"}`,
  // Point stats shown beside the name. The pending line = points already
  // credited but still awaiting admin approval (revoked if rejected).
  pointsTotalLabel: "Вкупно",
  pointsPendingLabel: "Поени од донации кои треба да се одобрат",
};

export const accountDialogsCopy = {
  cancel: "Откажи",
  save: "Зачувај",
  changePassword: {
    title: "Промени лозинка",
    oldPasswordLabel: "Стара лозинка",
    newPasswordLabel: "Нова лозинка",
    confirmPasswordLabel: "Потврди нова лозинка",
    logoutNote: "Откако ќе ја промените лозинката, ќе бидете одјавени.",
    success: "Лозинката е успешно променета.",
  },
  setPassword: {
    title: "Постави лозинка",
    intro:
      "Со поставување на лозинка ќе можете да се најавите со е-пошта и лозинка, како и со OAuth.",
    newPasswordLabel: "Нова лозинка",
    confirmPasswordLabel: "Потврди лозинка",
    success: "Лозинката е успешно поставена.",
    errors: {
      emailRequired:
        "Додадете е-пошта на вашата сметка пред да поставите лозинка.",
      alreadySet:
        "Веќе имате поставено лозинка. Користете Промени лозинка наместо тоа.",
      generic: "Неуспешно поставување на лозинка.",
    },
  },
  changeUsername: {
    title: "Промени корисничко име",
    newUsernameLabel: "Ново корисничко име",
    success: "Корисничкото име е успешно променето.",
  },
  uploadAvatar: {
    title: "Профилна слика",
    intro: "Изберете JPG или PNG слика (најмногу 5 MB).",
    cropHint: "Повлечете за да ја наместите, зумирајте за да изберете дел.",
    choose: "Изберете слика",
    change: "Изберете друга слика",
    zoomLabel: "Зум",
    remove: "Отстрани слика",
    uploading: "Се прикачува…",
    success: "Профилната слика е зачувана.",
    removed: "Профилната слика е отстранета.",
  },
};

export const connectedAccountsCopy = {
  title: "Поврзани сметки",
  close: "Затвори",
  connect: "Поврзи",
  disconnect: "Отстрани",
  linked: "Поврзано",
  notLinked: "Неповрзано",
  comingSoon: "Достапно наскоро",
  lastLoginTooltip:
    "Не можете да го отстраните вашиот последен начин на најава.",
  googleLinked: "Google е поврзан со вашиот профил.",
  facebookLinked: "Facebook е поврзан со вашиот профил.",
  googleLinkedElsewhere: "Оваа Google сметка е поврзана со друг корисник.",
  googleAlreadyLinked: "Оваа Google сметка веќе е поврзана со вашиот профил.",
  facebookLinkedElsewhere: "Оваа Facebook сметка е поврзана со друг корисник.",
  facebookAlreadyLinked:
    "Оваа Facebook сметка веќе е поврзана со вашиот профил.",
  facebookLinkFailed: "Поврзувањето со Facebook не успеа.",
  unlinked: "Сметката е отстранета.",
  lastLoginMethod:
    "Не можете да го отстраните вашиот последен начин на најава. Поставете лозинка или поврзете друга сметка прво.",
  // Latin "e" in the source - kept byte-identical until copy review says
  // otherwise.
  googleUnavailable: "Google e недостапен.",
};

export const submissionsCopy = {
  heading: "Ваши донации",
  pickType: "Одберете тип на донација:",
  // Keys mirror the BE submission types used as tab values; `all` is a
  // synthetic default that merges every type into one list.
  tabs: {
    all: "Сите",
    audio: "Аудио",
    handwritten: "Ракописи",
    ocr: "Скенирани документи",
    raw_text: "Донирани дигитални текстови",
    scanned_checks: "Корекции на скенирани документи",
  },
  loading: "Вчитување...",
  retry: "Обиди се повторно",
  empty: "Нема донации за прикажување.",
};

// Status → label, keyed by the BE enums (see submissionStatus.js for
// which map applies to which submission type).
export const submissionStatusCopy = {
  review: {
    PENDING: "Во обработка",
    ACCEPTED: "Прифатено",
    REJECTED: "Одбиено",
  },
  ocr: {
    PROCESSING: "Се скенира",
    READY: "Спремно за прегледување",
    EDITED: "Изменето",
    COMPLETED: "Завршено",
    FAILED: "Неуспешно",
    CANCELLED: "Откажано",
  },
  scannedChecks: {
    ACTIVE: "Во работа",
    SUBMITTED: "Испратено",
    EXPIRED: "Истечено",
    CANCELLED: "Откажано",
  },
};

export const submissionItemCopy = {
  ocrTitle: (n) => `Скенирана донација ${n}`,
  rawTextTitle: (n) => `Сопствена донација ${n}`,
  checkTitle: (n) => `Проверка ${n}`,
  pages: (n) => `${n} страници`,
  points: (n) => `${n} поени`,
  characters: (n) => `${n} карактери`,
  durationSuffix: (seconds) => ` · ${seconds}с`,
  // Dates arrive pre-formatted via toLocaleDateString("mk-MK").
  editUntil: (date) => `Промени до: ${date}`,
  expiresOn: (date) => `Истекува: ${date}`,
  deadline: (date) => `Рок: ${date}`,
  ocrHints: {
    resume: "Продолжете со промени додека не истече рокот.",
    editExpired: "Рокот за работа со овој документ е истечен.",
    expired: "Документот повеќе не е достапен за преземање.",
    completed: "Преземањето е достапно ограничено време по завршување.",
    unavailable: "Оваа сесија не е достапна за продолжување.",
  },
  more: "Повеќе",
  resume: "Продолжи",
  download: "Преземи",
  downloading: "Се презема...",
  expiredBadge: "Истечено",
  delete: "Избриши",
  deleting: "Се брише…",
  deleteSuccess: "Донацијата е избришана.",
  deleteDialog: {
    title: "Избриши донација",
    message: "Дали сте сигурни? Оваа акција е трајна и не може да се врати.",
    cancel: "Откажи",
    confirm: "Избриши",
  },
};

export const submissionDetailsCopy = {
  titles: {
    audio: "Аудио донација",
    handwritten: "Донација на ракопис",
    ocr: "Скенирана донација",
    raw_text: "Сопствен текст",
    scanned_checks: "Проверка на скенирани",
  },
  fallbackTitle: "Детали за донација",
  close: "Затвори",
  // Shared DetailField labels across the five overlay bodies.
  fields: {
    status: "Статус",
    dialect: "Дијалект",
    duration: "Времетраење",
    characters: "Карактери",
    points: "Поени",
    created: "Создадено",
    updated: "Ажурирано",
    completed: "Завршено",
    files: "Датотеки",
    images: "Слики",
    pages: "Страници",
    totalSize: "Вкупна големина",
    document: "Документ",
    startedAt: "Започнато",
    submittedAt: "Испратено",
    downloadUntil: "Преземање до",
    editUntil: "Уредување до",
    download: "Преземање",
    reservedPages: "Резервирани страници",
    rejectionReason: "Причина за одбивање",
    sourceText: "Изворен текст",
    transcribedText: "Препишан/изворен текст",
  },
  audio: {
    loading: "Се вчитува снимката…",
    durationSeconds: (s) => `${s} сек.`,
  },
  rawText: {
    noFiles: "Нема приложени датотеки.",
    download: "Преземи",
    downloading: "Се презема…",
  },
  handwriting: {
    noImages: "Нема приложени слики.",
    imageAlt: (n) => `Слика ${n}`,
  },
  ocrHints: {
    PROCESSING: "Документот сѐ уште се обработува.",
    READY: "Подготвен за прегледување - притиснете продолжи за да започнете.",
    EDITED: "Имате незачувани промени во прегледувачот.",
    COMPLETED: "Документот е готов за преземање.",
    FAILED: "Обработката не успеа. Обидете се повторно со ново прикачување.",
    CANCELLED: "Сесијата е откажана.",
  },
  ocrDownloadNote:
    "Користете го копчето „Преземи“ од списокот за да го преземете готовиот PDF.",
  scannedCheckHints: {
    ACTIVE: "Проверката е во тек. Отвори ја сесијата за да продолжиш.",
    SUBMITTED: "Проверката е завршена. Поените се додадени.",
    EXPIRED: "Сесијата истече без испраќање.",
    CANCELLED: "Откажано пред испраќањето.",
  },
};
