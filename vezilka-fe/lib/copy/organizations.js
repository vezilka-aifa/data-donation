// Copy for the Организации profile area + the navbar notification bell's
// organization section. Strings only, server-safe (no "use client"). Mirrors
// lib/copy/groups.js. See donations.js for conventions.

export const organizationsCopy = {
  hubTitle: "Ваши организации",
  empty: "Сè уште не сте член на ниту една организација.",
  create: "Создај организација",
  createPlaceholder: "Име на организацијата",
  createSubmit: "Создај",
  // Inline "join an existing organization" search form.
  join: "Зачлени се",
  joinSearchPlaceholder: "Пребарај организации по име…",
  joinPrompt: "Внеси име за да пребараш организации.",
  joinSearching: "Се пребарува…",
  joinEmpty: "Нема пронајдени организации.",
  joinSubmit: "Зачлени се",
  joining: "Се зачленува…",
  alreadyMember: "Член",
  back: "Назад кон организациите",
  members: "Членови",
  membersCount: (n) => `${n} членови`,
  pointsLabel: "Поени",
  rank: (n) => `#${n}`,
  tabs: { info: "Информации", donations: "Донации" },
  roles: { owner: "Сопственик", member: "Член" },
  changeAvatar: "Промени слика",
  rename: "Преименувај",
  renameSubmit: "Зачувај",
  delete: "Избриши организација",
  deleteConfirm: "Дали сте сигурни? Организацијата ќе биде трајно избришана за сите членови.",
  leave: "Напушти",
  leaveConfirm: "Дали сакате да ја напуштите оваа организација?",
  kick: "Отстрани од организацијата",
  kickConfirm: (username) => `Дали сакате да го отстраните „${username}“ од организацијата?`,
  inviteHeading: "Покани член",
  invitePlaceholder: "Корисничко име или е-пошта",
  invite: "Покани",
  inviteSuccess: "Поканата за зачленување е испратена до внесениот корисник.",
  donationsAll: "Сите",
  donationsEmpty: "Нема донации за прикажување.",
  // Donation-view filters: one per member, one per modality.
  filterMember: "Член",
  filterModality: "Вид донација",
  allMembers: "Сите членови",
  allModalities: "Сите видови",
  // Keys match the BE submission `_type`/`type` values. Labels mirror the
  // leaderboard/profile donation-type wording.
  modalities: {
    audio: "Аудио",
    handwritten: "Ракописи",
    ocr: "Скенирани документи",
    scanned_checks: "Корекции на скенирани документи",
    raw_text: "Донирани дигитални текстови",
  },
  cancel: "Откажи",
};

// Notification-bell copy specific to organization invitations. The bell reuses
// notificationsCopy (lib/copy/groups.js) for the shell (ariaLabel/title/empty/
// accept/decline) and renders groups + organizations as two labelled sections.
export const orgNotificationsCopy = {
  inviteLine: (organizationName) =>
    `Поканети сте во организацијата „${organizationName}“.`,
  sectionGroups: "Групи",
  sectionOrganizations: "Организации",
};
