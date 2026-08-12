// Client-side fallback error messages shown when the BE response has no
// usable message of its own. Backend-provided strings (DRF validation
// errors relayed via err.message / response fields) are NOT mirrored
// here - only the local fallbacks. Template-shaped messages are
// functions so the copy keeps its placeholders readable in one place.

export const errorCopy = {
  network: "Мрежна грешка. Обидете се повторно.",
  textLoadFailed: "Неуспешно вчитување на текст.",
  // Generic rate-limit (HTTP 429) fallback, shown whenever a throttled request
  // has no more specific message of its own.
  throttledGeneric:
    "Премногу барања во краток период. Почекајте малку и обидете се повторно.",
  checkScanned: {
    claimFailed: "Резервирањето не успеа.",
    loadFailed: "Не можам да го вчитам барањето.",
    saveFailed: "Зачувувањето не успеа.",
    submitFailed: "Испраќањето не успеа.",
    cancelFailed: "Откажувањето не успеа.",
    pageImageFailed: "Сликата на страницата не може да се вчита.",
  },
  ocr: {
    sessionGone: "Сесијата веќе не постои или е завршена.",
  },
  rawText: {
    noFiles: "Изберете барем една датотека.",
    uploadFailed: "Прикачувањето не успеа.",
  },
  // Auth fallbacks shared between the lib/*.js helpers and the form
  // components that surface them (component fallbacks fire only when the
  // thrown error somehow has no message). Client-side validation messages
  // that repeat across files (usernameEmpty, passwordsMismatch) live here
  // too so the dialogs and modals can't drift.
  auth: {
    registrationFailed: "Регистрацијата не успеа.",
    resetRequestFailed: "Неуспешно барање за ресетирање.",
    resetLinkInvalid: "Линкот е невалиден или истечен.",
    confirmLinkInvalid: "Линкот за потврда е невалиден или истечен.",
    resendFailed: "Не успеавме да го пратиме линкот повторно.",
    setEmailFailed: "Не успеа поставувањето на е-пошта.",
    setPasswordFailed: "Не успеа поставувањето на лозинка.",
    changePasswordFailed: "Неуспешна промена на лозинка.",
    changeUsernameFailed: "Неуспешна промена на корисничко име.",
    skipFailed: "Не успеа прескокнувањето.",
    linkFailed: "Поврзувањето не успеа.",
    unlinkFailed: "Отстранувањето не успеа.",
    facebookLoginFailed: "Најавата со Facebook не успеа.",
    facebookPermissionDenied: "Дозволата не е дадена.",
    facebookUnavailable: "Facebook е недостапен.",
    usernameEmpty: "Корисничкото име не може да биде празно.",
    passwordsMismatch: "Лозинките не се совпаѓаат.",
  },
  profile: {
    submissionsLoadFailed: "Неуспешно вчитување на донации.",
    downloadFailed: "Преземањето не успеа.",
    audioLoadFailed: "Не можам да го вчитам аудиото.",
    imagesLoadFailed: "Сликите не можат да се вчитаат.",
    deleteFailed: "Бришењето не успеа.",
    setMunicipalityFailed: "Зачувувањето на општината не успеа.",
  },
  groups: {
    loadFailed: "Неуспешно вчитување на групите.",
    createFailed: "Создавањето на групата не успеа.",
    renameFailed: "Преименувањето не успеа.",
    deleteFailed: "Бришењето на групата не успеа.",
    inviteFailed: "Поканата не може да се испрати.",
    leaveFailed: "Напуштањето на групата не успеа.",
    kickFailed: "Отстранувањето на членот не успеа.",
    joinFailed: "Зачленувањето во групата не успеа.",
  },
  organizations: {
    loadFailed: "Неуспешно вчитување на организациите.",
    createFailed: "Создавањето на организацијата не успеа.",
    renameFailed: "Преименувањето не успеа.",
    deleteFailed: "Бришењето на организацијата не успеа.",
    inviteFailed: "Поканата не може да се испрати.",
    leaveFailed: "Напуштањето на организацијата не успеа.",
    kickFailed: "Отстранувањето на членот не успеа.",
    joinFailed: "Зачленувањето во организацијата не успеа.",
  },
  review: {
    loadFailed: "Неуспешно вчитување на донација за проверка.",
    submitFailed: "Испраќањето на оценката не успеа.",
    mediaFailed: "Содржината не може да се вчита.",
  },
  // `size`/`limit` arrive pre-formatted via formatBytes (lib/uploadLimits.js).
  upload: {
    totalTooBig: (size, limit) =>
      `Вкупната големина (${size}) ја надминува границата од ${limit}.`,
    tooManyImages: (max, picked) =>
      `Може да прикачите најмногу ${max} слики (избравте ${picked}).`,
    audioTooBig: (size, limit) =>
      `Аудио снимката (${size}) ја надминува границата од ${limit}.`,
    badSourceTextExt: (name) =>
      `Дозволени се само PDF, PNG, JPG и JPEG датотеки (избравте „${name}“).`,
    sourceTextTooBig: (size, limit) =>
      `Датотеката (${size}) ја надминува границата од ${limit}.`,
    avatarBadType: "Дозволени се само JPG и PNG слики.",
    avatarTooBig: (size, limit) =>
      `Сликата (${size}) ја надминува границата од ${limit}.`,
    avatarLoadFailed: "Сликата не може да се вчита.",
    avatarFailed: "Прикачувањето на сликата не успеа.",
  },
};
