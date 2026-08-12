// Auth-flow copy: login, register, password reset, email confirmation,
// the email-setup onboarding (Meta-no-email users) and the social
// sign-in buttons. Part of the lib/copy/ map - see donations.js for the
// conventions (strings only, no "use client", server-safe). Fallback
// error messages shared with the lib/*.js helpers live in errors.js
// (errorCopy.auth).

export const authSharedCopy = {
  logoAlt: "Везилка",
  or: "или",
  emailLabel: "Е-пошта",
  emailPlaceholder: "user@example.com",
  passwordPlaceholder: "••••••••",
  backToLogin: "Назад кон најава",
  // Google/Facebook button label while their SDK scripts load.
  loadingButton: "Вчитување…",
  resendSuccess:
    "Линкот за потврда е повторно испратен. Проверете го вашиот сандак.",
  // Stitched around the /terms and /privacy <Link> elements.
  legalNotice: {
    prefix: "Со продолжување се согласувате со нашите",
    terms: "Услови",
    and: "и",
    privacy: "Политика на приватност",
  },
};

export const loginCopy = {
  title: "Добредојдовте назад",
  subtitle: "Најавете се за да продолжите да придонесувате",
  passwordLabel: "Лозинка",
  rememberMe: "Запомни ме",
  forgotPassword: "Заборавена лозинка?",
  submit: "Најави се",
  submitting: "Се најавувате...",
  google: "Најава со Google",
  facebook: "Најава со Facebook",
  noAccount: "Немате сметка?",
  registerLink: "Регистрирајте се",
  pendingConfirmation: (email) =>
    `Вашата сметка (${email}) сè уште не е потврдена. Кликнете на копчето за да испратиме нов линк за потврда.`,
  resendLink: "Испрати го линкот повторно",
  errors: {
    emailNotConfirmed: "Потврдете ја вашата е-пошта пред да се најавите.",
    accountDisabled: "Сметката е оневозможена. Контактирајте поддршка.",
    invalidCredentials: "Невалидни податоци за најава.",
    googleFailed: "Најавата со Google не успеа.",
  },
};

export const registerCopy = {
  title: "Создајте сметка",
  subtitle: "Станете дел од заедницата која го чува македонскиот јазик",
  benefits: [
    "Појавете се на табелата на најдобри",
    "Следете ги вашите статистики",
  ],
  usernameLabel: "Псевдоним",
  usernamePlaceholder: "vezilka_user",
  firstNameLabel: "Име",
  firstNamePlaceholder: "Име",
  lastNameLabel: "Презиме",
  lastNamePlaceholder: "Презиме",
  municipalityLabel: "Општина",
  municipalityPlaceholder: "Изберете општина (опционално)",
  passwordLabel: "Лозинка",
  passwordPlaceholder: "Најмалку 8 знаци",
  confirmPasswordLabel: "Потврди лозинка",
  confirmPasswordPlaceholder: "Повтори лозинка",
  // Stitched around the /terms and /privacy <Link> elements.
  agree: {
    prefix: "Се согласувам со",
    terms: "условите за користење",
    and: "и со",
    privacy: "политиката за приватност",
  },
  termsRequired:
    "Мора да се согласите со условите за користење за да продолжите.",
  // Explicit Terms + Privacy accept modals shown during registration.
  legal: {
    intro: "Пред да продолжите, прочитајте ги и прифатете ги:",
    termsCta: "Услови за користење",
    privacyCta: "Политика за приватност",
    readAccept: "Прочитај и прифати",
    accepted: "Прифатено",
    acceptButton: "Прифаќам",
    close: "Затвори",
    scrollHint: "Скролајте до крајот за да го прочитате целиот документ.",
    required:
      "Мора да ги прифатите Условите за користење и Политиката за приватност за да продолжите.",
  },
  submit: "Регистрирај се",
  submitting: "Се регистрирате...",
  google: "Регистрација со Google",
  facebook: "Регистрација со Facebook",
  haveAccount: "Веќе имате сметка?",
  loginLink: "Најавете се",
  anonymous: "Или придонесувајте анонимно →",
  errors: {
    googleFailed: "Регистрацијата со Google не успеа.",
    facebookFailed: "Регистрацијата со Facebook не успеа.",
  },
};

export const forgotPasswordCopy = {
  title: "Заборавена лозинка?",
  subtitle: "Внесете ја вашата е-пошта и ќе ви испратиме линк за ресетирање.",
  submit: "Испрати линк за ресетирање",
  submitting: "Испраќање...",
  sentTitle: "Проверете ја вашата е-пошта",
  sentBody: "Ако сметката постои, ќе добиете линк за ресетирање на лозинката.",
};

export const resetPasswordCopy = {
  title: "Ресетирај лозинка",
  subtitle: "Внесете нова лозинка за вашата сметка.",
  newPasswordLabel: "Нова лозинка",
  confirmPasswordLabel: "Потврди лозинка",
  submit: "Промени лозинка",
  submitting: "Се зачувува...",
  successTitle: "Лозинката е променета",
  successBody:
    "Успешно ја ресетиравте лозинката. Ќе бидете пренасочени кон најава.",
  missingParams: "Недостасуваат параметри за ресетирање.",
};

export const checkYourEmailCopy = {
  title: "Проверете го вашиот сандак",
  subtitle: "Испративме линк за потврда на вашата е-пошта.",
  // Stitched around the highlighted <span>{email}</span>.
  clickPrefix: "Кликнете на линкот што го испративме на",
  clickSuffix: "за да ја активирате вашата сметка.",
  bodyNoEmail:
    "Кликнете на линкот што го испративме на вашата е-пошта за да ја активирате вашата сметка.",
  spamNote: "Не го гледате? Проверете го folderот „спам/непосакувано\".",
  resend: "Испрати го линкот повторно",
  resending: "Се испраќа...",
};

export const confirmEmailCopy = {
  title: "Потврда на е-пошта",
  working: "Ја потврдуваме вашата сметка...",
  successTitle: "Сметката е активирана",
  successBody: "Ќе бидете пренасочени на почетната страна.",
  errorTitle: "Линкот не е валиден",
  incompleteLink: "Линкот за потврда е невалиден или нецелосен.",
  resendLabel: "Внесете ја вашата е-пошта за нов линк:",
  resendSubmit: "Прати нов линк",
  resendSuccess:
    "Ако е-поштата постои и сметката чека потврда, нов линк е испратен.",
};

export const emailSetupCopy = {
  welcomeTitle: "Уште само еден чекор",
  settingsTitle: "Додај е-пошта",
  welcomeIntro:
    "Добредојдовте на Везилка! Додајте е-пошта за да можете да ја вратите вашата сметка ако Facebook стане недостапен.",
  settingsIntro:
    "Додајте е-пошта на вашата сметка за известувања и враќање на пристапот.",
  emailRequired: "Внесете е-пошта.",
  emailTaken: "Оваа е-пошта веќе се користи од друг корисник.",
  submit: "Додај е-пошта",
  submitting: "Се испраќа...",
  skipNote:
    "Без е-пошта не можете да ја вратите вашата сметка ако Facebook стане недостапен. Може да додадете е-пошта подоцна од вашиот профил.",
  skip: "Прескокни засега",
};

export const setUsernameCopy = {
  title: "Постави корисничко име",
  intro: "За да продолжиш, избери корисничко име за твојот профил.",
  label: "Корисничко име",
  placeholder: "напр. marko_direktor",
  saveFailed: "Неуспешно зачувување.",
  saveUsernameFailed: "Неуспешно зачувување на корисничко име.",
  submit: "Зачувај и продолжи",
  submitting: "Зачувување…",
};
